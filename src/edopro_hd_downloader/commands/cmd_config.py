from edopro_hd_downloader import config
from edopro_hd_downloader.commands.typing import DownloaderCommand
from edopro_hd_downloader.commands.utils import get_args


BOOLEAN_ACTIONS = ("status", "enable", "disable", "toggle")


def show_boolean_setting(key, action):
    try:
        label, enabled = config.update_boolean_setting(key, action)
    except (OSError, ValueError) as error:
        print(error)
        return None
    print(f"{label} {'are' if key == 'yugipedia_enabled' else 'is'} {'enabled' if enabled else 'disabled'}.")
    if key == "logging_enabled" and action != "status":
        print("The logging change applies the next time you start the downloader.")
    return []


def manage_config(user_input):
    args = get_args(user_input).casefold().split()
    if not args:
        for key in config.boolean_setting_names():
            label, enabled = config.update_boolean_setting(key, "status")
            print(f"{key} = {str(enabled).lower()} ({label})")
        return []
    if len(args) in (1, 2) and args[0] in config.boolean_setting_names():
        action = args[1] if len(args) == 2 else "status"
        if action in BOOLEAN_ACTIONS:
            return show_boolean_setting(args[0], action)
    print("Use config <boolean setting> [status|enable|disable|toggle]. Run config to list settings.")
    return None


COMMAND_CONFIG = DownloaderCommand(
    "config", "lists or updates Boolean downloader settings", manage_config,
    "config [setting [status|enable|disable|toggle]]",
)
