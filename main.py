from contextlib import closing
import sys
from traceback import print_exc

from requests import HTTPError

if __name__ == "__main__":
    sys.dont_write_bytecode = True

from commands.setup import setup_commands, setup_folders
from commands.typing import download_stages
from config import configure_working_directory, state_path
from constants import INPUT_STRING, INTRO_STRING
from input_handler import handle_input
from tracker import open_manifest
from web_access.downloader import download_batch
from web_access.request_helper import DownloadPaused


def main():
    setup_folders()
    setup_commands()
    print(INTRO_STRING)

    try:
        with closing(open_manifest()) as db:
            while True:
                try:
                    result = handle_input(input(INPUT_STRING))
                    if result is None:
                        print("Deck or command not found.")
                        continue
                    for cards in download_stages(result):
                        for index, (card, error) in enumerate(download_batch(db, cards), 1):
                            if (
                                card.artwork and isinstance(error, HTTPError)
                                and error.response is not None and error.response.status_code == 404
                            ):
                                print(f"Card {card.card_id}: cropped artwork is unavailable on YGOPRODeck (HTTP 404).")
                            elif error:
                                print(f"Card {card.card_id}: {error}")
                            print(f"Processed {index}/{len(cards)}", end="\r")
                        if cards:
                            print()
                except DownloadPaused as error:
                    print(f"Download paused. {error}")
    except (EOFError, KeyboardInterrupt):
        print()
    except Exception:
        print_exc()
        raise SystemExit(1)


if __name__ == "__main__":
    try:
        directory = configure_working_directory()
    except (OSError, ValueError) as error:
        print(f"Could not configure the working directory: {error}", file=sys.stderr)
        raise SystemExit(1) from error
    print(f"EDOPro directory: {directory}")
    print(f"Downloader data: {state_path('.')}")
    main()
