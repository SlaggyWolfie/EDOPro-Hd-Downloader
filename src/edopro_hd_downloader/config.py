import os
from pathlib import Path
import sys
import tomllib

CONFIG_NAME = "edopro-hd-downloader-config.toml"
DEFAULT_CONFIG = """# Relative paths are resolved from this file's directory.
# The downloader stores its database and artwork override list here.
working_directory = "edopro-hd-downloader"
# The EDOPro directory contains pics, deck, and expansions.
edopro_directory = "."
"""
STATE_DIRECTORY = Path(".")


def state_path(filename):
    return STATE_DIRECTORY / filename


def configured_path(settings, config_path, key, default=None):
    value = settings.get(key, default)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Set {key} to a non-empty path in {config_path}.")
    return (config_path.parent / Path(value).expanduser()).resolve()


def configure_working_directory(program_path=None):
    global STATE_DIRECTORY
    if program_path is None:
        if getattr(sys, "frozen", False):
            program_path = Path(sys.executable)
        else:
            source_directory = Path(__file__).resolve().parents[1]
            project_root = source_directory.parent
            if source_directory.name == "src" and (project_root / "pyproject.toml").is_file():
                program_path = project_root / "pyproject.toml"
            else:
                program_path = Path.cwd() / CONFIG_NAME
    config_path = Path(program_path).resolve().with_name(CONFIG_NAME)
    try:
        with config_path.open("x", encoding="utf-8") as config_file:
            config_file.write(DEFAULT_CONFIG)
    except FileExistsError:
        pass

    try:
        with config_path.open("rb") as config_file:
            settings = tomllib.load(config_file)
    except (ValueError, OSError) as error:
        raise ValueError(f"Could not read {config_path}: {error}") from error

    state_directory = configured_path(settings, config_path, "working_directory")
    edopro_directory = configured_path(settings, config_path, "edopro_directory", ".")
    if not edopro_directory.is_dir():
        raise ValueError(f"EDOPro directory does not exist: {edopro_directory}")
    state_directory.mkdir(parents=True, exist_ok=True)
    os.chdir(edopro_directory)
    STATE_DIRECTORY = state_directory
    return edopro_directory
