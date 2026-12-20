from edopro_hd_downloader.command_handler import CommandHandler
from edopro_hd_downloader.commands.cmd_allcards import COMMAND_ALLCARDS
from edopro_hd_downloader.commands.cmd_all import COMMAND_ALL, COMMAND_ALLBASE, COMMAND_ALLNOPRERELEASE
from edopro_hd_downloader.commands.cmd_altarts import ALTARTS_ALIASES, COMMAND_ALTARTS
from edopro_hd_downloader.commands.cmd_art import COMMAND_ART
from edopro_hd_downloader.commands.cmd_art_sources import COMMAND_ART_SOURCES
from edopro_hd_downloader.commands.cmd_auditpics import COMMAND_AUDITPICS
from edopro_hd_downloader.commands.cmd_allfields import COMMAND_ALLFIELDS
from edopro_hd_downloader.commands.cmd_alltokens import COMMAND_ALLTOKENS
from edopro_hd_downloader.commands.cmd_checkupdate import COMMAND_CHECKUPDATE
from edopro_hd_downloader.commands.cmd_cleanexif import COMMAND_CLEANEXIF
from edopro_hd_downloader.commands.cmd_config import COMMAND_CONFIG
from edopro_hd_downloader.commands.cmd_clear import COMMAND_CLEAR
from edopro_hd_downloader.commands.cmd_deck import COMMAND_DECK
from edopro_hd_downloader.commands.cmd_exit import COMMAND_BYE, COMMAND_EXIT
from edopro_hd_downloader.commands.cmd_force import COMMAND_FORCE
from edopro_hd_downloader.commands.cmd_card_links import COMMAND_YGOPRODECK, COMMAND_YUGIPEDIA
from edopro_hd_downloader.commands.cmd_help import COMMAND_HELP, HELP_ALIASES
from edopro_hd_downloader.commands.cmd_pre_errata import COMMAND_PRE_ERRATA
from edopro_hd_downloader.commands.cmd_prerelease import COMMAND_PRERELEASE
from edopro_hd_downloader.commands.cmd_purge import COMMAND_PURGE, COMMAND_PURGEHEAVY
from edopro_hd_downloader.commands.cmd_reveal import COMMAND_REVEAL
from edopro_hd_downloader.commands.cmd_silent import COMMAND_SILENT
from edopro_hd_downloader.commands.cmd_why import COMMAND_WHY
from edopro_hd_downloader.sync import COMMAND_SYNC
from edopro_hd_downloader.constants import SETUP_CREATION_FOLDERS

from os import makedirs

def setup_commands():
	CommandHandler.add_command(COMMAND_ALL)
	CommandHandler.add_command(COMMAND_ALLBASE)
	CommandHandler.add_command(COMMAND_ALLNOPRERELEASE)
	CommandHandler.add_command(COMMAND_ALLCARDS)
	CommandHandler.add_command(COMMAND_ALLFIELDS)
	CommandHandler.add_command(COMMAND_DECK)
	CommandHandler.add_command(COMMAND_EXIT)
	CommandHandler.add_command(COMMAND_BYE)
	CommandHandler.add_command(COMMAND_FORCE)
	CommandHandler.add_command(COMMAND_SILENT)
	CommandHandler.add_command(COMMAND_HELP)
	for alias in HELP_ALIASES:
		CommandHandler.add_command(alias)
	CommandHandler.add_command(COMMAND_ALLTOKENS)
	CommandHandler.add_command(COMMAND_SYNC)
	CommandHandler.add_command(COMMAND_ART)
	CommandHandler.add_command(COMMAND_ART_SOURCES)
	CommandHandler.add_command(COMMAND_ALTARTS)
	for alias in ALTARTS_ALIASES:
		CommandHandler.add_command(alias)
	CommandHandler.add_command(COMMAND_CLEANEXIF)
	CommandHandler.add_command(COMMAND_CLEAR)
	CommandHandler.add_command(COMMAND_CONFIG)
	CommandHandler.add_command(COMMAND_AUDITPICS)
	CommandHandler.add_command(COMMAND_PURGE)
	CommandHandler.add_command(COMMAND_PURGEHEAVY)
	CommandHandler.add_command(COMMAND_PRERELEASE)
	CommandHandler.add_command(COMMAND_PRE_ERRATA)
	CommandHandler.add_command(COMMAND_CHECKUPDATE)
	CommandHandler.add_command(COMMAND_YGOPRODECK)
	CommandHandler.add_command(COMMAND_YUGIPEDIA)
	CommandHandler.add_command(COMMAND_WHY)
	CommandHandler.add_command(COMMAND_REVEAL)

def setup_folders():
	for f in SETUP_CREATION_FOLDERS:
		makedirs(f, exist_ok=True)
