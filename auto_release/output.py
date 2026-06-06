"""Discover build output files by pattern matching.

Uses glob patterns instead of reconstructing filenames from parameters,
because output naming varies by chip, date format, debug, and secure flags.
Files are verified to contain the current version string in their names.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass
class BuildOutput:
    """Paths to discovered output files."""

    ota_zip = None
    img = None
    target_files_zip = None

    @property
    def all_files(self):
        """Return all non-None file paths."""
        return [f for f in (self.ota_zip, self.img, self.target_files_zip) if f]


def _matches_version(filename, version):
    """Check if a filename contains the current version.

    Output files embed version as '_v{version}_' in the name, e.g.:
      ota_package_h618_prod_cust_v1.0.5_2506051030.zip
      h618_prod_cust_v1.0.5_2506051030.img
    """
    return "_v{}_".format(version) in filename


def discover_output(product, customer, version, workdir):
    """Find output files in out/<product>/<customer>/ that match the current version.

    Classifies files by pattern:
      - ota_package_*.zip  -> OTA zip (excludes *_targetfiles.zip)
      - *_targetfiles.zip  -> signed target files
      - *.img              -> flash image

    Only files whose names contain '_v{version}_' are accepted, ensuring
    we only pick up files from the current build, not stale leftovers.

    Args:
        product: Product name (matches -p flag).
        customer: Customer name (matches -c flag).
        version: Version string (matches -v flag).
        workdir: Project root directory containing out/.

    Returns:
        BuildOutput with discovered file paths (None for missing files).

    Raises:
        FileNotFoundError: If the output directory doesn't exist at all.
    """
    out_dir = os.path.join(workdir, "out", product, customer)
    if not os.path.isdir(out_dir):
        raise FileNotFoundError("Output directory not found: {}".format(out_dir))

    ota_zip = None
    img = None
    target_files_zip = None

    for filename in sorted(os.listdir(out_dir)):
        full_path = os.path.join(out_dir, filename)
        if not os.path.isfile(full_path):
            continue

        # Only accept files matching the current version
        if not _matches_version(filename, version):
            print("[auto_release] Skipping (version mismatch): {}".format(filename))
            continue

        if filename.endswith("_targetfiles.zip"):
            target_files_zip = full_path
        elif filename.startswith("ota_package_") and filename.endswith(".zip"):
            ota_zip = full_path
        elif filename.endswith(".img"):
            img = full_path

    result = BuildOutput()
    result.ota_zip = ota_zip
    result.img = img
    result.target_files_zip = target_files_zip

    missing = []
    if ota_zip is None:
        missing.append("OTA zip")
    if img is None:
        missing.append("IMG")
    if missing:
        print("[auto_release] WARNING: Missing expected output files: {}".format(", ".join(missing)))

    return result
