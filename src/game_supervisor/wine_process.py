from __future__ import annotations

import os
import select
import signal
import subprocess
import threading
from collections.abc import Sequence
from pathlib import Path

from .wine import WINE, WINESERVER, XVFB_RUN, WineSettings, wine_environment


class WineProcess:
    """A single Windows server launch, with a reader and bounded Wine shutdown."""

    def __init__(
        self, runtime: WineSettings, executable: Path, arguments: Sequence[str]
    ) -> None:
        self.runtime = runtime
        self.executable = executable
        self.arguments = tuple(arguments)
        self.process: subprocess.Popen[str] | None = None
        self.ready = threading.Event()
        self._reader: threading.Thread | None = None
        self._reader_stop = threading.Event()

    def command(self) -> list[str]:
        command = [WINE, str(self.executable), *self.arguments]
        if self.runtime.use_xvfb:
            command = [XVFB_RUN, "-a", *command]
        return command

    def start(self) -> int:
        if not self.executable.exists():
            raise FileNotFoundError(self.executable)
        self.ready.clear()
        self._reader_stop.clear()
        env = wine_environment(self.runtime)
        self.process = subprocess.Popen(
            self.command(),
            cwd=self.runtime.server_dir,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            start_new_session=True,
        )
        self._reader = threading.Thread(
            target=self._read_output, name="server-output", daemon=True
        )
        self._reader.start()
        return self.process.pid

    def _read_output(self) -> None:
        process = self.process
        if process is None or process.stdout is None:
            return
        try:
            descriptor = process.stdout.fileno()
        except (AttributeError, OSError, ValueError):
            return

        buffered = b""
        while not self._reader_stop.is_set():
            try:
                readable, _, _ = select.select([descriptor], [], [], 0.25)
            except (OSError, ValueError):
                break
            if not readable:
                continue
            try:
                chunk = os.read(descriptor, 4096)
            except OSError:
                break
            if not chunk:
                break
            buffered += chunk
            while b"\n" in buffered:
                raw_line, buffered = buffered.split(b"\n", 1)
                line = raw_line.decode("utf-8", errors="replace") + "\n"
                self._handle_output_line(line)

        if buffered and not self._reader_stop.is_set():
            self._handle_output_line(buffered.decode("utf-8", errors="replace"))

    def _handle_output_line(self, line: str) -> None:
        print(f"[server] {line}", end="", flush=True)

    def poll(self) -> int | None:
        return None if self.process is None else self.process.poll()

    def close(self) -> None:
        self._reader_stop.set()
        reader = self._reader
        if (
            reader is not None
            and reader.ident is not None
            and reader is not threading.current_thread()
        ):
            reader.join(timeout=1.0)
            if reader.is_alive():
                print(
                    "[server] Output reader did not stop within 1s; "
                    "leaving stdout open for the reader",
                    flush=True,
                )
                return
        self._reader = None
        process = self.process
        if process is not None and process.stdout is not None:
            close = getattr(process.stdout, "close", None)
            if close is not None:
                try:
                    close()
                except OSError:
                    pass

    def stop(self) -> int | None:
        if self.process is None:
            return None
        try:
            result = self._stop_process()
            self._wait_for_wine_exit()
            return result
        finally:
            self.close()

    def _wait_for_wine_exit(self) -> None:
        env = wine_environment(self.runtime)
        try:
            subprocess.run([WINESERVER, "-w"], env=env, check=True, timeout=10)
        except subprocess.TimeoutExpired:
            subprocess.run([WINESERVER, "-k"], env=env, check=True, timeout=10)
            subprocess.run([WINESERVER, "-w"], env=env, check=True, timeout=10)

    def _stop_process(self) -> int | None:
        process = self.process
        assert process is not None
        try:
            if process.poll() is not None:
                return process.returncode
            try:
                os.killpg(process.pid, signal.SIGINT)
            except ProcessLookupError:
                pass
            try:
                return process.wait(timeout=self.runtime.server_stop_timeout_seconds)
            except subprocess.TimeoutExpired:
                print("[server] Graceful stop timed out; sending SIGTERM", flush=True)
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                return process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                print("[server] SIGTERM timed out; terminating Wine server", flush=True)
            try:
                subprocess.run(
                    [WINESERVER, "-k"],
                    env=wine_environment(self.runtime),
                    check=False,
                    timeout=10,
                )
            except (OSError, subprocess.SubprocessError) as exc:
                print(f"[server] wineserver shutdown failed: {exc}", flush=True)
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            try:
                return process.wait(timeout=15)
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError("Server did not exit after SIGKILL") from exc
        finally:
            self.close()
