import re
import sys

from prompt_toolkit import PromptSession
from prompt_toolkit.completion import Completer, Completion

from edopro_hd_downloader.command_handler import CommandHandler
from edopro_hd_downloader.commands.cmd_help import ALIASES
from edopro_hd_downloader.commands.cmd_silent import DOWNLOAD_COMMANDS

from edopro_hd_downloader.preview import NATIVE_PREVIEWS, PLANNED_PREVIEWS, PREVIEW_FLAGS


CHAIN_SEPARATOR = re.compile(r"(?<!\\);")
SUBCOMMANDS = {
    "art": ("list", "use", "reset"),
    "artsources": ("list", "add", "remove", "check", "sync"),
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
        elif command in {"alt", "errata"} and "--yugipedia" not in words:
            choices = ("--yugipedia", "--preview", "pin", "unpin") if command == "errata" and len(words) == 1 else ("--yugipedia",)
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
    if sys.stdin.isatty() and sys.stdout.isatty():
        return PromptSession(completer=CommandCompleter(), complete_while_typing=False).prompt
    return input
