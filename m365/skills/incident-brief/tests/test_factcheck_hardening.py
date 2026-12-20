"""factcheck.py: dates that are not real dates, and hostile runs of text."""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from factcheck import missing  # noqa: E402


def test_impossible_dates_are_not_dropped():
    source = "Seen on 18 December 2026."
    draft = "Seen on 31 February 2026, 30/02/2026, 2026-02-30 and 31 Feb."
    gaps = {written for kind, written in missing(source, draft) if kind == "date"}
    assert gaps == {"31 February 2026", "30/02/2026", "2026-02-30", "31 Feb"}


def test_an_impossible_date_in_the_source_covers_the_same_text():
    assert missing("Logged as 31 February 2026.", "Logged as 31 February 2026.") == []


def test_long_runs_are_checked_whole_and_fast():
    start = time.monotonic()
    gaps = missing("nothing here", "host " + "a." * 200_000)
    assert time.monotonic() - start < 5
    assert gaps and gaps[0][0] == "id"
