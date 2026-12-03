from __future__ import annotations

import codecs
import os
import re
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path

SECTION_RE = re.compile(r"^\s*\[([^]]+)]\s*(?:[;#].*)?$")
KEY_RE = re.compile(r"^(\s*)([^=;#][^=]*?)(\s*)=(.*)$")
ARRAY_OPERATORS = ("+", ".", "-", "!")
ARRAY_MARKER = "; nos-server: GAME_INI_OVERRIDES array operation"


def _normal(value: str) -> str:
    return value.strip().casefold()


def _array_name(key: str) -> str:
    return key[1:].strip() if key.startswith(ARRAY_OPERATORS) else key


def _read_ini(path: Path) -> tuple[str, str, bytes]:
    data = path.read_bytes()
    for bom, encoding in (
        (codecs.BOM_UTF16_LE, "utf-16-le"),
        (codecs.BOM_UTF16_BE, "utf-16-be"),
        (codecs.BOM_UTF8, "utf-8"),
    ):
        if data.startswith(bom):
            return data[len(bom) :].decode(encoding), encoding, bom
    return data.decode("utf-8"), "utf-8", b""


def ini_section_values(text: str, section: str) -> dict[str, str]:
    values: dict[str, list[str]] = {}
    selected = False
    for line in text.splitlines():
        if header := SECTION_RE.match(line):
            selected = _normal(header.group(1)) == _normal(section)
        elif selected and (assignment := KEY_RE.match(line)):
            key = _normal(assignment.group(2))
            value = assignment.group(4).strip()
            if len(value) >= 2 and value[0] == value[-1] == '"':
                value = value[1:-1]
            entries = values.setdefault(_array_name(key), [])
            if key.startswith("!"):
                entries.clear()
            elif key.startswith("-"):
                if value in entries:
                    entries.remove(value)
            elif key.startswith(("+", ".")):
                if key.startswith(".") or value not in entries:
                    entries.append(value)
            else:
                entries[:] = [value]
    return {key: entries[-1] for key, entries in values.items() if entries}


def merge_ini(
    path: Path,
    updates: Mapping[str, Mapping[str, str]],
    template: Path | None = None,
    *,
    before_write: Callable[[str], None] | None = None,
) -> None:
    """Update selected INI keys while preserving unknown lines and comments."""
    path.parent.mkdir(parents=True, exist_ok=True)
    source = path if path.exists() else template
    text, encoding, bom = (
        _read_ini(source) if source and source.exists() else ("", "utf-8", b"")
    )
    line_ending = re.search(r"\r\n|\n|\r", text)
    newline = line_ending.group() if line_ending else "\n"
    lines = text.splitlines(keepends=True)
    if text and not text.endswith(("\n", "\r")):
        lines[-1] += newline

    pending: dict[str, dict[str, tuple[str, str]]] = {}
    section_names: dict[str, str] = {}
    managed_arrays: dict[str, set[str]] = {}
    for section, section_values in updates.items():
        section_norm = _normal(section)
        section_names.setdefault(section_norm, section)
        bucket = pending.setdefault(section_norm, {})
        for key, value in section_values.items():
            key_norm = _normal(key)
            bucket[key_norm] = (key, str(value))
            if key_norm.startswith(ARRAY_OPERATORS):
                managed_arrays.setdefault(section_norm, set()).add(
                    _array_name(key_norm)
                )
    current_section: str | None = None
    seen_sections: set[str] = set()
    seen_keys: set[tuple[str, str]] = set()
    output: list[str] = []
    last_header = {
        _normal(header.group(1)): index
        for index, line in enumerate(lines)
        if (header := SECTION_RE.match(line.rstrip("\r\n")))
    }

    def append_missing(section_norm: str | None) -> None:
        if section_norm is None or section_norm not in pending:
            return
        arrays = managed_arrays.get(section_norm, set())
        scalars: list[str] = []
        operations: list[str] = []
        for key_norm, (display_key, value) in pending[section_norm].items():
            assignment = f"{display_key}={value}{newline}"
            if _array_name(key_norm) in arrays:
                operations.extend((ARRAY_MARKER + newline, assignment))
            elif (section_norm, key_norm) not in seen_keys:
                scalars.append(assignment)
        position = len(output)
        while position and not output[position - 1].strip():
            position -= 1
        output[position:position] = scalars + operations

    last_occurrence = False
    for index, line in enumerate(lines):
        stripped = line.rstrip("\r\n")
        section_match = SECTION_RE.match(stripped)
        if section_match:
            if last_occurrence:
                append_missing(current_section)
            current_section = _normal(section_match.group(1))
            last_occurrence = last_header[current_section] == index
            seen_sections.add(current_section)
            output.append(line)
            continue

        key_match = KEY_RE.match(stripped)
        if key_match and current_section in pending:
            key_norm = _normal(key_match.group(2))
            if _array_name(key_norm) in managed_arrays.get(current_section, set()):
                # Only replace our own directives. A second manual ".Key=value"
                # is meaningful, and a preceding clear/remove changes the result.
                if output and output[-1].rstrip("\r\n") == ARRAY_MARKER:
                    output.pop()
                    continue
            elif key_norm in pending[current_section]:
                display_key, value = pending[current_section][key_norm]
                ending = line[len(stripped) :]
                output.append(f"{key_match.group(1)}{display_key}={value}{ending}")
                seen_keys.add((current_section, key_norm))
                continue
        output.append(line)

    append_missing(current_section)

    for section_norm in pending:
        if section_norm in seen_sections:
            continue
        if output and output[-1].strip():
            output.append(newline)
        output.append(f"[{section_names[section_norm]}]{newline}")
        append_missing(section_norm)

    merged = "".join(output)
    if before_write is not None:
        before_write(merged)
    fd, temporary_name = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(bom + merged.encode(encoding))
            handle.flush()
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
