from contextlib import contextmanager
from contextvars import ContextVar
import json
import os
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
import tomllib

CONFIG_NAME = "edopro-hd-downloader-config.toml"
DEFAULT_CONFIG = """# Relative paths are resolved from this file's directory.
# The downloader stores its database and artwork override list here.
working_directory = "edopro-hd-downloader"
# The EDOPro directory contains pics, deck, and expansions.
edopro_directory = "."
# List preferred sources first. Paths may point to folders or archive files.
artwork_sources = []
# Default for Yugipedia artwork requests. alt --yugipedia overrides this.
yugipedia_enabled = false
# Write a text transcript to the logs folder inside working_directory.
logging_enabled = true

# Put preferred image providers first. The Yugipedia toggle still applies.
[artwork_priority]
ygoprodeck = true
artsources = true
yugipedia_verified = true
yugipedia = true
"""
STATE_DIRECTORY = Path(".")
ARTWORK_SOURCES = ()
DEFAULT_ARTWORK_PRIORITY = ("ygoprodeck", "artsources", "yugipedia_verified", "yugipedia")
ARTWORK_PRIORITY = dict.fromkeys(DEFAULT_ARTWORK_PRIORITY, True)
YUGIPEDIA_ENABLED = False
LOGGING_ENABLED = True
BOOLEAN_SETTINGS = {
    "yugipedia_enabled": ("YUGIPEDIA_ENABLED", False, "Yugipedia artwork requests"),
    "logging_enabled": ("LOGGING_ENABLED", True, "Session logging"),
}
ARTWORK_SETTING_PREFIX = "artwork_priority."
CONFIG_PATH = None
_yugipedia_allowed = ContextVar("yugipedia_allowed", default=None)


def state_path(filename):
    return STATE_DIRECTORY / filename


def configured_path(settings, config_path, key, default=None):
    value = settings.get(key, default)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Set {key} to a non-empty path in {config_path}.")
    return (config_path.parent / Path(value).expanduser()).resolve()


def configure_working_directory(program_path=None):
    global STATE_DIRECTORY, ARTWORK_SOURCES, ARTWORK_PRIORITY, CONFIG_PATH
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
    sources = settings.get("artwork_sources", [])
    if not isinstance(sources, list):
        raise ValueError(f"Set artwork_sources to a list of paths in {config_path}.")
    artwork_sources = tuple(configured_path({"source": source}, config_path, "source") for source in sources)
    priority = settings.get("artwork_priority", {})
    if not isinstance(priority, dict) or any(
        key not in DEFAULT_ARTWORK_PRIORITY or type(value) is not bool for key, value in priority.items()
    ):
        raise ValueError(f"Set artwork_priority to a table of supported provider names and booleans in {config_path}.")
    artwork_priority = {**priority, **{key: True for key in DEFAULT_ARTWORK_PRIORITY if key not in priority}}
    boolean_values = {}
    for key, (attribute, default, _) in BOOLEAN_SETTINGS.items():
        value = settings.get(key, default)
        if type(value) is not bool:
            raise ValueError(f"Set {key} to true or false in {config_path}.")
        boolean_values[attribute] = value
    state_directory.mkdir(parents=True, exist_ok=True)
    os.chdir(edopro_directory)
    CONFIG_PATH = config_path
    STATE_DIRECTORY = state_directory
    ARTWORK_SOURCES = artwork_sources
    ARTWORK_PRIORITY = artwork_priority
    globals().update(boolean_values)
    return edopro_directory


def artwork_provider_enabled(provider):
    if not ARTWORK_PRIORITY[provider]:
        return False
    if provider.startswith("yugipedia"):
        return yugipedia_available()
    return provider != "artsources" or bool(ARTWORK_SOURCES)


def artwork_provider_order():
    return tuple(provider for provider in ARTWORK_PRIORITY if artwork_provider_enabled(provider))


def yugipedia_available():
    override = _yugipedia_allowed.get()
    return YUGIPEDIA_ENABLED if override is None else override


@contextmanager
def allow_yugipedia(allowed):
    token = _yugipedia_allowed.set(allowed)
    try:
        yield
    finally:
        _yugipedia_allowed.reset(token)


