from contextlib import closing
import re
import sys
from traceback import print_exc

from edopro_hd_downloader.card_identity import refresh_anime_or_vg_ids, refresh_tbr_ids
from edopro_hd_downloader.commands.setup import setup_commands, setup_folders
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


def command_chain(user_input):
    # A backslash before a semicolon keeps it in a deck name or argument.
    return [
        part.strip().replace(r"\;", ";")
        for part in re.split(r"(?<!\\);", user_input)
        if part.strip()
    ] or [""]


def run_command(db, user_input):
    command = user_input.partition(" ")[0] if user_input.startswith("/") else "deck lookup"
    with command_console(command):
        refresh_tbr_ids()
        refresh_anime_or_vg_ids()
        result = handle_input(user_input)
        if result is None:
            print("Deck or command not found.")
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

    try:
        with closing(open_manifest()) as db:
            while True:
                for command in command_chain(input(INPUT_STRING)):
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
