"""Load and validate configuration from JSON.

Uses Python stdlib json — zero external dependencies, compatible with Python 3.8+.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field


@dataclass
class BuildConfig:
    script: str = "./build_pck"
    workdir: str = "."


@dataclass
class BaiduConfig:
    enabled: bool = False
    remote_base: str = "Auto-release"
    upload_files: list = field(default_factory=lambda: ["ota_zip", "img", "target_files"])


@dataclass
class OtaServerConfig:
    enabled: bool = False
    host: str = ""
    port: int = 22
    username: str = ""
    password: str = ""
    key_path: str = ""
    remote_base: str = "/data/ota"
    upload_files: list = field(default_factory=lambda: ["ota_zip"])


@dataclass
class Config:
    build: BuildConfig = field(default_factory=BuildConfig)
    baidu: BaiduConfig = field(default_factory=BaiduConfig)
    ota_server: OtaServerConfig = field(default_factory=OtaServerConfig)


def _expand_paths(d: dict, keys: list) -> None:
    """Expand ~ in specified dict keys, in place."""
    for k in keys:
        if k in d and isinstance(d[k], str):
            d[k] = os.path.expanduser(d[k])


def load_config(path: str) -> Config:
    """Load configuration from a JSON file.

    If the file doesn't exist, returns defaults. Missing keys fall back
    to their default values.
    """
    if not os.path.isfile(path):
        print("[auto_release] Config file not found: {} — using defaults".format(path))
        return Config()

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Expand paths
    if "build" in data:
        _expand_paths(data["build"], ["script", "workdir"])
    if "ota_server" in data:
        _expand_paths(data["ota_server"], ["key_path"])

    build_d = data.get("build", {})
    baidu_d = data.get("baidu", {})
    ota_d = data.get("ota_server", {})

    return Config(
        build=BuildConfig(
            script=build_d.get("script", "./build_pck"),
            workdir=build_d.get("workdir", "."),
        ),
        baidu=BaiduConfig(
            enabled=baidu_d.get("enabled", False),
            remote_base=baidu_d.get("remote_base", "Auto-release"),
            upload_files=baidu_d.get("upload_files", ["ota_zip", "img", "target_files"]),
        ),
        ota_server=OtaServerConfig(
            enabled=ota_d.get("enabled", False),
            host=ota_d.get("host", ""),
            port=int(ota_d.get("port", 22)),
            username=ota_d.get("username", ""),
            password=ota_d.get("password", ""),
            key_path=ota_d.get("key_path", ""),
            remote_base=ota_d.get("remote_base", "/data/ota"),
            upload_files=ota_d.get("upload_files", ["ota_zip"]),
        ),
    )


def validate_config(config: Config) -> list:
    """Validate config values, return a list of warning messages."""
    warnings = []

    script = config.build.script
    if not os.path.isfile(script):
        warnings.append("Build script not found: {}".format(script))
    elif not os.access(script, os.X_OK):
        warnings.append("Build script not executable: {}".format(script))

    if config.ota_server.enabled or True:  # always validate OTA config
        if not config.ota_server.host:
            warnings.append("OTA server enabled but host is empty")
        if not config.ota_server.username:
            warnings.append("OTA server enabled but username is empty")

    return warnings
