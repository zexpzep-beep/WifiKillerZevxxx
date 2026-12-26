"""Safe command execution helpers for Termux and Linux."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from typing import Callable, Mapping, Optional, Sequence

TERMUX_EXTRA_PATHS = (
    "/data/data/com.termux/files/usr/bin",
    "/system/bin",
    "/system/xbin",
    "/product/bin",
    "/vendor/bin",
)


@dataclass
class CommandResult:
    returncode: int
    stdout: str = ""
    stderr: str = ""

    @property
    def ok(self) -> bool:
        return self.returncode == 0


class System:
    """Thin, injectable wrapper around commands used by KILLER WIFI."""

    def __init__(
        self,
        env: Optional[Mapping[str, str]] = None,
        runner: Optional[Callable[[list[str], float], CommandResult]] = None,
        which: Optional[Callable[..., Optional[str]]] = None,
        reader: Optional[Callable[[str], str]] = None,
        extra_dirs: Optional[Sequence[str]] = None,
    ) -> None:
        self.env = dict(os.environ if env is None else env)
        self._runner = runner
        self._which = which or shutil.which
        self._reader = reader
        self._extra_dirs = tuple(TERMUX_EXTRA_PATHS if extra_dirs is None else extra_dirs)

    def path(self, name: str) -> Optional[str]:
        """Locate an executable in PATH, then in Android/Termux system folders."""
        if os.path.isabs(name):
            return name if os.path.isfile(name) and os.access(name, os.X_OK) else None
        path_env = self.env.get("PATH")
        try:
            found = self._which(name, path=path_env)
        except TypeError:
            found = self._which(name)
        if found:
            return found
        for directory in self._extra_dirs:
            candidate = os.path.join(directory, name)
            if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                return candidate
        return None

    def has(self, name: str) -> bool:
        return self.path(name) is not None

    def run(self, argv: Sequence[object], timeout: float = 5.0) -> CommandResult:
        args = [str(part) for part in argv]
        if not args:
            return CommandResult(2, "", "empty command")
        if self._runner is not None:
            result = self._runner(args, float(timeout))
            if isinstance(result, CommandResult):
                return result
            if isinstance(result, tuple) and len(result) == 3:
                return CommandResult(int(result[0]), str(result[1]), str(result[2]))
            raise TypeError("runner must return CommandResult or a 3-tuple")
        try:
            completed = subprocess.run(
                args,
                capture_output=True,
                text=True,
                errors="replace",
                timeout=float(timeout),
                env=self.env,
                stdin=subprocess.DEVNULL,
                check=False,
            )
            return CommandResult(
                completed.returncode,
                completed.stdout or "",
                completed.stderr or "",
            )
        except subprocess.TimeoutExpired:
            return CommandResult(124, "", f"timeout after {timeout:g}s")
        except FileNotFoundError as exc:
            return CommandResult(127, "", str(exc))
        except OSError as exc:
            return CommandResult(126, "", str(exc))

    def read_file(self, path: str, limit: int = 131072) -> str:
        if self._reader is not None:
            try:
                return self._reader(path)
            except OSError:
                return ""
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                return handle.read(limit)
        except OSError:
            return ""

    def is_termux(self) -> bool:
        if self.env.get("TERMUX_VERSION"):
            return True
        prefix = self.env.get("PREFIX", "")
        if prefix.startswith("/data/data/com.termux"):
            return True
        return os.path.isdir("/data/data/com.termux/files/usr")
