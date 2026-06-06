"""OTA server upload via SFTP using paramiko.

Uses paramiko for reliable password-based SSH/SFTP authentication.
No external CLI tools needed — pure Python SSH implementation.

Setup:
  pip install paramiko
"""

from __future__ import annotations

import os
import stat
import sys
import tempfile

try:
    import paramiko
    _HAS_PARAMIKO = True
except ImportError:
    _HAS_PARAMIKO = False


class OtaUploader:
    """Upload files to OTA server via SFTP (paramiko)."""

    def __init__(self, host, port, username, password="", key_path=None, remote_base="/data/ota"):
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.key_path = os.path.expanduser(key_path) if key_path else None
        self.remote_base = remote_base

        self._transport = None
        self._sftp = None

    def _check_paramiko(self):
        """Check paramiko is available."""
        if not _HAS_PARAMIKO:
            print("[auto_release] ERROR: paramiko not installed. Run: pip install paramiko")
            return False
        return True

    def _connect(self):
        """Establish SSH/SFTP connection."""
        if self._sftp is not None:
            return True

        if not self._check_paramiko():
            return False

        try:
            self._transport = paramiko.Transport((self.host, self.port))

            if self.key_path and os.path.isfile(self.key_path):
                pkey = paramiko.RSAKey.from_private_key_file(self.key_path)
                self._transport.connect(username=self.username, pkey=pkey)
            else:
                self._transport.connect(username=self.username, password=self.password)

            self._sftp = paramiko.SFTPClient.from_transport(self._transport)
            print("[auto_release] SFTP connected to {}:{}".format(self.host, self.port))
            return True
        except paramiko.AuthenticationException:
            print("[auto_release] ERROR: SSH authentication failed (wrong password/key?)")
            self._cleanup()
            return False
        except Exception as e:
            print("[auto_release] ERROR: SSH connection failed: {}".format(e))
            self._cleanup()
            return False

    def _cleanup(self):
        """Close SFTP and transport."""
        if self._sftp:
            try:
                self._sftp.close()
            except Exception:
                pass
            self._sftp = None
        if self._transport:
            try:
                self._transport.close()
            except Exception:
                pass
            self._transport = None

    def _mkdir_p(self, remote_dir):
        """Recursively create remote directories."""
        if self._sftp is None:
            return False

        remote_dir = remote_dir.rstrip("/")
        parts = remote_dir.strip("/").split("/")
        current = ""

        for part in parts:
            current += "/{}".format(part)
            try:
                self._sftp.stat(current)
            except IOError:
                try:
                    self._sftp.mkdir(current)
                except IOError as e:
                    print("[auto_release] ERROR: mkdir {} failed: {}".format(current, e))
                    return False
        return True

    def check_connection(self):
        """Verify SSH connectivity and establish connection."""
        return self._connect()

    def close(self):
        """Close the SSH/SFTP connection."""
        self._cleanup()

    def _make_progress_callback(self, filename, file_size):
        """Return a progress callback for SFTP put."""
        last_pct = [0]

        def callback(transferred, total):
            if total == 0:
                return
            pct = int(transferred * 100 / total)
            if pct >= last_pct[0] + 10 or pct == 100:
                mb_sent = transferred / (1024 * 1024)
                mb_total = total / (1024 * 1024)
                print("  [{}] {}% ({:.1f}/{:.1f} MB)".format(filename, pct, mb_sent, mb_total))
                sys.stdout.flush()
                last_pct[0] = pct

        return callback

    def test_upload(self):
        """Test upload by creating a temp file, uploading, then deleting it.

        Returns:
            True if upload succeeded, False otherwise.
        """
        if not self._connect():
            print("[auto_release] OTA test FAILED: cannot connect via SSH")
            return False

        test_content = "auto_release upload test - safe to delete"
        tmp_fd, tmp_path = tempfile.mkstemp(suffix=".txt", prefix="auto_release_test_")
        try:
            with os.fdopen(tmp_fd, "w") as f:
                f.write(test_content)

            test_filename = os.path.basename(tmp_path)
            remote_dir = "{}/_test".format(self.remote_base.rstrip("/"))
            remote_path = "{}/{}".format(remote_dir, test_filename)

            print("[auto_release] Testing OTA upload...")
            print("  Local:  {}".format(tmp_path))
            print("  Remote: {}".format(remote_path))

            self._mkdir_p(remote_dir)

            self._sftp.put(tmp_path, remote_path)
            print("[auto_release] OTA test upload OK")

            # Delete remote test file
            try:
                self._sftp.remove(remote_path)
                print("[auto_release] OTA test file cleaned up")
            except IOError:
                print("[auto_release] WARNING: could not delete remote test file")

            return True
        except Exception as e:
            print("[auto_release] OTA test upload FAILED: {}".format(e))
            return False
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    def upload_file(self, local_path, product, customer, version):
        """Upload a single file to the OTA server via SFTP.

        Remote path: {remote_base}/{product}/{customer}/{version}/{filename}

        Args:
            local_path: Local file path to upload.
            product: Product name for directory structure.
            customer: Customer name for directory structure.
            version: Version string for directory structure.

        Returns:
            True if upload succeeded, False otherwise.
        """
        if not self._connect():
            print("[auto_release] ERROR: cannot connect to OTA server")
            return False

        filename = os.path.basename(local_path)
        remote_dir = "{}/{}/{}/{}".format(self.remote_base, product, customer, version)
        remote_path = "{}/{}".format(remote_dir, filename)

        self._mkdir_p(remote_dir)

        file_size = os.path.getsize(local_path)
        mb_size = file_size / (1024 * 1024)
        print("[auto_release] Uploading to OTA server: {} ({:.1f} MB)".format(filename, mb_size))
        print("  Remote: {}".format(remote_path))

        try:
            self._sftp.put(
                local_path,
                remote_path,
                callback=self._make_progress_callback(filename, file_size),
            )
            print("[auto_release] OTA upload OK: {}".format(filename))
            return True
        except Exception as e:
            print("[auto_release] OTA upload FAILED for {}: {}".format(filename, e))
            return False
