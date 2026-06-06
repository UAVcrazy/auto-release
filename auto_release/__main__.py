"""Main entry point: python -m auto_release

Orchestrates the full pipeline: build -> discover -> upload (Baidu + OTA) -> report.
"""

from __future__ import annotations

import os
import sys
import time

from .cli import build_command, parse_args
from .config import load_config, validate_config
from .logger import BuildReport
from .output import discover_output

# Map config keys to BuildOutput attributes
_FILE_TYPE_MAP = {
    "ota_zip": "ota_zip",
    "img": "img",
    "target_files": "target_files_zip",
}


def _filter_files(all_files, upload_types, found_files):
    """Filter output files based on upload_files config.

    Args:
        all_files: List of all discovered file paths.
        upload_types: List of type strings from config, e.g. ["ota_zip", "img"].
        found_files: BuildOutput object with attributes ota_zip, img, target_files_zip.

    Returns:
        List of file paths matching the requested types.
    """
    if found_files is None:
        return []

    allowed = []
    for t in upload_types:
        attr = _FILE_TYPE_MAP.get(t)
        if attr:
            path = getattr(found_files, attr, None)
            if path:
                allowed.append(path)
    return allowed


def main():
    args = parse_args()

    # Resolve config path (may be relative)
    config_path = os.path.abspath(os.path.expanduser(args.config))
    config = load_config(config_path)

    # Validate config and print warnings
    warnings = validate_config(config)
    for w in warnings:
        print("[auto_release] WARNING: {}".format(w))

    report = BuildReport()
    overall_start = time.time()

    # Build the command for build_pck
    script_path = os.path.abspath(
        os.path.join(os.path.dirname(config_path), config.build.script)
    )
    workdir = os.path.abspath(
        os.path.join(os.path.dirname(config_path), config.build.workdir)
    )
    cmd = build_command(args, script_path)

    # --- Test mode: Baidu Netdisk upload ---
    if args.test_baidu:
        print("\n[auto_release] === Testing Baidu Netdisk upload ===")
        from .upload_baidu import BaiduUploader

        uploader = BaiduUploader(config.baidu.remote_base)
        if uploader.test_upload():
            print("[auto_release] Baidu Netdisk test: PASS")
            sys.exit(0)
        else:
            print("[auto_release] Baidu Netdisk test: FAIL")
            sys.exit(1)

    # --- Test mode: OTA server upload ---
    if args.test_ota:
        print("\n[auto_release] === Testing OTA server upload ===")
        from .upload_ota import OtaUploader

        uploader = OtaUploader(
            host=config.ota_server.host,
            port=config.ota_server.port,
            username=config.ota_server.username,
            password=config.ota_server.password,
            key_path=config.ota_server.key_path,
            remote_base=config.ota_server.remote_base,
        )
        if uploader.test_upload():
            print("[auto_release] OTA server test: PASS")
            uploader.close()
            sys.exit(0)
        else:
            print("[auto_release] OTA server test: FAIL")
            uploader.close()
            sys.exit(1)

    # --- Phase 1: Build ---
    if not args.skip_build:
        print("\n[auto_release] === Phase 1: Building firmware ===")
        print("[auto_release] Command: {}".format(" ".join(cmd)))

        if args.dry_run:
            print("[auto_release] DRY RUN -- skipping build execution")
            report.build_status = "SKIPPED (dry-run)"
        else:
            from .builder import BuildError, run_build

            try:
                run_build(cmd, workdir)
                report.build_status = "SUCCESS"
            except BuildError as e:
                report.build_status = "FAILED"
                report.build_error = str(e)
                print("\n[auto_release] BUILD FAILED: {}".format(e))
                report.total_time = time.time() - overall_start
                report.print_summary()
                sys.exit(1)
    else:
        print("\n[auto_release] === Phase 1: Skipped (--skip-build) ===")
        report.build_status = "SKIPPED"

    # --- Phase 2: Discover output ---
    print("\n[auto_release] === Phase 2: Discovering output files ===")

    if args.dry_run:
        print("[auto_release] DRY RUN -- skipping file discovery")
    else:
        try:
            output = discover_output(args.product, args.customer, args.version, workdir)
            report.found_files = output
            print("  OTA zip:        {}".format(_basename(output.ota_zip) or "NOT FOUND"))
            print("  IMG:            {}".format(_basename(output.img) or "NOT FOUND"))
            print("  Target files:   {}".format(_basename(output.target_files_zip) or "NOT FOUND"))
        except FileNotFoundError as e:
            print("[auto_release] ERROR: {}".format(e))
            report.total_time = time.time() - overall_start
            report.print_summary()
            sys.exit(1)

    files_to_upload = report.found_files.all_files if report.found_files else []

    if not args.dry_run and not files_to_upload:
        print("[auto_release] No output files found. Nothing to upload.")
        report.total_time = time.time() - overall_start
        report.print_summary()
        sys.exit(0)

    # --- Phase 3: Upload to Baidu Netdisk ---
    do_upload_baidu = config.baidu.enabled or args.upload_baidu
    if do_upload_baidu:
        baidu_files = _filter_files(files_to_upload, config.baidu.upload_files, report.found_files)
        print("\n[auto_release] === Phase 3: Uploading to Baidu Netdisk ===")
        print("[auto_release] Files to upload: {}".format(", ".join(
            _basename(f) for f in baidu_files) or "none"))

        if not baidu_files:
            print("[auto_release] No matching files for Baidu upload (check upload_files config).")
            report.baidu_status = "SKIPPED (no matching files)"
        elif args.dry_run:
            print("[auto_release] DRY RUN -- would upload to Baidu:")
            for f in baidu_files:
                print("  {}".format(_basename(f)))
            report.baidu_status = "SKIPPED (dry-run)"
        else:
            from .upload_baidu import BaiduUploader

            uploader = BaiduUploader(config.baidu.remote_base)
            if not uploader.check_auth():
                print("[auto_release] WARNING: BaiduPCS-Go not authenticated.")
                report.baidu_status = "FAILED (not authenticated)"
            else:
                results = []
                for f in baidu_files:
                    ok = uploader.upload_file(f, args.product, args.customer, args.version)
                    results.append((os.path.basename(f), "OK" if ok else "FAILED"))

                report.baidu_results = results
                all_ok = all(r[1] == "OK" for r in results)
                report.baidu_status = "SUCCESS" if all_ok else "PARTIAL FAILURE"
    else:
        print("\n[auto_release] === Phase 3: Baidu upload skipped ===")
        report.baidu_status = "SKIPPED"

    # --- Phase 4: Upload to OTA server ---
    do_upload_ota = config.ota_server.enabled or args.upload_ota
    if do_upload_ota:
        ota_files = _filter_files(files_to_upload, config.ota_server.upload_files, report.found_files)
        print("\n[auto_release] === Phase 4: Uploading to OTA server ===")
        print("[auto_release] Files to upload: {}".format(", ".join(
            _basename(f) for f in ota_files) or "none"))

        if not ota_files:
            print("[auto_release] No matching files for OTA upload (check upload_files config).")
            report.ota_status = "SKIPPED (no matching files)"
        elif args.dry_run:
            print("[auto_release] DRY RUN -- would upload to OTA server:")
            for f in ota_files:
                print("  {}".format(_basename(f)))
            report.ota_status = "SKIPPED (dry-run)"
        else:
            from .upload_ota import OtaUploader

            try:
                uploader = OtaUploader(
                    host=config.ota_server.host,
                    port=config.ota_server.port,
                    username=config.ota_server.username,
                    password=config.ota_server.password,
                    key_path=config.ota_server.key_path,
                    remote_base=config.ota_server.remote_base,
                )

                if not uploader.check_connection():
                    print("[auto_release] ERROR: Cannot connect to OTA server via SSH.")
                    report.ota_status = "FAILED (SSH connection)"
                else:
                    results = []
                    for f in ota_files:
                        ok = uploader.upload_file(f, args.product, args.customer, args.version)
                        results.append((os.path.basename(f), "OK" if ok else "FAILED"))

                    report.ota_results = results
                    all_ok = all(r[1] == "OK" for r in results)
                    report.ota_status = "SUCCESS" if all_ok else "PARTIAL FAILURE"
                uploader.close()
            except Exception as e:
                print("[auto_release] OTA upload error: {}".format(e))
                report.ota_status = "FAILED ({})".format(e)
    else:
        print("\n[auto_release] === Phase 4: OTA upload skipped ===")
        report.ota_status = "SKIPPED"

    # --- Summary ---
    report.total_time = time.time() - overall_start
    report.print_summary()

    # Exit code: 1 if any enabled phase failed
    failed = False
    for status in (report.build_status, report.baidu_status, report.ota_status):
        if "FAILED" in status:
            failed = True
    sys.exit(1 if failed else 0)


def _basename(path):
    if path is None:
        return None
    return os.path.basename(path)


if __name__ == "__main__":
    main()
