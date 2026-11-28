from command_handler import CommandHandler
from commands.cmd_allcards import COMMAND_ALLCARDS
from commands.cmd_all import COMMAND_ALL, COMMAND_ALLBASE
from commands.cmd_altarts import COMMAND_ALTARTS
from commands.cmd_art import COMMAND_ART
from commands.cmd_auditpics import COMMAND_AUDITPICS
from commands.cmd_allfields import COMMAND_ALLFIELDS
from commands.cmd_alltokens import COMMAND_ALLTOKENS
from commands.cmd_cleanexif import COMMAND_CLEANEXIF
from commands.cmd_exit import COMMAND_EXIT
from commands.cmd_force import COMMAND_FORCE
from commands.cmd_help import COMMAND_HELP, HELP_ALIASES
from sync import COMMAND_SYNC
from constants import SETUP_CREATION_FOLDERS

from os import makedirs

def setup_commands():
	CommandHandler.add_command(COMMAND_ALL)
	CommandHandler.add_command(COMMAND_ALLBASE)
	CommandHandler.add_command(COMMAND_ALLCARDS)
	CommandHandler.add_command(COMMAND_ALLFIELDS)
	CommandHandler.add_command(COMMAND_EXIT)
	CommandHandler.add_command(COMMAND_FORCE)
	CommandHandler.add_command(COMMAND_HELP)
	for alias in HELP_ALIASES:
		CommandHandler.add_command(alias)
	CommandHandler.add_command(COMMAND_ALLTOKENS)
	CommandHandler.add_command(COMMAND_SYNC)
	CommandHandler.add_command(COMMAND_ART)
	CommandHandler.add_command(COMMAND_ALTARTS)
	CommandHandler.add_command(COMMAND_CLEANEXIF)
	CommandHandler.add_command(COMMAND_AUDITPICS)

def setup_folders():
	for f in SETUP_CREATION_FOLDERS:
		makedirs(f, exist_ok=True)
