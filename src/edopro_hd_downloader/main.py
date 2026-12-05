from contextlib import closing
import sys
from traceback import print_exc

from edopro_hd_downloader.archive_art import archive_session, directory_index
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
from edopro_hd_downloader.prerelease import resolve_prerelease_batch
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


def run_command(db, user_input):
    command = get_first_word(user_input)
    if not command:
        return True
    if CommandHandler.find_command(user_input) is None:
        print(f"Unknown command {command}. Type help to list commands.")
        return False
    directory_index.cache_clear()
    bulk = bulk_artwork_lookup(user_input)
    with command_console(command, report_timings=bulk), archive_session(bulk=bulk):
        refresh_tbr_ids()
        refresh_anime_or_vg_ids()
        result = handle_input(user_input)
        if result is None:
            return False
        for cards in download_stages(result):
            cards, sources = resolve_prerelease_batch(db, cards)
            results = download_batch(db, cards, sources=sources)
            for item in report_downloads(results, len(cards), "Download batch"):
                if item.outcome is Outcome.FAILED:
                    print_path = image_path(item.card).as_posix()
                    detail(f"{print_path} (ID {item.card.card_id}) - {item.error}")
    return True


def main():
    setup_folders()
    setup_commands()
    print(INTRO_STRING)
    read_input = input_reader()

    try:
        with closing(open_manifest()) as db:
            while True:
                for command in command_chain(read_input(INPUT_STRING)):
                    try:
                        if not run_command(db, command):
                            break
                    except DownloadPaused as error:
                        print(f"Download paused. {error}")
                        break
                    finally:
                        print()
    except (EOFError, KeyboardInterrupt):
        print()
    except Exception:
        print_exc()
        raise SystemExit(1)


def run():
    try:
        directory = configure_working_directory()
    except (OSError, ValueError) as error:
        print(f"Could not configure the working directory: {error}", file=sys.stderr)
        raise SystemExit(1) from error
    print(f"EDOPro directory: {directory}")
    print(f"Downloader data: {state_path('.')}")
    main()
