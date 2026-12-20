from collections import Counter
from time import monotonic

from edopro_hd_downloader.console import activity_label, format_elapsed, is_silent, live_step, spinner, write

from edopro_hd_downloader.run_results import collecting_results, image_result
from edopro_hd_downloader.tracker import image_path, image_record
from edopro_hd_downloader.web_access.downloader import Outcome

STATUS_LABELS = {
    Outcome.SAVED: "new images saved",
    Outcome.REPLACED: "existing images replaced",
    Outcome.CACHED: "cached",
    Outcome.UNCHANGED: "checked and unchanged",
    Outcome.UNAVAILABLE: "unavailable",
    Outcome.RECENTLY_UNAVAILABLE: "skipped (recently unavailable)",
    Outcome.RUSH: "skipped (Rush Duel)",
    Outcome.TOURNAMENT_PLACEHOLDER: "skipped (tournament placeholder)",
    Outcome.TBR: "skipped (TBR)",
    Outcome.ALTERNATE_MODE: "skipped (alternate game mode)",
    Outcome.ANIME_OR_VG: "skipped (anime or video game)",
    Outcome.RETIRED: "skipped (retired prerelease)",
    Outcome.DUPLICATE: "skipped (duplicate path)",
    Outcome.FAILED: "failed",
}
UPDATE_INTERVAL = 15


def report_downloads(results, total, label, *, db=None):
    if not total:
        return
    compact = is_silent()
    if not compact:
        write(f"{label} started with {total:,} image entries.", group="batch start")

    start = last_update = monotonic()
    counts = Counter()
    completed = 0
    action = activity_label("Checking queued images" if label == "Sync image checks" else "Downloading artwork")
    step = live_step("Checking local image cache")
    animation = spinner(lambda: f"{completed:,}/{total:,}  {step()}")
    try:
        with animation:
            for result in results:
                completed += 1
                counts[result.outcome] += 1
                if collecting_results() and result.outcome is not Outcome.DUPLICATE:
                    path = image_path(result.card)
                    record = image_record(db, path) if db is not None and result.outcome in {
                        Outcome.SAVED, Outcome.REPLACED, Outcome.UNCHANGED, Outcome.CACHED,
                    } else None
                    image_result(path, result.outcome.name.lower(), card_id=result.card.card_id,
                                 source=record["url"] if record else None, error=result.error)
                yield result
                now = monotonic()
                if not compact and completed < total and now - last_update >= UPDATE_INTERVAL:
                    saved = counts[Outcome.SAVED] + counts[Outcome.REPLACED]
                    write(
                        f"{label}: {completed:,}/{total:,} handled, {saved:,} saved or replaced, "
                        f"{counts[Outcome.CACHED]:,} cached, {counts[Outcome.UNAVAILABLE]:,} unavailable, "
                        f"{counts[Outcome.FAILED]:,} failed. {format_elapsed(now - start)} elapsed.",
                        group="progress",
                    )
                    last_update = now
    finally:
        completion = "finished" if completed == total else "stopped"
        elapsed = format_elapsed(monotonic() - start)
        if compact:
            write(f"{completed:,}/{total:,}  {action} ({completion}) in {elapsed}.")
        else:
            breakdown = "\n".join(
                f"  {counts[outcome]:,} {status}"
                for outcome, status in STATUS_LABELS.items()
                if counts[outcome] or not status.startswith("skipped")
            )
            write(f"{label} {completion}: {completed:,}/{total:,} handled in {elapsed}.\n{breakdown}",
                  group="batch summary")
