"""Keep the WRSH save tree outside the directory managed by SteamCMD."""

from __future__ import annotations

import os
import shutil
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path

from game_supervisor import steamcmd
from game_supervisor.game import UpdateError as UpdateError

from .settings import Settings


def _copy_contents(source: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    for item in source.iterdir():
        target = destination / item.name
        if item.is_dir() and not item.is_symlink():
            shutil.copytree(item, target, dirs_exist_ok=True, symlinks=True)
        elif item.is_symlink():
            if target.exists() or target.is_symlink():
                target.unlink()
            target.symlink_to(os.readlink(item))
        else:
            shutil.copy2(item, target)


def ensure_saved_link(settings: Settings) -> None:
    target = settings.server_saved_path
    settings.saved_dir.mkdir(parents=True, exist_ok=True)
    saved = settings.saved_dir.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink() and target.resolve() == saved:
        return
    if target.exists() or target.is_symlink():
        if target.is_dir() and not target.is_symlink():
            # mountinfo also identifies bind mounts on the same filesystem.
            # A recursive removal of a mounted source would erase its contents.
            def mountinfo_name(path: Path) -> bytes:
                return (
                    os.fsencode(path)
                    .replace(b"\\", b"\\134")
                    .replace(b" ", b"\\040")
                    .replace(b"\t", b"\\011")
                    .replace(b"\n", b"\\012")
                )

            source_name = mountinfo_name(target.resolve())
            with Path("/proc/self/mountinfo").open("rb") as mounts:
                mountpoints = {line.split(b" ")[4] for line in mounts}
            if any(
                item == source_name or item.startswith(source_name + b"/")
                for item in mountpoints
            ):
                raise UpdateError(
                    f"Cannot migrate {target}: the server save tree contains a mount "
                    "point. Unmount it before replacing the directory with a link."
                )
            if not any(target.iterdir()):
                target.rmdir()
            elif not any(saved.iterdir()):
                if mountinfo_name(saved) in mountpoints:
                    raise UpdateError(
                        f"Cannot migrate saves into {saved}: SAVED_DIR is a mount "
                        "point. Mount its parent and use a subdirectory for SAVED_DIR."
                    )
                # Publish only a complete copy. A failed copy must leave the
                # persistent destination empty so the next attempt can retry.
                with tempfile.TemporaryDirectory(
                    prefix=".saved-migration-", dir=saved.parent
                ) as temporary:
                    staged = Path(temporary) / "saved"
                    _copy_contents(target, staged)
                    staged.replace(saved)
                shutil.rmtree(target)
            else:
                settings.state_dir.mkdir(parents=True, exist_ok=True)
                orphan = Path(
                    tempfile.mkdtemp(
                        prefix="orphaned-server-saved-", dir=settings.state_dir
                    )
                )
                try:
                    shutil.copytree(target, orphan, dirs_exist_ok=True, symlinks=True)
                except BaseException:
                    shutil.rmtree(orphan)
                    raise
                shutil.rmtree(target)
        else:
            target.unlink()
    target.symlink_to(settings.saved_dir, target_is_directory=True)


def update_server(
    settings: Settings,
    heartbeat: Callable[[], None] | None = None,
    cancel: threading.Event | None = None,
) -> None:
    steamcmd.update_server(
        settings.steam,
        heartbeat,
        cancel,
        after_install=lambda: ensure_saved_link(settings),
    )


def update_due(settings: Settings, now: float | None = None) -> bool:
    return steamcmd.update_due(settings.steam, now)
