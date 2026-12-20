from contextlib import closing
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from edopro_hd_downloader.session_log import file_link, source_link
from edopro_hd_downloader.card_identity import card_label, api_identity, local_card_name
from edopro_hd_downloader.commands.cmd_altarts import is_passcode, local_aliases
from edopro_hd_downloader.commands.typing import DownloaderCommand
from edopro_hd_downloader.commands.utils import get_args
from edopro_hd_downloader.tracker import image_record, open_manifest


def explain_artwork(user_input):
    ids = get_args(user_input).split()
    if not ids or not all(is_passcode(code) for code in ids):
        print("Use why <ID> [more IDs].")
        return []
    aliases = local_aliases()
    with closing(open_manifest()) as db:
        for code in dict.fromkeys(map(int, ids)):
            identity = api_identity(db, code)
            name = local_card_name(code)
            if name == "name unavailable" and identity:
                name = identity[0]
            print(f"{card_label(db, code, name)} (ID {code})")
            if code in aliases:
                print(f"  EDOPro artwork alias for {aliases[code]}")
            if identity:
                print(f"  YGOPRODeck base ID: {identity[1]}")
            for folder in (Path("pics"), Path("pics/field")):
                path = folder / f"{code}.jpg"
                existing = next((p for ext in (".jpg", ".jpeg", ".png", ".webp")
                                 if (p := path.with_suffix(ext)).is_file()), None)
                record = image_record(db, existing or path)
                print(f"  {file_link(existing or path)}: {'present' if existing else 'missing'}")
                digest = sha256(existing.read_bytes()).hexdigest() if existing else None
                if record:
                    trust = "verified file hash" if digest and digest == record["digest"] else "unverified file hash"
                    print(f"    Recorded source ({trust}): {source_link(record['url'])}")
                historical = db.execute("SELECT digest, method FROM historical_verification WHERE path = ?",
                                        (path.as_posix(),)).fetchone()
                if historical and historical["digest"] == digest:
                    print(f"    Historical artwork: {historical['method']}")
                miss = db.execute("SELECT reason FROM unavailable_images WHERE path = ?", (path.as_posix(),)).fetchone()
                if miss:
                    print(f"    Last unavailable result: {miss['reason']}")
                for attempt in db.execute(
                    "SELECT provider, result, checked_at FROM artwork_attempts WHERE path = ? ORDER BY provider",
                    (path.as_posix(),),
                ):
                    checked = datetime.fromtimestamp(attempt["checked_at"]).isoformat(sep=" ", timespec="seconds")
                    print(f"    {attempt['provider']}: {attempt['result']} ({checked})")
    return []


COMMAND_WHY = DownloaderCommand(
    "why", "explains saved artwork decisions without contacting image providers", explain_artwork, "why <ID> [more IDs]",
)
