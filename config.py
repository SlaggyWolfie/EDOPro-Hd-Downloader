import os
from pathlib import Path
import sys
import tomllib

CONFIG_NAME = "edopro-hd-downloader-config.toml"
DEFAULT_CONFIG = """# Relative paths are resolved from this file's directory.
# Set this to your EDOPro folder to use its decks and pictures directly.
working_directory = "edopro-hd-downloader"
"""


def configure_working_directory(program_path=None):
    if program_path is None:
        program_path = Path(sys.executable) if getattr(sys, "frozen", False) else Path(__file__)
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

    value = settings.get("working_directory")
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Set working_directory to a non-empty path in {config_path}.")

    directory = (config_path.parent / Path(value).expanduser()).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    os.chdir(directory)
    return directory
