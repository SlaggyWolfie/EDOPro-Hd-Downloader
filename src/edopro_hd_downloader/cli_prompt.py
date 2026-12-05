import re
import sys

from prompt_toolkit import PromptSession
from prompt_toolkit.completion import Completer, Completion

from edopro_hd_downloader.command_handler import CommandHandler
from edopro_hd_downloader.commands.cmd_help import ALIASES
from edopro_hd_downloader.commands.cmd_silent import DOWNLOAD_COMMANDS


CHAIN_SEPARATOR = re.compile(r"(?<!\\);")
SUBCOMMANDS = {
    "art": ("list", "use", "reset"),
    "artsources": ("list", "add", "remove", "check"),
    "purge": ("preview",),
    "purgeheavy": ("preview",),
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
        while words and words[0] in ("/force", "/silent"):
            modifiers.add(words.pop(0))

        command = words[0].removeprefix("/") if words else None
        command = ALIASES.get(command, command)
        if words and not words[0].startswith("/"):
            return

        if command is None or (command == "help" and len(words) == 1):
            names = set(CommandHandler.commands) - ALIASES.keys()
            if command is None and modifiers:
                names &= DOWNLOAD_COMMANDS | {"force", "silent"}
                names -= {modifier[1:] for modifier in modifiers}
            slash = "/" if not prefix or prefix.startswith("/") or command is None else ""
            choices = (slash + name for name in sorted(names))
        elif command in {"alt", "errata"} and "--yugipedia" not in words:
            choices = ("--yugipedia", "preview", "pin", "unpin") if command == "errata" and len(words) == 1 else ("--yugipedia",)
        elif len(words) == 1:
            choices = SUBCOMMANDS.get(command, ())
        else:
            return

        for choice in choices:
            if choice.startswith(prefix):
                yield Completion(choice, start_position=-len(prefix))


def input_reader():
    if sys.stdin.isatty() and sys.stdout.isatty():
        return PromptSession(completer=CommandCompleter(), complete_while_typing=False).prompt
    return input
