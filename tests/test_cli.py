from contextlib import closing, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch

from edopro_hd_downloader.commands.cmd_clear import clear
from edopro_hd_downloader.commands.typing import DownloadCard
from edopro_hd_downloader.console import command_console, detail, format_elapsed, spinner
from edopro_hd_downloader.main import command_chain, main
from edopro_hd_downloader.tracker import open_manifest
from edopro_hd_downloader.web_access.downloader import DownloadResult, Outcome
from edopro_hd_downloader.web_access.request_helper import DownloadPaused


class CliTest(unittest.TestCase):
    def run_cli(self, *commands, paused=False):
        events = []

        def sync(command):
            events.append(command)
            with closing(open_manifest()) as db, db:
                db.execute("INSERT INTO settings VALUES ('catalogue_version', '1')")

        def download(db, cards, *, sources):
            if cards:
                events.append(tuple(cards))
                detail("Image detail from test batch.")
                if paused:
                    raise DownloadPaused("test cooldown")
            for card in cards:
                yield DownloadResult(card, Outcome.SAVED)

        def altarts(requested):
            events.append('altarts' if requested is None else requested)
            return [DownloadCard(11, False)], set(), {}

        def prerelease(command):
            events.append(command)
            return [DownloadCard(12, False)]

        previous = Path.cwd()
        output = StringIO()
        with TemporaryDirectory() as directory:
            os.chdir(directory)
            try:
                with (
                    patch("builtins.input", side_effect=[*commands, "exit"]),
                    patch("edopro_hd_downloader.commands.cmd_all.run_sync", side_effect=sync),
                    patch("edopro_hd_downloader.commands.cmd_all.get_all_cards_and_fields", return_value=([10], [20])),
                    patch("edopro_hd_downloader.commands.cmd_all.update_catalogue"),
                    patch("edopro_hd_downloader.commands.cmd_altarts.find_alternates", side_effect=altarts),
                    patch("edopro_hd_downloader.commands.cmd_altarts.download_extended_art", side_effect=lambda ids: events.append(("extended", ids))),
                    patch("edopro_hd_downloader.commands.cmd_all.download_prerelease", side_effect=prerelease),
                    patch("edopro_hd_downloader.main.download_batch", side_effect=download),
                    redirect_stdout(output),
                    self.assertRaises(SystemExit) as exit_error,
                ):
                    main()
                self.assertEqual(exit_error.exception.code, 0)
            finally:
                os.chdir(previous)
        return events, output.getvalue()

    def test_preview_aliases_plan_without_executing_downloads(self):
        module = "edopro_hd_downloader.commands.cmd_deck"
        with patch(f"{module}.get_deck", return_value=[DownloadCard(10, False)]) as deck:
            events, output = self.run_cli(
                'deck "My --preview Deck" --preview',
                'force silent deck "My --preview Deck" --dry-run',
                'deck "My --preview Deck" -dry',
            )
        self.assertEqual(events, [])
        self.assertEqual([call.args for call in deck.call_args_list], [("My --preview Deck",)] * 3)
        self.assertEqual(output.count("Preview for deck: 1 image paths"), 3)
        self.assertIn("pics/10.jpg", output)

    def test_preview_guards_mutating_and_existing_commands(self):
        with patch("edopro_hd_downloader.main.handle_input", return_value=[]) as action:
            from contextlib import closing
            from tempfile import TemporaryDirectory
            from edopro_hd_downloader.main import run_command

            previous = Path.cwd()
            with TemporaryDirectory() as directory:
                os.chdir(directory)
                try:
                    from edopro_hd_downloader.commands.setup import setup_commands
                    setup_commands()
                    with closing(open_manifest()) as db, redirect_stdout(StringIO()):
                        self.assertTrue(run_command(db, "purge --dry-run"))
                        self.assertTrue(run_command(db, "errata --yugipedia -dry 77"))
                        self.assertFalse(run_command(db, "clear --preview"))
                finally:
                    os.chdir(previous)
        self.assertEqual([call.args[0] for call in action.call_args_list], [
            "purge preview", "errata preview --yugipedia  77",
        ])

    def test_session_log_keeps_text_and_excludes_live_terminal_frames(self):
        from contextlib import redirect_stderr
        from datetime import datetime
        import sys

        from edopro_hd_downloader import config
        from edopro_hd_downloader.session_log import log_input, session_log, terminal_stream

        with TemporaryDirectory() as directory:
            state = Path(directory)
            with (
                patch.object(config, "STATE_DIRECTORY", state),
                patch.object(config, "LOGGING_ENABLED", False),
                session_log(datetime(2026, 12, 6, 10)),
            ):
                self.assertFalse((state / "logs").exists())
            with (
                patch.object(config, "STATE_DIRECTORY", state),
                patch.object(config, "LOGGING_ENABLED", True),
                redirect_stdout(StringIO()) as terminal,
                redirect_stderr(StringIO()),
                session_log(datetime(2026, 12, 6, 10)),
            ):
                log_input("Enter command: help")
                print("summary")
                print("diagnostic", file=sys.stderr)
                terminal_stream(sys.stdout).write("\rspinner")
            path, = (state / "logs").glob("edopro-hd-downloader-log-*.txt")
            transcript = path.read_text(encoding="utf-8")
            self.assertIn("Enter command: help\nsummary\ndiagnostic", transcript)
            self.assertNotIn("spinner", transcript)
            self.assertIn("spinner", terminal.getvalue())

    def test_json_results_report_failures_and_keep_stdout_machine_readable(self):
        from contextlib import redirect_stderr
        from edopro_hd_downloader.main import run
        from edopro_hd_downloader.run_results import image_result

        def fail(argv):
            print("human log")
            image_result(Path("pics/77.jpg"), "failed", error="broken scan")
            raise SystemExit(75)

        with (
            patch("sys.argv", ["edopro", "--json", "all"]),
            patch("edopro_hd_downloader.main.run_configured", side_effect=fail) as launch,
            redirect_stdout(StringIO()) as output,
            redirect_stderr(StringIO()) as errors,
            self.assertRaises(SystemExit) as failure,
        ):
            run()
        launch.assert_called_once_with(["all"])
        self.assertEqual(failure.exception.code, 75)
        self.assertIn("human log", errors.getvalue())
        result = json.loads(output.getvalue())
        self.assertEqual(result["exit_code"], 75)
        self.assertEqual(result["counts"], {"failed": 1})
        self.assertEqual(result["images"][0]["id"], 77)

    def test_executable_arguments_run_without_reading_stdin(self):
        from edopro_hd_downloader.main import argument_commands

        self.assertEqual(argument_commands(["help deck; why 77"]), ["help deck", "why 77"])
        self.assertEqual(argument_commands(["deck", "A; B.ydk", ";", "help", "deck"]),
                         ["deck A; B.ydk", "help deck"])
        previous = Path.cwd()
        with TemporaryDirectory() as directory:
            os.chdir(directory)
            try:
                with (
                    patch("edopro_hd_downloader.main.input_reader", side_effect=AssertionError("interactive prompt")),
                    patch("edopro_hd_downloader.commands.cmd_deck.get_deck", return_value=[]) as deck,
                    redirect_stdout(StringIO()) as output,
                ):
                    main(["deck", "A; B.ydk", ";", "help", "deck"])
                    deck.assert_called_once_with("A; B.ydk")
                    self.assertIn("deck <name or path>", output.getvalue())
                    with self.assertRaises(SystemExit) as failure:
                        main(["unknown", ";", "deck", "Never"])
                    self.assertEqual(failure.exception.code, 1)
                    deck.assert_called_once()
            finally:
                os.chdir(previous)

    def test_all_stages_and_bulk_only(self):
        base = (DownloadCard(10, False), DownloadCard(20, True))
        prerelease = (DownloadCard(12, False),)
        events, output = self.run_cli("allbase", "all", "allnoprerelease")
        self.assertEqual(events, [
            base, "sync", base, "prerelease", prerelease, "altarts", (DownloadCard(11, False),), base,
        ])
        self.assertIn("Download batch finished: 2/2 handled", output)
        self.assertIn("2 new images saved", output)

    def test_chained_commands_run_in_order_with_independent_modifiers(self):
        forced = (DownloadCard(10, False, True), DownloadCard(20, True, True))
        normal = (DownloadCard(10, False), DownloadCard(20, True))
        events, output = self.run_cli("silent force allbase; allbase; bye; allbase")
        self.assertEqual(events, [forced, normal])
        self.assertEqual(output.count("Image detail from test batch."), 1)
        self.assertEqual(command_chain(r" Deck\; Variant ; ; help "), ["Deck; Variant", "help"])

    def test_deck_is_an_explicit_command(self):
        module = "edopro_hd_downloader.commands.cmd_deck"
        with patch(f"{module}.get_deck", return_value=[DownloadCard(10, False)]) as get_deck:
            events, output = self.run_cli('silent force deck "My  Deck.ydk"', "My Deck", "/all")
        get_deck.assert_called_once_with("My  Deck.ydk")
        self.assertEqual(events, [(DownloadCard(10, False, True),)])
        self.assertIn("Unknown command My.", output)
        self.assertIn("Unknown command /all.", output)

    def test_chain_stops_on_unknown_command_or_download_pause(self):
        self.assertEqual(self.run_cli("/unknown; allbase")[0], [])
        base = (DownloadCard(10, False), DownloadCard(20, True))
        events, output = self.run_cli("allbase; allbase", paused=True)
        self.assertEqual(events, [base])
        self.assertIn("Download paused.", output)

    def test_all_uses_saved_catalogue_for_cards_and_fields(self):
        from edopro_hd_downloader.commands.cmd_all import all_stages
        previous = Path.cwd()
        with TemporaryDirectory() as directory:
            os.chdir(directory)
            try:
                with closing(open_manifest()) as db, db:
                    db.execute("INSERT INTO settings VALUES ('catalogue_version', '4')")
                    record = {"id": 20, "field": True, "images": [{"id": 20}], "formats": []}
                    db.execute("INSERT INTO catalogue VALUES (?, ?)", (20, json.dumps(record)))
                with (
                    patch("edopro_hd_downloader.commands.cmd_all.update_catalogue") as refresh,
                    patch("edopro_hd_downloader.commands.cmd_all.get_all_cards_and_fields") as remote,
                    redirect_stdout(StringIO()),
                ):
                    self.assertEqual(list(all_stages("all", include_prerelease=False)), [
                        [DownloadCard(20, False), DownloadCard(20, True)],
                    ])
                    refresh.assert_called_once()
                    remote.assert_not_called()
            finally:
                os.chdir(previous)

    def test_altarts_runs_extended_art_after_normal_downloads(self):
        events, output = self.run_cli("altarts --yugipedia 501")
        self.assertEqual(events, [{501}, (DownloadCard(11, False),), ("extended", {501})])
        _, output = self.run_cli("overframe", "extendedart")
        self.assertEqual(output.count("Unknown command "), 2)

    def test_clear_allows_all_to_initialize_sync_again(self):
        events, output = self.run_cli("all; clear; all")
        self.assertEqual(events.count("sync"), 2)
        self.assertIn("Downloader database reset.", output)

    def test_clear_keeps_images_and_does_not_reimport_legacy_history(self):
        previous = Path.cwd()
        with TemporaryDirectory() as directory:
            os.chdir(directory)
            try:
                Path("pics").mkdir()
                image = Path("pics/77.jpg")
                image.write_bytes(b"existing image")
                Path("hd_cards_downloader_tracker").write_text("77", encoding="utf-8")
                with closing(open_manifest()) as already_open, already_open:
                    already_open.execute("INSERT INTO settings VALUES ('catalogue_version', '4')")
                    already_open.execute("INSERT INTO overrides VALUES (77, 'Example', 'sample.jpg')")
                    already_open.execute("CREATE TABLE example_cache (value TEXT)")
                    already_open.execute("INSERT INTO example_cache VALUES ('cached')")
                with redirect_stdout(StringIO()):
                    clear("clear")
                with closing(open_manifest()) as db:
                    for table in ("images", "catalogue", "pending", "overrides", "example_cache"):
                        self.assertEqual(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0)
                    self.assertIsNone(db.execute("SELECT 1 FROM settings WHERE key = 'catalogue_version'").fetchone())
                self.assertEqual(image.read_bytes(), b"existing image")
                self.assertTrue(Path("hd_cards_downloader_tracker").is_file())
            finally:
                os.chdir(previous)

    def test_force_all_and_pause(self):
        base = (DownloadCard(10, False, True), DownloadCard(20, True, True))
        events, _ = self.run_cli("force all")
        self.assertEqual(events, ["sync", base, "prerelease", (DownloadCard(12, False, True),),
                                  "altarts", (DownloadCard(11, False, True),)])
        events, output = self.run_cli("all", paused=True)
        self.assertEqual(events, ["sync", (DownloadCard(10, False), DownloadCard(20, True))])
        self.assertIn("Download paused.", output)
        self.assertIn("Download batch stopped: 0/2 handled", output)

    def test_silent_can_combine_with_force_and_resets_after_the_command(self):
        for command in ("silent force allbase", "force silent allbase"):
            events, output = self.run_cli(command, "allbase")
            self.assertTrue(all(card.force for card in events[0]))
            self.assertTrue(all(not card.force for card in events[1]))
            self.assertIn("2/2  Downloading artwork (finished)", output)
            self.assertEqual(output.count("Image detail from test batch."), 1)
            self.assertNotIn("\r", output)

    def test_verbose_output_separates_details_progress_and_stages(self):
        with patch("edopro_hd_downloader.download_progress.UPDATE_INTERVAL", 0):
            _, output = self.run_cli("all")
        self.assertIn("image entries.\n\nImage detail from test batch.", output)
        self.assertIn("test batch.\n\nDownload batch: 1/2 handled", output)
        self.assertRegex(output, r"0 failed\. \d+\.\d+s elapsed\.\n\nDownload batch finished")
        self.assertIn("0 failed\n\nProcessing prerelease artwork...", output)

    def test_download_summary_hides_only_zero_skip_reasons(self):
        from edopro_hd_downloader.download_progress import report_downloads

        results = [DownloadResult(DownloadCard(10, False), Outcome.RUSH)]
        with redirect_stdout(StringIO()) as output:
            list(report_downloads(results, len(results), "Download batch"))
        self.assertIn("1 skipped (Rush Duel)", output.getvalue())
        self.assertNotIn("0 skipped", output.getvalue())

    def test_live_counter_does_not_replace_regular_terminal_messages(self):
        class Terminal(StringIO):
            saw_counter = Event()

            def isatty(self):
                return True

            def write(self, text):
                result = super().write(text)
                if "0/2  Downloading artwork" in text:
                    self.saw_counter.set()
                return result

        terminal = Terminal()
        with redirect_stdout(terminal), command_console("all"):
            print("Download batch started.")
            with spinner(lambda: "0/2  Downloading artwork"):
                self.assertTrue(terminal.saw_counter.wait(3))
                print("Missing image: test.jpg")
            print("Download batch finished.")
        output = terminal.getvalue()
        self.assertIn("Download batch started.\n", output)
        self.assertIn("Missing image: test.jpg\n", output)
        self.assertIn("Download batch finished.\n", output)
        self.assertRegex(output, r"Downloading artwork  \d+\.\d+s elapsed")
        self.assertRegex(output, r"all elapsed time: \d+\.\d+s\.\n$")

    def test_altarts_aliases_and_yugipedia_opt_in(self):
        from edopro_hd_downloader import config

        with patch.dict(config.ARTWORK_PRIORITY, yugipedia=False):
            events, output = self.run_cli("alt 501", "altart 502 --yugipedia")
            self.assertFalse(config.yugipedia_available())
        self.assertEqual(events, [
            {501}, (DownloadCard(11, False),), {502}, (DownloadCard(11, False),), ("extended", {502}),
        ])
        _, output = self.run_cli("help altarts", "help man")
        self.assertIn("alt [--yugipedia] [ID ...] -", output)
        self.assertIn("help [command] -", output)

    def test_cli_changes_artwork_source_and_yugipedia_settings(self):
        import tomllib
        from edopro_hd_downloader import config

        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / config.CONFIG_NAME
            source = root / "Artwork  Folder"
            source.mkdir()
            path.write_text('local_artwork_source_paths = [\n] # sources\nworking_directory = "keep"\n')
            with (
                patch.object(config, "CONFIG_PATH", path),
                patch.object(config, "LOCAL_ARTWORK_SOURCES", ()),
                patch.object(config, "ARTWORK_PRIORITY", {**config.DEFAULT_ARTWORK_PRIORITY, "yugipedia": True}),
            ):
                _, output = self.run_cli(
                    'artsources add "Artwork  Folder"', "artsources list",
                    "yugipedia disable", "yugipedia status", "yugipedia toggle",
                    "artsources remove 1",
                )
                settings = tomllib.loads(path.read_text())
                self.assertEqual(settings["working_directory"], "keep")
                self.assertEqual(settings["local_artwork_source_paths"], [])
                self.assertTrue(settings["artwork_sources"]["yugipedia"])
                self.assertIn(f"1. {source.resolve()}", output)
                self.assertIn("Yugipedia gallery discovery is disabled.", output)
                self.assertIn("Yugipedia gallery discovery is enabled.", output)

    def test_config_provider_toggle_preserves_toml_priority_and_verified_access(self):
        import tomllib
        from edopro_hd_downloader import config

        with TemporaryDirectory() as directory:
            path = Path(directory) / config.CONFIG_NAME
            path.write_text(
                '[artwork_sources]\nyugipedia = true # gallery\n'
                'local_artwork_sources = true\nygoprodeck = true\nyugipedia_verified = true\n', encoding="utf-8"
            )
            with (
                patch.object(config, "CONFIG_PATH", path),
                patch.object(config, "ARTWORK_PRIORITY", {
                    "yugipedia": True, "local_artwork_sources": True, "ygoprodeck": True, "yugipedia_verified": True,
                }),
            ):
                _, output = self.run_cli(
                    "config artwork_sources.yugipedia enable",
                    "artsources ygoprodeck toggle",
                    "yugipedia disable",
                )
                self.assertIn("Yugipedia gallery discovery is disabled", output)
                self.assertFalse(config.artwork_provider_enabled("yugipedia"))
                self.assertTrue(config.artwork_provider_enabled("yugipedia_verified"))
                self.assertFalse(config.artwork_provider_enabled("ygoprodeck"))
                updated = path.read_text(encoding="utf-8")
                self.assertIn("yugipedia = false # gallery", updated)
                self.assertEqual(list(tomllib.loads(updated)["artwork_sources"]),
                                 ["yugipedia", "local_artwork_sources", "ygoprodeck", "yugipedia_verified"])

    def test_logged_image_links_use_file_uris_without_terminal_escapes(self):
        from edopro_hd_downloader.session_log import LoggedStream, Transcript, file_link

        terminal, log = StringIO(), StringIO()
        with (
            patch("edopro_hd_downloader.session_log.logging_active", return_value=True),
            redirect_stdout(LoggedStream(terminal, Transcript(log))),
        ):
            print(file_link(Path("pics/field/123.jpg")))
        expected = f"pics/field/123.jpg <{(Path.cwd() / 'pics/field/123.jpg').as_uri()}>\n"
        self.assertEqual(log.getvalue(), expected)
        self.assertEqual(terminal.getvalue(), expected)

    def test_pending_transfers_label_source_and_artwork_types(self):
        from edopro_hd_downloader.console import live_step
        from edopro_hd_downloader.web_access.downloader import ImageRequest, finish_transfers

        source = "https://images.ygoprodeck.com/example.jpg"
        pending = {
            1: (DownloadCard(10, False), ImageRequest(Path("pics/10.jpg"), source, None, {})),
            2: (DownloadCard(20, True), ImageRequest(Path("pics/field/20.jpg"), source, None, {})),
        }
        with command_console():
            status = live_step("Checking local image cache")

            def wait_for_result(*args, **kwargs):
                self.assertEqual(status(), "YGOPRODeck: full cards and Field Spell crops")
                return (), ()

            with patch("edopro_hd_downloader.web_access.downloader.wait", side_effect=wait_for_result):
                self.assertEqual(list(finish_transfers(None, pending)), [])
            self.assertEqual(status(), "Checking local image cache")

    def test_nested_steps_do_not_double_count_elapsed_time(self):
        from edopro_hd_downloader.console import measure_step

        with (
            redirect_stdout(StringIO()) as output,
            patch("edopro_hd_downloader.console.monotonic", side_effect=[0, 0, 0, 1, 3, 5, 5]),
            command_console("all", report_timings=True),
        ):
            with measure_step("local artwork"):
                with measure_step("unpacking"):
                    pass
        self.assertIn("Time by step: local artwork 3.0s, unpacking 2.0s.", output.getvalue())

    def test_elapsed_time_uses_minutes_and_hours(self):
        for seconds, expected in (
            (12.4, "12.4s"), (59.99, "1m 00.0s"), (62.4, "1m 02.4s"),
            (3599.99, "1h 00m 00.0s"), (3662.4, "1h 01m 02.4s"), (86400, "24h 00m 00.0s"),
        ):
            with self.subTest(seconds=seconds):
                self.assertEqual(format_elapsed(seconds), expected)

    def test_errata_yugipedia_override_is_scoped_to_one_command(self):
        from edopro_hd_downloader import config

        with (
            patch.dict(config.ARTWORK_PRIORITY, yugipedia=False),
            patch("edopro_hd_downloader.commands.cmd_pre_errata.download_errata",
                  side_effect=lambda ids: self.assertTrue(config.yugipedia_available()) or []) as download,
        ):
            _, output = self.run_cli("errata; errata 96782896 --yugipedia; yugipedia status")
        download.assert_called_once_with(["96782896"])
        self.assertIn("Run errata --yugipedia", output)
        self.assertIn("Yugipedia gallery discovery is disabled.", output)

    def test_tab_completion_uses_command_context(self):
        from prompt_toolkit.completion import CompleteEvent
        from prompt_toolkit.document import Document

        from edopro_hd_downloader.cli_prompt import CommandCompleter
        from edopro_hd_downloader.commands.setup import setup_commands

        setup_commands()
        completer = CommandCompleter()

        def suggestions(value):
            return {item.text for item in completer.get_completions(Document(value), CompleteEvent())}

        self.assertIn("alt", suggestions("al"))
        self.assertTrue({"altart", "altarts"}.isdisjoint(suggestions("al")))
        self.assertEqual(suggestions("help pre"), {"prerelease"})
        self.assertEqual(suggestions("help; silent altarts --yu"), {"--yugipedia"})
        self.assertEqual(suggestions("errata 96782896 --yu"), {"--yugipedia"})
        self.assertEqual(suggestions("yugipedia "), {"enable", "disable", "toggle", "status"})
        self.assertEqual(suggestions(r"Example\; alt"), set())
        self.assertEqual(suggestions("artsources add C:"), set())

    def test_targeted_help_does_not_run_the_command(self):
        events, output = self.run_cli("help all", "manual allcards", "help unknown")
        self.assertEqual(events, [])
        self.assertIn("local prerelease artwork", output)
        self.assertIn("allfields", output)
        self.assertIn("Unknown command unknown", output)

    def test_card_links_resolve_known_ids_and_accept_unknown_ids(self):
        module = "edopro_hd_downloader.commands.cmd_card_links"
        with (
            patch(f"{module}.api_identity", side_effect=lambda db, code: ("Example & Card", 100) if code == 101 else None),
            patch(f"{module}.local_card_name", return_value="name unavailable"),
        ):
            events, output = self.run_cli("ygoprodeck 101 202", "yugipedia 101 202", "yugipedia")
        self.assertEqual(events, [])
        self.assertIn("Example & Card (ID 101) - https://ygoprodeck.com/card/?search=100", output)
        self.assertIn("202 - https://ygoprodeck.com/card/?search=202", output)
        self.assertIn("Example & Card (ID 101) - https://yugipedia.com/wiki/Special:Search?search=Example+%26+Card", output)
        self.assertIn("202 - https://yugipedia.com/wiki/Special:Search?search=202", output)
        self.assertIn("Use yugipedia <card name or ID>", output)

    def test_card_links_open_named_searches_in_the_browser(self):
        module = "edopro_hd_downloader.commands.cmd_card_links"
        with patch(f"{module}.webbrowser.open") as browser:
            events, output = self.run_cli('ygoprodeck Pina Planet', 'yugipedia "Pi\u00f1a Planet"')
        self.assertEqual(events, [])
        urls = [
            "https://ygoprodeck.com/card-database/?name=Pina+Planet",
            "https://yugipedia.com/wiki/Special:Search?search=Pi%C3%B1a+Planet",
        ]
        self.assertEqual([call.args[0] for call in browser.call_args_list], urls)
        for url in urls:
            self.assertIn(url, output)

    def test_help_aliases_print_the_same_manual(self):
        _, help_output = self.run_cli("help")
        self.assertNotRegex(help_output, r"(?m)^(?:altart|altarts|man|manual) ")
        manual = [line for line in help_output.splitlines() if " elapsed time: " not in line]
        for alias in ("man", "manual"):
            _, alias_output = self.run_cli(alias)
            self.assertEqual([line for line in alias_output.splitlines() if " elapsed time: " not in line], manual)
        for command in ("bye", "silent", "clear", "purgeheavy [--preview]", "errata [--preview] [--yugipedia] [ID ...]", "allbase", "allnoprerelease", "prerelease", "sync", "alt", "art use", "cleanexif", "checkupdate"):
            self.assertIn(command, help_output)
