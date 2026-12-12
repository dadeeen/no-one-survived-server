from __future__ import annotations

import math
import os
import secrets
import sys
from functools import cache
from typing import Callable

from game_supervisor.settings import TRUE_VALUES

from .ini_merge import ARRAY_OPERATORS, ini_section_values, merge_ini
from .settings import (
    Settings,
    SettingsError,
    read_json_object,
    read_secret,
)


def _bool_text(raw: str) -> str:
    value = raw.strip().lower()
    if value in {"1", "true", "yes", "on", "y"}:
        return "True"
    if value in {"0", "false", "no", "off", "n"}:
        return "False"
    raise SettingsError(f"Expected a boolean value, got {raw!r}")


def _identity(raw: str) -> str:
    if any(character in raw for character in ("\r", "\n", "\x00")):
        raise SettingsError("INI values must not contain line breaks or NUL bytes")
    return raw


def _int_range(minimum: int, maximum: int | None = None) -> Callable[[str], str]:
    bounds = f"{minimum}..{maximum}" if maximum is not None else f">= {minimum}"

    def convert(raw: str) -> str:
        try:
            value = int(raw)
        except ValueError as exc:
            raise SettingsError(f"Expected integer {bounds}, got {raw!r}") from exc
        if value < minimum or (maximum is not None and value > maximum):
            raise SettingsError(f"Expected integer {bounds}, got {value}")
        return str(value)

    return convert


def _float_range(minimum: float, maximum: float) -> Callable[[str], str]:
    def convert(raw: str) -> str:
        try:
            value = float(raw)
        except ValueError as exc:
            raise SettingsError(
                f"Expected number {minimum}..{maximum}, got {raw!r}"
            ) from exc
        if not minimum <= value <= maximum:
            raise SettingsError(f"Expected number {minimum}..{maximum}, got {value}")
        return str(value)

    return convert


@cache
def _warn_legacy_day_length(minutes: str) -> None:
    print(
        f"[config] WARNING: Passing DAY_LENGTH={minutes} through for compatibility. "
        "The game documents 45, 90 or 120 minutes.",
        file=sys.stderr,
        flush=True,
    )


# env name -> (section, key, converter, secret)
MAPPINGS: dict[str, tuple[str, str, Callable[[str], str], bool]] = {
    "SERVER_NAME": ("ServerSetting", "ServerName", _identity, False),
    "SAVE_NAME": ("ServerSetting", "SaveName", _identity, False),
    "REQUIRE_PASSWORD": ("ServerSetting", "NeedPassword", _bool_text, False),
    "SERVER_PASSWORD": ("ServerSetting", "Password", _identity, True),
    "ADMIN_PASSWORD": ("ServerSetting", "AdminPassword", _identity, True),
    "MAP": ("ServerSetting", "OpenMap", _identity, False),
    "MAX_PLAYERS": ("ServerSetting", "MaxPlayers", _int_range(2, 50), False),
    "REGION": ("ServerSetting", "Region", _identity, False),
    "ZOMBIES_PER_PLAYER": (
        "ServerSetting",
        "NumOfZombieSpawn",
        _int_range(25, 100),
        False,
    ),
    "PVP": ("GameSettings", "PVP", _bool_text, False),
    "ZOMBIE_ATTACK": ("GameSettings", "ZombieAttack", _bool_text, False),
    "ZOMBIE_ATTACK_DAY": ("GameSettings", "ZombieAttackDay", _int_range(1, 30), False),
    "ATTACK_ZOMBIE_NUM": ("GameSettings", "AttackZombieNum", _int_range(1, 5), False),
    "ZOMBIE_NUM": ("GameSettings", "ZombieNum", _int_range(1, 3), False),
    "RUN_ZOMBIE_PERCENT": (
        "GameSettings",
        "RunZombiePercent",
        _float_range(0, 1),
        False,
    ),
    "ZOMBIE_STRENGTH": ("GameSettings", "ZombieStreng", _int_range(0, 3), False),
    "SPECIAL_ZOMBIE": ("GameSettings", "SpecialZombie", _bool_text, False),
    "YEAR_DAYS": ("GameSettings", "YearDay", _int_range(1, 365), False),
    "DAY_LENGTH": ("GameSettings", "DayLength", _int_range(1, 240), False),
    "PERMADEATH": ("GameSettings", "PermanentDead", _bool_text, False),
    "MATERIAL_AMOUNT": ("GameSettings", "MaterialNum", _int_range(0, 3), False),
    "ITEM_SPAWN": ("GameSettings", "ItemSpawn", _int_range(0), False),
    "VIRUS_FATALITY_RATE": (
        "GameSettings",
        "VirusFatalityRate",
        _float_range(0, 1),
        False,
    ),
    "NOVICE_GIFT_BAG": ("GameSettings", "GiftBagForNovices", _bool_text, False),
    "NPC_ITEM_SPAWN": ("GameSettings", "NPCItemSpawn", _int_range(1), False),
}

