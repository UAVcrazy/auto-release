"""Build execution: run build_pck as a subprocess with streaming output."""

from __future__ import annotations

import subprocess
import sys
import time


class BuildError(Exception):
    """Raised when build_pck exits with a non-zero code."""

    def __init__(self, message, returncode, output_lines):
        super().__init__(message)
        self.returncode = returncode
        self.output_lines = output_lines


def run_build(cmd, workdir):
    """Execute build_pck, stream output in real time, return captured lines.

    Args:
        cmd: Full command list (e.g. ["./build_pck", "-p", "prod", ...]).
        workdir: Working directory for the subprocess.

    Returns:
        List of output lines from the build.

    Raises:
        BuildError: If the subprocess exits with a non-zero code.
    """
    lines = []
    start = time.time()

    proc = subprocess.Popen(
        cmd,
        cwd=workdir,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    for line in proc.stdout:
        sys.stdout.write(line)
        sys.stdout.flush()
        lines.append(line.rstrip("\n"))

    proc.wait()
    elapsed = time.time() - start

    print("\n[auto_release] Build completed in {:.1f}s (exit code: {})".format(elapsed, proc.returncode))

    if proc.returncode != 0:
        raise BuildError(
            "build_pck failed with exit code {}".format(proc.returncode),
            proc.returncode,
            lines,
        )

    return lines