def boolean_setting_names():
    return (*BOOLEAN_SETTINGS, *(ARTWORK_SETTING_PREFIX + key for key in ARTWORK_PRIORITY))


def update_artwork_provider(provider, action):
    enabled = ARTWORK_PRIORITY[provider]
    if action == "status":
        return enabled
    enabled = not enabled if action == "toggle" else action == "enable"
    if CONFIG_PATH is None:
        raise ValueError("No downloader config file is loaded.")
    original = CONFIG_PATH.read_text(encoding="utf-8")
    settings = tomllib.loads(original)
    priority = {**ARTWORK_PRIORITY, provider: enabled}
    assignments = "".join(f"{key} = {str(value).lower()}\n" for key, value in priority.items())
    header = re.search(r"(?m)^[ \t]*\[artwork_priority\][ \t]*(?:#.*)?$", original)
    if header:
        start = header.end()
        following = re.search(r"(?m)^[ \t]*\[", original[start:])
        end = start + following.start() if following else len(original)
        section = original[start:end]
        lines = {}
        for key in priority:
            entry = re.search(rf"(?m)^[ \t]*{key}[ \t]*=[ \t]*(true|false)\b", section)
            if entry:
                lines[key] = entry
            elif key in settings["artwork_priority"]:
                raise ValueError("Use plain provider names in the [artwork_priority] table to edit them from the CLI.")
        if provider in lines:
            first, last = lines[provider].span(1)
            section = section[:first] + str(enabled).lower() + section[last:]
        else:
            section = section.rstrip("\n") + "\n" + "".join(
                f"{key} = {str(value).lower()}\n" for key, value in priority.items() if key not in lines
            )
        updated = original[:start] + section + original[end:]
    elif "artwork_priority" not in settings:
        updated = original.rstrip("\n") + "\n\n[artwork_priority]\n" + assignments
    else:
        inline = re.search(r"(?m)^[ \t]*artwork_priority[ \t]*=[ \t]*\{[^\n]*?\}", original)
        if not inline:
            raise ValueError("Use an [artwork_priority] table to edit providers from the CLI.")
        values = ", ".join(f"{key} = {str(value).lower()}" for key, value in priority.items())
        updated = original[:inline.start()] + "artwork_priority = { " + values + " }" + original[inline.end():]
    saved = tomllib.loads(updated)["artwork_priority"]
    effective = {**saved, **{key: True for key in DEFAULT_ARTWORK_PRIORITY if key not in saved}}
    if list(effective.items()) != list(priority.items()):
        raise ValueError("Could not preserve artwork provider order in the config.")
    write_config(updated)
    ARTWORK_PRIORITY[provider] = enabled
    return enabled


def update_boolean_setting(key, action):
    if key.startswith(ARTWORK_SETTING_PREFIX):
        provider = key.removeprefix(ARTWORK_SETTING_PREFIX)
        return key, update_artwork_provider(provider, action)
    attribute, _, label = BOOLEAN_SETTINGS[key]
    enabled = globals()[attribute]
    if action != "status":
        enabled = not enabled if action == "toggle" else action == "enable"
        write_setting(key, enabled)
        globals()[attribute] = enabled
    return label, enabled


def write_setting(key, value):
    if CONFIG_PATH is None:
        raise ValueError("No downloader config file is loaded.")
    original = CONFIG_PATH.read_text(encoding="utf-8")
    setting = f"{key} = {json.dumps(value, ensure_ascii=False)}\n"
    if key in tomllib.loads(original):
        match = re.search(rf"(?m)^[ \t]*{re.escape(key)}[ \t]*=", original)
        if match is None:
            raise ValueError(f"Edit {key} as a plain top-level setting in {CONFIG_PATH}.")
        end = match.start()
        for line in original[match.start():].splitlines(keepends=True):
            end += len(line)
            try:
                tomllib.loads(original[match.start():end])
            except tomllib.TOMLDecodeError:
                continue
            break
        updated = original[:match.start()] + setting + original[end:]
    else:
        updated = setting + original
    write_config(updated)


def write_config(updated):
    tomllib.loads(updated)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=CONFIG_PATH.parent, delete=False) as handle:
        temporary = Path(handle.name)
        handle.write(updated)
    try:
        temporary.replace(CONFIG_PATH)
    finally:
        temporary.unlink(missing_ok=True)
