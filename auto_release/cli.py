"""Command-line argument parsing for auto_release.

Wraps all build_pck flags and adds tool-specific options.
"""

from __future__ import annotations

import argparse
import os


def parse_args(argv=None):
    """Parse command-line arguments.

    build_pck flags are forwarded directly; auto_release flags control
    the upload pipeline.
    """
    parser = argparse.ArgumentParser(
        prog="auto_release",
        description="Auto-release tool: build firmware and upload to Baidu Netdisk + OTA server.",
        usage="python -m auto_release -p PRODUCT -c CUSTOMER -v VERSION [options]",
    )

    # --- build_pck forwarded flags ---
    parser.add_argument("-p", "--product", required=True, help="Product name (required)")
    parser.add_argument("-c", "--customer", required=True, help="Customer name (required)")
    parser.add_argument("-v", "--version", required=True, help="Package version (required)")
    parser.add_argument("-a", "--chip", default=None, help="Chip: ik318, h313, h616, h700, ik316")
    parser.add_argument("-f", "--factory", action="store_true", help="Enable factory config build (-f yes)")
    parser.add_argument("-s", "--secure", action="store_true", help="Enable secure boot signing (-s secure)")
    parser.add_argument("-w", "--rftest", default=None, metavar="MODULE", help="Include RF test module for WiFi chipset")
    parser.add_argument("-e", "--wipe-data", action="store_true", help="Wipe user data in OTA package")
    parser.add_argument("-d", "--debug", action="store_true", help="Use debug target files, append _debug to output")
    parser.add_argument("-o", "--disable-selinux", action="store_true", help="Disable SELinux (set to permissive)")

    # --- auto_release tool flags ---
    parser.add_argument(
        "--config",
        default=os.path.join(os.path.dirname(__file__), "..", "config.json"),
        help="Path to config.json (default: config.json in project root)",
    )
    parser.add_argument("--skip-build", action="store_true", help="Skip build step, upload existing output only")
    parser.add_argument("--upload-baidu", action="store_true", help="Upload output to Baidu Netdisk (disabled by default)")
    parser.add_argument("--upload-ota", action="store_true", help="Upload OTA package to OTA server (disabled by default)")
    parser.add_argument("--dry-run", action="store_true", help="Show what would happen without executing")
    parser.add_argument("--test-baidu", action="store_true", help="Test Baidu Netdisk upload (upload a temp file and delete it)")
    parser.add_argument("--test-ota", action="store_true", help="Test OTA server upload (upload a temp file and delete it)")

    return parser.parse_args(argv)


def build_command(args, script_path):
    """Construct the build_pck command line from parsed arguments.

    Args:
        args: Parsed CLI arguments.
        script_path: Resolved path to the build_pck script.

    Returns:
        Command list suitable for subprocess.Popen.
    """
    cmd = [script_path]
    cmd += ["-p", args.product]
    cmd += ["-c", args.customer]
    cmd += ["-v", args.version]

    if args.chip:
        cmd += ["-a", args.chip]
    if args.factory:
        cmd += ["-f", "yes"]
    if args.secure:
        cmd += ["-s", "secure"]
    if args.rftest:
        cmd += ["-w", args.rftest]
    if args.wipe_data:
        cmd += ["-e", ""]
    if args.debug:
        cmd += ["-d", ""]
    if args.disable_selinux:
        cmd += ["-o", ""]

    return cmd