MANAGED_INI_KEYS = {
    (section.strip().casefold(), key.strip().casefold())
    for section, key, _convert, _secret in MAPPINGS.values()
}


def _write_private_text(path: os.PathLike[str] | str, text: str) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(path, flags, 0o600)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            descriptor = -1
            handle.write(text)
    finally:
        if descriptor >= 0:
            os.close(descriptor)


def build_updates() -> tuple[dict[str, dict[str, str]], list[str]]:
    updates: dict[str, dict[str, str]] = {}
    applied: list[str] = []
    for env_name, (section, key, convert, secret) in MAPPINGS.items():
        raw = read_secret(env_name) if secret else os.getenv(env_name)
        if raw is None or (not secret and raw == ""):
            continue
        if secret and not raw.strip():
            raise SettingsError(f"{env_name} must not be blank")
        value = convert(raw)
        updates.setdefault(section, {})[key] = value
        applied.append(f"{section}.{key}" + (" (secret)" if secret else ""))

    extra = read_json_object("GAME_INI_OVERRIDES")
    json_override_applied = False
    for section, values in extra.items():
        if not isinstance(section, str) or not isinstance(values, dict):
            raise SettingsError("GAME_INI_OVERRIDES must map section names to objects")
        if not section.strip() or any(
            character in section for character in ("\r", "\n", "\x00", "[", "]")
        ):
            raise SettingsError("Invalid INI section name in GAME_INI_OVERRIDES")
        for key, value in values.items():
            if not isinstance(key, str) or isinstance(value, (dict, list)):
                raise SettingsError("GAME_INI_OVERRIDES values must be scalar")
            if (
                not key.strip()
                or key.lstrip().startswith(("[", ";", "#"))
                or any(character in key for character in ("\r", "\n", "\x00", "="))
            ):
                raise SettingsError("Invalid INI key in GAME_INI_OVERRIDES")
            lookup_key = key.strip()
            if lookup_key.startswith(ARRAY_OPERATORS):
                lookup_key = lookup_key[1:].strip()
            normalized_key = (section.strip().casefold(), lookup_key.casefold())
            if normalized_key in MANAGED_INI_KEYS:
                raise SettingsError(
                    "GAME_INI_OVERRIDES must not override managed setting "
                    f"{section}.{key}; use the dedicated environment variable instead"
                )
            if isinstance(value, float) and not math.isfinite(value):
                raise SettingsError("GAME_INI_OVERRIDES numeric values must be finite")
            if isinstance(value, bool):
                rendered = "True" if value else "False"
            elif value is None:
                rendered = ""
            else:
                rendered = str(value)
            rendered = _identity(rendered)
            updates.setdefault(section, {})[key] = rendered
            json_override_applied = True
    if json_override_applied:
        applied.append("GAME_INI_OVERRIDES")
    return updates, applied


def apply_configuration(settings: Settings) -> list[str]:
    settings.game_ini.parent.mkdir(parents=True, exist_ok=True)
    first_creation = not settings.game_ini.exists()
    updates, applied = build_updates()
    day_length = updates.get("GameSettings", {}).get("DayLength")
    if day_length is not None and day_length not in ("45", "90", "120"):
        _warn_legacy_day_length(day_length)
    server_updates = updates.get("ServerSetting", {})
    generated: str | None = None
    if first_creation and "AdminPassword" not in server_updates:
        generated = secrets.token_urlsafe(24)
        server_updates = updates.setdefault("ServerSetting", {})
        server_updates["AdminPassword"] = generated
        applied.append("ServerSetting.AdminPassword (generated)")

    def check_passwords(merged: str) -> None:
        effective = ini_section_values(merged, "ServerSetting")
        if effective.get("needpassword", "").strip().lower() in TRUE_VALUES:
            if not effective.get("password", "").strip() or (
                first_creation and "Password" not in server_updates
            ):
                raise SettingsError(
                    "Password protection requires a non-empty password. "
                    "Set SERVER_PASSWORD or SERVER_PASSWORD_FILE."
                )
        if generated is not None:
            settings.state_dir.mkdir(parents=True, exist_ok=True)
            secret_path = settings.state_dir / "generated-admin-password"
            _write_private_text(secret_path, generated + "\n")

    merge_ini(
        settings.game_ini,
        updates,
        settings.template_game_ini,
        before_write=check_passwords,
    )
    settings.game_ini.chmod(0o600)
    merge_ini(
        settings.engine_ini,
        {
            "URL": {"Port": str(settings.game_port)},
            "OnlineSubsystemSteam": {"GameServerQueryPort": str(settings.query_port)},
        },
        settings.template_engine_ini,
    )
    settings.engine_ini.chmod(0o640)
    return applied
