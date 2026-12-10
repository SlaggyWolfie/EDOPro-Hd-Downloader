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
CONFIG_INTRO = """# EDOPro HD Downloader settings. This file lives beside the launcher.
# Edit it while the downloader is closed. Relative paths start here.
"""
SOURCE_COMMENTS = """# Providers are tried from top to bottom for new or refreshed artwork.
# Set a provider to false to skip it. The two Yugipedia entries are independent.
# Verified uses bundled exact matches. Yugipedia searches card pages and galleries.
"""
DEFAULT_ARTWORK_PRIORITY = {
    "ygoprodeck": True,
    "local_artwork_sources": True,
    "yugipedia_verified": False,
    "yugipedia": False,
}


def source_table(priority):
    return SOURCE_COMMENTS + "[artwork_sources]\n" + "".join(
        f"{key} = {str(value).lower()}\n" for key, value in priority.items()
    )


DEFAULT_CONFIG = CONFIG_INTRO + """# The downloader stores its database and artwork override list here.
working_directory = "edopro-hd-downloader"
# The EDOPro directory contains pics, deck, and expansions.
edopro_directory = "."
# List preferred local paths first. Paths may point to folders or archive files.
local_artwork_source_paths = []
# Write a text transcript to the logs folder inside working_directory.
logging_enabled = true

""" + source_table(DEFAULT_ARTWORK_PRIORITY)
STATE_DIRECTORY = Path(".")
LOCAL_ARTWORK_SOURCES = ()
ARTWORK_PRIORITY = DEFAULT_ARTWORK_PRIORITY.copy()
LOGGING_ENABLED = True
BOOLEAN_SETTINGS = {
    "logging_enabled": ("LOGGING_ENABLED", True, "Session logging"),
}
ARTWORK_SETTING_PREFIX = "artwork_sources."
CONFIG_PATH = None
_yugipedia_allowed = ContextVar("yugipedia_allowed", default=None)


def state_path(filename):
    return STATE_DIRECTORY / filename


def configured_path(settings, config_path, key, default=None):
    value = settings.get(key, default)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Set {key} to a non-empty path in {config_path}.")
    return (config_path.parent / Path(value).expanduser()).resolve()


def provider_map(priority, config_path):
    if not isinstance(priority, dict) or any(
        key not in DEFAULT_ARTWORK_PRIORITY or type(value) is not bool for key, value in priority.items()
    ):
        raise ValueError(f"Set artwork_sources to a table of supported provider names and booleans in {config_path}.")
    return {**priority, **{key: value for key, value in DEFAULT_ARTWORK_PRIORITY.items() if key not in priority}}


def assignment_span(original, key):
    match = re.search(rf"(?m)^[ \t]*{re.escape(key)}[ \t]*=", original)
    if match is None:
        return None
    end = match.start()
    for line in original[match.start():].splitlines(keepends=True):
        end += len(line)
        try:
            tomllib.loads(original[match.start():end])
        except tomllib.TOMLDecodeError:
            continue
        return match.start(), end
    return None


def migrate_artwork_config(original, settings, config_path):
    current = settings.get("artwork_sources", {})
    old_paths_key = ("artwork_sources" if isinstance(current, list)
                     else "local_artwork_sources" if "local_artwork_sources" in settings else None)
    old_table = "artwork_priority" in settings or "yugipedia_enabled" in settings
    renamed_provider = isinstance(current, dict) and "artsources" in current
    if not (old_paths_key or old_table or renamed_provider):
        return original, settings

    expected = dict(settings)
    old_enabled = expected.pop("yugipedia_enabled", False)
    if type(old_enabled) is not bool:
        raise ValueError(f"Set the legacy yugipedia_enabled setting to true or false in {config_path}.")
    old_priority = expected.pop("artwork_priority", {})
    if old_paths_key:
        expected.setdefault("local_artwork_source_paths", expected.pop(old_paths_key))
    has_new_table = "artwork_sources" in expected
    if not has_new_table or renamed_provider:
        source_values = expected["artwork_sources"] if has_new_table else old_priority
        if not isinstance(source_values, dict):
            raise ValueError(f"Set artwork_sources to a table in {config_path}.")
        priority = {
            ("local_artwork_sources" if key == "artsources" else key): value
            for key, value in source_values.items()
            if key != "artsources" or "local_artwork_sources" not in source_values
        }
        priority = provider_map(priority, config_path)
        if not has_new_table:
            for key in ("yugipedia_verified", "yugipedia"):
                priority[key] = old_enabled and old_priority.get(key, True)
        expected["artwork_sources"] = priority

    updated = original
    keys = [key for key in ("yugipedia_enabled", "artwork_priority") if key in settings]
    if old_paths_key:
        keys.insert(0, old_paths_key)
    if renamed_provider:
        keys.append("artwork_sources")
    for key in keys:
        span = assignment_span(updated, key)
        if span:
            start, end = span
            text = updated[start:end]
            replacement = text.replace(key, "local_artwork_source_paths", 1) if (
                key == old_paths_key and "local_artwork_source_paths" not in settings
            ) else ""
            updated = updated[:start] + replacement + updated[end:]
        elif key != old_paths_key:
            section = re.search(rf"(?ms)^[ \t]*\[{key}\][^\n]*\n(.*?)(?=^[ \t]*\[|\Z)", updated)
            if section:
                comments = "\n".join(line for line in section[1].splitlines() if line.lstrip().startswith("#"))
                updated = updated[:section.start()] + (comments + "\n" if comments else "") + updated[section.end():]

    updated = updated.replace(
        "# Default for Yugipedia artwork requests. alt --yugipedia overrides this.\n", ""
    ).replace("# Put preferred image providers first. The Yugipedia toggle still applies.\n", "")
    if not updated.startswith(CONFIG_INTRO):
        updated = CONFIG_INTRO + updated.lstrip("\n")
    if not has_new_table or renamed_provider:
        updated = updated.rstrip("\n") + "\n\n" + source_table(expected["artwork_sources"])
    if tomllib.loads(updated) != expected:
        raise ValueError(f"Could not migrate artwork settings in {config_path} without changing other settings.")
    return updated, expected


