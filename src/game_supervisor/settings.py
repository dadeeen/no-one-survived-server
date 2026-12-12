"""Shared supervisor options. Reading container overrides is opt-in."""

from __future__ import annotations

import ipaddress
import os
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Self

TRUE_VALUES = {"1", "true", "yes", "on", "y"}
FALSE_VALUES = {"0", "false", "no", "off", "n"}


class SettingsError(ValueError):
    """Raised for invalid container configuration."""


def env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    value = raw.strip().lower()
    if value in TRUE_VALUES:
        return True
    if value in FALSE_VALUES:
        return False
    raise SettingsError(f"{name} must be a boolean, got {raw!r}")


def env_int(
    name: str, default: int, minimum: int | None = None, maximum: int | None = None
) -> int:
    raw = os.getenv(name)
    try:
        value = default if raw is None or raw == "" else int(raw)
    except ValueError as exc:
        raise SettingsError(f"{name} must be an integer, got {raw!r}") from exc
    if minimum is not None and value < minimum:
        raise SettingsError(f"{name} must be >= {minimum}, got {value}")
    if maximum is not None and value > maximum:
        raise SettingsError(f"{name} must be <= {maximum}, got {value}")
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class SupervisorSettings:
    state_file: Path
    control_socket: Path
    maintenance_lock: Path

    prepare_on_container_start: bool = True
    start_server_on_container_start: bool = False
    update_on_container_start: bool = False
    update_on_wake: bool = False
    update_retry_delay_seconds: int = 900
    start_on_update_failure: bool = False

    auto_sleep_enabled: bool = True
    idle_timeout_seconds: int = 3600
    idle_check_interval_seconds: int = 30
    min_uptime_seconds: int = 900
    idle_min_successful_queries: int = 3

    wake_bind_address: str = "127.0.0.1"
    wake_source_policy: str = "private"
    wake_allowed_networks: tuple[str, ...] = ()
    wake_packet_count: int = 1
    wake_packet_window_seconds: int = 5
    wake_arm_delay_seconds: int = 5
    wake_ignore_empty_packets: bool = True

    server_ready_timeout_seconds: int = 300
    restart_on_crash: bool = True
    crash_restart_delay_seconds: int = 15
    max_crash_restarts: int = 3
    crash_restart_reset_seconds: int = 600

    def __post_init__(self) -> None:
        paths = {
            "STATE_FILE": self.state_file,
            "CONTROL_SOCKET": self.control_socket,
            "the maintenance lock": self.maintenance_lock,
        }
        seen: dict[str, Path] = {}
        for name, path in paths.items():
            resolved = path.resolve(strict=False)
            if not path.is_absolute() or resolved == Path("/"):
                raise SettingsError(f"{name} must be an absolute path other than /")
            for previous, other in seen.items():
                if resolved.is_relative_to(other) or other.is_relative_to(resolved):
                    raise SettingsError(f"{name} and {previous} must not overlap")
            seen[name] = resolved

        if self.wake_source_policy not in {"private", "allowlist", "any"}:
            raise SettingsError(
                "WAKE_SOURCE_POLICY must be one of: private, allowlist, any"
            )
        if self.wake_source_policy == "allowlist" and not self.wake_allowed_networks:
            raise SettingsError(
                "WAKE_ALLOWED_NETWORKS must not be empty when "
                "WAKE_SOURCE_POLICY=allowlist"
            )
        try:
            ipaddress.IPv4Address(self.wake_bind_address)
        except ipaddress.AddressValueError as exc:
            raise SettingsError(f"Invalid WAKE_BIND_ADDRESS: {exc}") from exc
        for network in self.wake_allowed_networks:
            try:
                ipaddress.IPv4Network(network, strict=False)
            except ValueError as exc:
                raise SettingsError(
                    f"Invalid IPv4 WAKE_ALLOWED_NETWORKS entry: {exc}"
                ) from exc

    def with_environment(self) -> Self:
        """Apply shared environment overrides on top of the adapter's defaults."""
        networks = os.getenv(
            "WAKE_ALLOWED_NETWORKS", ",".join(self.wake_allowed_networks)
        )
        state = os.getenv("STATE_FILE", "").strip()
        control = os.getenv("CONTROL_SOCKET", "").strip()
        return replace(
            self,
            state_file=Path(state) if state else self.state_file,
            control_socket=Path(control) if control else self.control_socket,
            prepare_on_container_start=env_bool(
                "PREPARE_ON_CONTAINER_START", self.prepare_on_container_start
            ),
            start_server_on_container_start=env_bool(
                "START_SERVER_ON_CONTAINER_START", self.start_server_on_container_start
            ),
            update_on_container_start=env_bool(
                "UPDATE_ON_CONTAINER_START", self.update_on_container_start
            ),
            update_on_wake=env_bool("UPDATE_ON_WAKE", self.update_on_wake),
            update_retry_delay_seconds=env_int(
                "UPDATE_RETRY_DELAY_SECONDS", self.update_retry_delay_seconds, 5
            ),
            start_on_update_failure=env_bool(
                "START_ON_UPDATE_FAILURE", self.start_on_update_failure
            ),
            auto_sleep_enabled=env_bool("AUTO_SLEEP_ENABLED", self.auto_sleep_enabled),
            idle_timeout_seconds=env_int(
                "IDLE_TIMEOUT_SECONDS", self.idle_timeout_seconds, 60
            ),
            idle_check_interval_seconds=env_int(
                "IDLE_CHECK_INTERVAL_SECONDS", self.idle_check_interval_seconds, 5
            ),
            min_uptime_seconds=env_int(
                "MIN_UPTIME_SECONDS", self.min_uptime_seconds, 0
            ),
            idle_min_successful_queries=env_int(
                "IDLE_MIN_SUCCESSFUL_QUERIES", self.idle_min_successful_queries, 1
            ),
            wake_bind_address=os.getenv("WAKE_BIND_ADDRESS", self.wake_bind_address),
            wake_source_policy=os.getenv("WAKE_SOURCE_POLICY", self.wake_source_policy)
            .strip()
            .lower(),
            wake_allowed_networks=tuple(
                item.strip() for item in networks.split(",") if item.strip()
            ),
            wake_packet_count=env_int(
                "WAKE_PACKET_COUNT", self.wake_packet_count, 1, 20
            ),
            wake_packet_window_seconds=env_int(
                "WAKE_PACKET_WINDOW_SECONDS", self.wake_packet_window_seconds, 1, 60
            ),
            wake_arm_delay_seconds=env_int(
                "WAKE_ARM_DELAY_SECONDS", self.wake_arm_delay_seconds, 0, 300
            ),
            wake_ignore_empty_packets=env_bool(
                "WAKE_IGNORE_EMPTY_PACKETS", self.wake_ignore_empty_packets
            ),
            server_ready_timeout_seconds=env_int(
                "SERVER_READY_TIMEOUT_SECONDS", self.server_ready_timeout_seconds, 30
            ),
            restart_on_crash=env_bool("RESTART_ON_CRASH", self.restart_on_crash),
            crash_restart_delay_seconds=env_int(
                "CRASH_RESTART_DELAY_SECONDS", self.crash_restart_delay_seconds, 1
            ),
            max_crash_restarts=env_int(
                "MAX_CRASH_RESTARTS", self.max_crash_restarts, 0, 100
            ),
            crash_restart_reset_seconds=env_int(
                "CRASH_RESTART_RESET_SECONDS", self.crash_restart_reset_seconds, 0
            ),
        )
