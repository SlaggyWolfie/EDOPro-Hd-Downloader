from edopro_hd_downloader import config
from edopro_hd_downloader.commands.typing import DownloaderCommand


ARTWORK_SOURCE_HELP = (
    "Use /artsources list, /artsources add <path>, or /artsources remove <number or path>.\n"
    "Folders are searched recursively for images and archives.\n"
    "One possible source for Japanese artwork is Duelists Unite's Japanese Card Pics thread.\n"
    "Download the archive separately, then add its local path.\n"
    "https://duelistsunite.org/t/japanese-card-pics/115"
)


def artwork_sources(user_input):
    _, _, args = user_input.partition(" ")
    args = args.lstrip()
    action, _, value = args.partition(" ")
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
        value = value[1:-1]
    sources = list(config.ARTWORK_SOURCES)
    if action in ("", "list") and not value:
        if not sources:
            print("No local artwork sources configured.")
        for index, source in enumerate(sources, 1):
            print(f"{index}. {source}")
        return []
    if action not in ("add", "remove") or not value:
        print(ARTWORK_SOURCE_HELP)
        return []
    try:
        if config.CONFIG_PATH is None:
            raise ValueError("No downloader config file is loaded.")
        if action == "remove" and value.isascii() and value.isdecimal():
            index = int(value) - 1
            if not 0 <= index < len(sources):
                raise ValueError("Choose a source number from /artsources list.")
            source = sources[index]
        else:
            source = config.configured_path({"source": value}, config.CONFIG_PATH, "source")
        if action == "add":
            if source in sources:
                raise ValueError("That source is already configured.")
            if not source.exists():
                raise ValueError(f"Source does not exist: {source}")
            sources.append(source)
        else:
            if source not in sources:
                raise ValueError("That source is not configured.")
            sources.remove(source)
        config.write_setting("artwork_sources", [str(path) for path in sources])
        config.ARTWORK_SOURCES = tuple(sources)
        print(f"{'Added' if action == 'add' else 'Removed'} artwork source {source}")
    except (OSError, ValueError) as error:
        print(error)
    return []


COMMAND_ART_SOURCES = DownloaderCommand(
    "artsources", "lists, adds, or removes local artwork folders and archives", artwork_sources,
    "artsources [list|add|remove]",
)
