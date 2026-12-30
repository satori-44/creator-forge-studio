from __future__ import annotations

import re
import shlex
import subprocess
from pathlib import Path


def sha1(text: str) -> str:
    import hashlib

    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def sanitize_name(text: str, max_len: int = 70) -> str:
    cleaned = re.sub(r"[^\w\-]+", "_", text, flags=re.UNICODE).strip("_")
    return (cleaned or "video")[:max_len]


def fmt_time(seconds: float | int | str) -> str:
    try:
        total = int(float(seconds))
    except (TypeError, ValueError):
        return "0:00"
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def parse_clock(value: str) -> float:
    parts = [float(p) for p in str(value).strip().split(":")]
    if not parts:
        return 0.0
    total = 0.0
    for part in parts:
        total = total * 60 + part
    return total


def run_command(
    args: list[str],
    log=None,
    *,
    timeout: int = 3600,
    ok_codes: tuple[int, ...] = (0,),
    env: dict | None = None,
) -> subprocess.CompletedProcess:
    """Run a command and stream its output into the job log."""
    if log:
        log("$ " + shlex.join(args))
    proc = subprocess.Popen(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        env=env,
    )
    lines: list[str] = []
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.rstrip()
            if line:
                lines.append(line)
                if log:
                    log(line)
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        raise RuntimeError(f"Command timed out after {timeout}s: {args[0]}")
    output = "\n".join(lines)
    if proc.returncode not in ok_codes:
        raise RuntimeError(f"{args[0]} exited with code {proc.returncode}: {output[-1200:]}")
    return subprocess.CompletedProcess(args, proc.returncode, output, "")


def tool_available(name: str) -> bool:
    from shutil import which

    return which(name) is not None
