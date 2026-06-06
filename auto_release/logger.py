"""Build report and summary printer."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass
class BuildReport:
    """Accumulates results from all phases for a final summary."""

    build_status: str = "PENDING"
    build_error: str = ""
    found_files: object = None

    baidu_status: str = "PENDING"
    baidu_results: list = field(default_factory=list)

    ota_status: str = "PENDING"
    ota_results: list = field(default_factory=list)

    total_time: float = 0.0

    def print_summary(self):
        """Print a formatted summary of all phases."""
        print()
        print("=" * 60)
        print("  AUTO-RELEASE SUMMARY")
        print("=" * 60)

        print("  Build:        {}".format(self.build_status))
        if self.build_error:
            print("  Build error:  {}".format(self.build_error))

        if self.found_files:
            print("  OTA zip:      {}".format(_short(self.found_files.ota_zip)))
            print("  IMG:          {}".format(_short(self.found_files.img)))
            print("  Target files: {}".format(_short(self.found_files.target_files_zip)))

        print("  Baidu:        {}".format(self.baidu_status))
        for name, status in self.baidu_results:
            print("    {}: {}".format(name, status))

        print("  OTA Server:   {}".format(self.ota_status))
        for name, status in self.ota_results:
            print("    {}: {}".format(name, status))

        print("  Total time:   {:.1f}s".format(self.total_time))
        print("=" * 60)


def _short(path):
    """Return just the filename from a full path, or 'N/A'."""
    if path is None:
        return "N/A"
    return os.path.basename(path)
