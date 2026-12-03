DOWNLOADER_VERSION = "3.6.10"
"""Program version"""

EDOPRO_PICS = "https://pics.projectignis.org:2096/pics/{}.jpg"

REQUEST_HEADERS    = {
	"User-Agent": f"EDOPro-HD-Downloader-Silly/{DOWNLOADER_VERSION}"
}
"""Header to be used in an HTTP request"""

INTRO_STRING = f"""EDOPro HD Downloader v{DOWNLOADER_VERSION}
Silly fork of NiiMiyo's downloader
Type "/help" for help"""
"""String to be used when starting the program"""

INPUT_STRING = "Insert deck name (without .ydk) or command: "
"""String that appears at user input"""

YGOPRODECK_CARDS_URL = "https://db.ygoprodeck.com/api/v7/cardinfo.php"
"""Base API URL for YGOProDeck"""

IMAGES_BASE_URL = "https://images.ygoprodeck.com/images/cards"
"""Base URL for images"""

CARD_CACHE_PATH = "./hd_cards_downloader_tracker"
"""Path to the cards cache file"""

FIELD_CACHE_PATH = "./hd_fields_downloader_tracker"
"""Path to the fields cache file"""

SETUP_CREATION_FOLDERS = ("pics/field",)
"""Folders needed on setup"""

ID_CONVERSION: dict[int, int] = {
	# Mecha Phantom Beast Token
	904186: 31533705
}
