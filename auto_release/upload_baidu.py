"""Baidu Netdisk upload via BaiduPCS-Go CLI.

BaiduPCS-Go handles large file uploads reliably with proper chunking
and resume support, unlike bypy which has known MD5 mismatch issues
with large firmware files.

Setup:
  1. Download BaiduPCS-Go from https://github.com/qjfoidnh/BaiduPCS-Go/releases
  2. Run: BaiduPCS-Go login -bduss=<your_BDUSS>
     (get BDUSS from browser cookies after logging into pan.baidu.com)
  3. Run: BaiduPCS-Go who  to verify login
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile


def version_to_android_dir(version):
    """Map version string to Android subdirectory.

    Rules:
      10.x.x.x -> Android10
      12.x.x.x -> Android12
      14.1.x.x -> Android14-AW
      14.5.x.x -> Android14-AML
    """
    parts = version.split(".")
    major = int(parts[0]) if parts else 0

    if major == 10:
        return "Android10"
    elif major == 12:
        return "Android12"
    elif major == 14:
        minor = int(parts[1]) if len(parts) > 1 else 0
        if minor == 1:
            return "Android14-AW"
        elif minor == 5:
            return "Android14-AML"
        else:
            return "Android14"
    else:
        return "Android{}".format(major)


class BaiduUploader:
    """Upload files to Baidu Netdisk using BaiduPCS-Go CLI."""

    def __init__(self, remote_base):
        self.remote_base = remote_base.strip("/")

    def _pcs_command(self):
        """Detect BaiduPCS-Go binary name."""
        for name in ["BaiduPCS-Go", "baidupcs_go", "BaiduPCS"]:
            try:
                subprocess.run(
                    [name, "who"],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                return name
            except FileNotFoundError:
                continue
        return None

    def check_auth(self):
        """Verify BaiduPCS-Go is installed and logged in.

        Returns:
            True if authenticated, False otherwise.
        """
        cmd = self._pcs_command()
        if cmd is None:
            print("[auto_release] ERROR: BaiduPCS-Go not found.")
            print("  Download from: https://github.com/qjfoidnh/BaiduPCS-Go/releases")
            return False

        try:
            result = subprocess.run(
                [cmd, "who"],
                capture_output=True,
                text=True,
                timeout=15,
            )
            if result.returncode == 0 and "uid" in result.stdout.lower():
                print("[auto_release] BaiduPCS-Go logged in: {}".format(result.stdout.strip()))
                return True
            else:
                print("[auto_release] ERROR: BaiduPCS-Go not logged in.")
                print("  Run: BaiduPCS-Go login -bduss=<your_BDUSS>")
                return False
        except subprocess.TimeoutExpired:
            print("[auto_release] ERROR: BaiduPCS-Go check timed out")
            return False

    def _run_quiet(self, cmd_args, timeout=60):
        """Run a command with captured output (for quick ops like mkdir)."""
        return subprocess.run(
            cmd_args,
            capture_output=True,
            text=True,
            timeout=timeout,
        )

    def _run_stream(self, cmd_args, timeout=7200):
        """Run a command with real-time streamed output (for uploads)."""
        proc = subprocess.Popen(
            cmd_args,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )

        for line in proc.stdout:
            sys.stdout.write(line)
            sys.stdout.flush()

        proc.wait()
        return proc.returncode

    def test_upload(self):
        """Test upload by creating a temp file, uploading, then deleting it.

        Returns:
            True if upload succeeded, False otherwise.
        """
        if not self.check_auth():
            print("[auto_release] Baidu test FAILED: not authenticated")
            return False

        cmd = self._pcs_command()
        test_content = "auto_release upload test - safe to delete"
        tmp_fd, tmp_path = tempfile.mkstemp(suffix=".txt", prefix="auto_release_test_")
        try:
            with os.fdopen(tmp_fd, "w") as f:
                f.write(test_content)

            test_filename = os.path.basename(tmp_path)
            remote_dir = "/{}".format(self.remote_base)
            remote_path = "{}/{}".format(remote_dir, test_filename)

            print("[auto_release] Testing Baidu upload...")
            print("  Local:  {}".format(tmp_path))
            print("  Remote: {}".format(remote_path))

            # Ensure directory exists
            self._run_quiet([cmd, "mkdir", remote_dir], timeout=30)

            # Upload
            returncode = self._run_stream([cmd, "upload", tmp_path, remote_dir], timeout=120)
            if returncode != 0:
                print("[auto_release] Baidu test upload FAILED")
                return False

            print("[auto_release] Baidu test upload OK")

            # Delete remote test file
            del_result = self._run_quiet([cmd, "rm", remote_path], timeout=30)
            if del_result.returncode == 0:
                print("[auto_release] Baidu test file cleaned up")
            else:
                print("[auto_release] WARNING: could not delete remote test file")

            return True
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    def upload_file(self, local_path, product, customer, version):
        """Upload a single file to Baidu Netdisk.

        Remote path: /{remote_base}/{product}/{customer}/{version}/{filename}

        Args:
            local_path: Local file path to upload.
            product: Product name for directory structure.
            customer: Customer name for directory structure.
            version: Version string for directory structure.

        Returns:
            True if upload succeeded, False otherwise.
        """
        cmd = self._pcs_command()
        if cmd is None:
            print("[auto_release] ERROR: BaiduPCS-Go not found")
            return False

        filename = os.path.basename(local_path)
        android_dir = version_to_android_dir(version)
        remote_dir = "/{}/{}/{}/{}/{}".format(self.remote_base, android_dir, product, customer, version)

        # Ensure remote directory exists
        self._run_quiet([cmd, "mkdir", remote_dir], timeout=60)

        # Upload
        file_size = os.path.getsize(local_path)
        mb_size = file_size / (1024 * 1024)
        print("[auto_release] Uploading to Baidu: {} ({:.1f} MB)".format(filename, mb_size))
        print("  Remote: {}/{}".format(remote_dir, filename))

        returncode = self._run_stream([cmd, "upload", local_path, remote_dir], timeout=7200)

        if returncode != 0:
            print("[auto_release] Baidu upload FAILED for {}".format(filename))
            return False

        print("[auto_release] Baidu upload OK: {}".format(filename))
        return True
