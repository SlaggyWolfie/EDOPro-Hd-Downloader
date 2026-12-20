import re
import sys

from prompt_toolkit import PromptSession
from prompt_toolkit.completion import Completer, Completion
from prompt_toolkit.output import create_output

from edopro_hd_downloader import config
from edopro_hd_downloader.commands.cmd_config import BOOLEAN_ACTIONS
from edopro_hd_downloader.session_log import log_input, logging_active, terminal_stream

from edopro_hd_downloader.command_handler import CommandHandler
from edopro_hd_downloader.commands.cmd_help import ALIASES
from edopro_hd_downloader.commands.cmd_silent import DOWNLOAD_COMMANDS

from edopro_hd_downloader.preview import NATIVE_PREVIEWS, PLANNED_PREVIEWS, PREVIEW_FLAGS


CHAIN_SEPARATOR = re.compile(r"(?<!\\);")
SUBCOMMANDS = {
    "art": ("list", "use", "reset"),
    "artsources": ("providers", "list", "add", "remove", "check", "sync"),
    "purge": ("--preview",),
    "purgeheavy": ("--preview",),
    "sync": ("now", "card", "set"),
    "yugipedia": ("enable", "disable", "toggle", "status"),
}


def command_chain(user_input):
    # A backslash before a semicolon keeps it in a deck name or argument.
    return [
        part.strip().replace(r"\;", ";")
        for part in CHAIN_SEPARATOR.split(user_input)
        if part.strip()
    ] or [""]


class CommandCompleter(Completer):
    def get_completions(self, document, complete_event):
        segment = CHAIN_SEPARATOR.split(document.text_before_cursor)[-1].lstrip()
        words = segment.split()
        prefix = "" if not segment or segment[-1].isspace() else words.pop()
        modifiers = set()
        while words and words[0].casefold() in ("force", "silent"):
            modifiers.add(words.pop(0).casefold())

        command = words[0].casefold() if words else None
        command = ALIASES.get(command, command)

        if command is None or (command == "help" and len(words) == 1):
            names = set(CommandHandler.commands) - ALIASES.keys()
            if command is None and modifiers:
                names &= DOWNLOAD_COMMANDS | {"force", "silent"}
                names -= modifiers
            choices = sorted(names)
        elif command in {"alt", "alltokens", "errata"} and "--yugipedia" not in words:
            choices = ("--yugipedia", "--preview", "pin", "unpin") if command == "errata" and len(words) == 1 else ("--yugipedia",)
        elif command == "config":
            choices = config.boolean_setting_names() if len(words) == 1 else BOOLEAN_ACTIONS if len(words) == 2 else ()
        elif command == "artsources" and len(words) == 1:
            choices = (*SUBCOMMANDS["artsources"], *config.ARTWORK_PRIORITY)
        elif command == "artsources" and len(words) == 2 and words[1] in config.ARTWORK_PRIORITY:
            choices = BOOLEAN_ACTIONS
        elif len(words) == 1:
            choices = SUBCOMMANDS.get(command, ())
        else:
            choices = ()

        if command in NATIVE_PREVIEWS | PLANNED_PREVIEWS and prefix.startswith("-") and not set(words).intersection(PREVIEW_FLAGS):
            choices = tuple(choices) + PREVIEW_FLAGS
        for choice in dict.fromkeys(choices):
            if choice.startswith(prefix.casefold()):
                yield Completion(choice, start_position=-len(prefix))


def input_reader():
    terminal = terminal_stream(sys.stdout)
    if sys.stdin.isatty() and terminal.isatty():
        reader = PromptSession(completer=CommandCompleter(), complete_while_typing=False,
                               output=create_output(stdout=terminal)).prompt
    elif logging_active():
        def reader(prompt):
            print(prompt, end="", file=terminal, flush=True)
            return input()
    else:
        return input

    def read(prompt):
        entered = reader(prompt)
        log_input(prompt + entered)
        return entered

    return read