def configure_working_directory(program_path=None):
    global STATE_DIRECTORY, LOCAL_ARTWORK_SOURCES, ARTWORK_PRIORITY, CONFIG_PATH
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
        original = config_path.read_text(encoding="utf-8")
        updated, settings = migrate_artwork_config(original, tomllib.loads(original), config_path)
    except (ValueError, OSError) as error:
        raise ValueError(f"Could not read {config_path}: {error}") from error

    state_directory = configured_path(settings, config_path, "working_directory")
    edopro_directory = configured_path(settings, config_path, "edopro_directory", ".")
    if not edopro_directory.is_dir():
        raise ValueError(f"EDOPro directory does not exist: {edopro_directory}")
    sources = settings.get("local_artwork_source_paths", [])
    if not isinstance(sources, list):
        raise ValueError(f"Set local_artwork_source_paths to a list of paths in {config_path}.")
    artwork_sources = tuple(configured_path({"source": source}, config_path, "source") for source in sources)
    artwork_priority = provider_map(settings.get("artwork_sources", {}), config_path)
    boolean_values = {}
    for key, (attribute, default, _) in BOOLEAN_SETTINGS.items():
        value = settings.get(key, default)
        if type(value) is not bool:
            raise ValueError(f"Set {key} to true or false in {config_path}.")
        boolean_values[attribute] = value
    state_directory.mkdir(parents=True, exist_ok=True)
    if updated != original:
        write_config(updated, config_path)
    os.chdir(edopro_directory)
    CONFIG_PATH = config_path
    STATE_DIRECTORY = state_directory
    LOCAL_ARTWORK_SOURCES = artwork_sources
    ARTWORK_PRIORITY = artwork_priority
    globals().update(boolean_values)
    return edopro_directory


def artwork_provider_enabled(provider):
    if provider == "yugipedia":
        override = _yugipedia_allowed.get()
        return ARTWORK_PRIORITY[provider] if override is None else override
    return ARTWORK_PRIORITY[provider] and (provider != "local_artwork_sources" or bool(LOCAL_ARTWORK_SOURCES))


def artwork_provider_order():
    return tuple(provider for provider in ARTWORK_PRIORITY if artwork_provider_enabled(provider))


def yugipedia_available():
    return artwork_provider_enabled("yugipedia")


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
    header = re.search(r"(?m)^[ \t]*\[artwork_sources\][ \t]*(?:#.*)?$", original)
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
            elif key in settings["artwork_sources"]:
                raise ValueError("Use plain provider names in the [artwork_sources] table to edit them from the CLI.")
        if provider in lines:
            first, last = lines[provider].span(1)
            section = section[:first] + str(enabled).lower() + section[last:]
        else:
            section = section.rstrip("\n") + "\n" + "".join(
                f"{key} = {str(value).lower()}\n" for key, value in priority.items() if key not in lines
            )
        updated = original[:start] + section + original[end:]
    elif "artwork_sources" not in settings:
        updated = original.rstrip("\n") + "\n\n" + source_table(priority)
    else:
        inline = re.search(r"(?m)^[ \t]*artwork_sources[ \t]*=[ \t]*\{[^\n]*?\}", original)
        if not inline:
            raise ValueError("Use an [artwork_sources] table to edit providers from the CLI.")
        values = ", ".join(f"{key} = {str(value).lower()}" for key, value in priority.items())
        updated = original[:inline.start()] + "artwork_sources = { " + values + " }" + original[inline.end():]
    saved = tomllib.loads(updated)["artwork_sources"]
    effective = provider_map(saved, CONFIG_PATH)
    if list(effective.items()) != list(priority.items()):
        raise ValueError("Could not preserve artwork provider order in the config.")
    write_config(updated)
    ARTWORK_PRIORITY[provider] = enabled
    return enabled


def update_boolean_setting(key, action):
    if key.startswith(ARTWORK_SETTING_PREFIX):
        provider = key.removeprefix(ARTWORK_SETTING_PREFIX)
        label = "Yugipedia gallery discovery" if provider == "yugipedia" else key
        return label, update_artwork_provider(provider, action)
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
        span = assignment_span(original, key)
        if span is None:
            raise ValueError(f"Edit {key} as a plain top-level setting in {CONFIG_PATH}.")
        start, end = span
        updated = original[:start] + setting + original[end:]
    else:
        intro = re.match(r"(?:[ \t]*(?:#[^\n]*)?\n)*", original)
        offset = intro.end()
        updated = original[:offset] + setting + original[offset:]
    write_config(updated)


def write_config(updated, path=None):
    path = CONFIG_PATH if path is None else path
    tomllib.loads(updated)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        handle.write(updated)
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
