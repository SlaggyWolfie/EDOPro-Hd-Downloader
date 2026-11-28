from contextlib import closing
from traceback import print_exc

from commands.setup import setup_commands, setup_folders
from commands.typing import download_stages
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
                            if error:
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
    main()
