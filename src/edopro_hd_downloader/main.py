from contextlib import closing, nullcontext
from datetime import datetime
import sys
from traceback import print_exc

from edopro_hd_downloader.card_identity import card_label
from edopro_hd_downloader.session_log import file_link
from edopro_hd_downloader.archive_art import archive_session, directory_index
from edopro_hd_downloader.web_access.scan_cache import scan_session
from edopro_hd_downloader.card_identity import refresh_anime_or_vg_ids, refresh_tbr_ids
from edopro_hd_downloader.cli_prompt import command_chain, input_reader
from edopro_hd_downloader.commands.setup import setup_commands, setup_folders
from edopro_hd_downloader.command_handler import CommandHandler
from edopro_hd_downloader.commands.utils import get_first_word
from edopro_hd_downloader.commands.typing import download_stages
from edopro_hd_downloader.config import configure_working_directory, state_path
from edopro_hd_downloader.console import command_console, detail
from edopro_hd_downloader.constants import INPUT_STRING, INTRO_STRING
from edopro_hd_downloader.download_progress import report_downloads
from edopro_hd_downloader.input_handler import handle_input
from edopro_hd_downloader.preview import NATIVE_PREVIEWS, PLANNED_PREVIEWS, preview_input, report_plan
from edopro_hd_downloader.prerelease import resolve_prerelease_batch
from edopro_hd_downloader.run_results import json_results
from edopro_hd_downloader.session_log import log_input, session_log
from edopro_hd_downloader.tracker import image_path, open_manifest
from edopro_hd_downloader.web_access.downloader import Outcome, download_batch
from edopro_hd_downloader.web_access.request_helper import DownloadPaused


def bulk_artwork_lookup(user_input):
    words = user_input.casefold().split()
    while words and words[0] in {"force", "silent"}:
        words.pop(0)
    if not words:
        return False
    command, *args = words
    if command in {"alt", "altart", "altarts", "prerelease", "errata"}:
        return not any(arg != "--yugipedia" for arg in args)
    if command == "sync":
        return args[:1] != ["card"]
    return command in {
        "deck",
        "all", "allbase", "allcards", "allfields", "allnoprerelease", "alltokens",
    }


def run_command(db, user_input, *, fail_on_download_error=False):
    command = get_first_word(user_input)
    if not command:
        return True
    if CommandHandler.find_command(user_input) is None:
        print(f"Unknown command {command}. Type help to list commands.")
        return False
    directory_index.cache_clear()
    bulk = bulk_artwork_lookup(user_input)
    with command_console(command, report_timings=bulk), archive_session(bulk=bulk), scan_session():
        refresh_tbr_ids()
        refresh_anime_or_vg_ids()
        preview = preview_input(user_input)
        if preview is not None:
            target, args, force = preview
            if target in PLANNED_PREVIEWS:
                return report_plan(db, target, args, force)
            if target not in NATIVE_PREVIEWS:
                print(f"{target or 'This command'} does not support --preview.")
                return False
            user_input = f"{target} preview {args}".rstrip()
        result = handle_input(user_input)
        if result is None:
            return False
        failed = False
        for cards in download_stages(result):
            cards, sources = resolve_prerelease_batch(db, cards)
            results = download_batch(db, cards, sources=sources)
            for item in report_downloads(results, len(cards), "Download batch", db=db):
                path = image_path(item.card)
                if item.outcome is Outcome.FAILED:
                    failed = True
                    detail(f"{file_link(path)} - {card_label(db, item.card.card_id)} (ID {item.card.card_id}) - {item.error}")
    return not (failed and fail_on_download_error)


def argument_commands(argv):
    if len(argv) == 1:
        return command_chain(argv[0])
    commands = []
    words = []
    for arg in argv:
        if arg == ";":
            if words:
                commands.append(" ".join(words))
                words.clear()
        else:
            words.append(arg)
    if words:
        commands.append(" ".join(words))
    return commands


def run_commands(db, commands, *, unattended=False):
    for command in commands:
        if unattended:
            log_input(INPUT_STRING + command)
        try:
            if not run_command(db, command, fail_on_download_error=unattended):
                return False
        except DownloadPaused as error:
            print(f"Download paused. {error}")
            if unattended:
                raise SystemExit(75)
            return False
        finally:
            print()
    return True


def main(argv=()):
    setup_folders()
    setup_commands()
    print(INTRO_STRING)

    try:
        with closing(open_manifest()) as db:
            if argv:
                if not run_commands(db, argument_commands(argv), unattended=True):
                    raise SystemExit(1)
                return
            read_input = input_reader()
            while True:
                run_commands(db, command_chain(read_input(INPUT_STRING)))
    except KeyboardInterrupt:
        print()
        if argv:
            raise SystemExit(130)
    except EOFError:
        print()
    except Exception:
        print_exc()
        raise SystemExit(1)


def run():
    argv = sys.argv[1:]
    json_mode = bool(argv and argv[0] == "--json")
    if json_mode:
        argv = argv[1:]
    with json_results() if json_mode else nullcontext():
        if json_mode and not argv:
            print("Supply a command after --json.", file=sys.stderr)
            raise SystemExit(1)
        run_configured(argv)


def run_configured(argv):
    started = datetime.now().astimezone()
    try:
        directory = configure_working_directory()
    except (OSError, ValueError) as error:
        print(f"Could not configure the working directory: {error}", file=sys.stderr)
        raise SystemExit(1) from error
    with session_log(started):
        print(f"EDOPro directory: {directory}")
        print(f"Downloader data: {state_path('.')}")
        main(argv)
