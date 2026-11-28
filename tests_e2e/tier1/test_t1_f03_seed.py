from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import re

import pytest

from helpers.db_inspect import (
    CATEGORIES,
    LANGUAGES,
    STATUSES,
    compute_priority_score,
    count_rows,
    fetch_all,
)
from helpers.servers import run_seed


@pytest.mark.m1
@pytest.mark.tier1
@pytest.mark.cli
def test_t1_f3_01_seed_inserts_20_complaints(empty_db_path: Path) -> None:
    res = run_seed(empty_db_path)
    assert res.returncode == 0, f"seed.py failed: {res.stderr}\n{res.stdout}"
    assert count_rows(empty_db_path, "complaints") == 20


@pytest.mark.m1
@pytest.mark.tier1
@pytest.mark.cli
def test_t1_f3_02_seed_covers_all_categories_and_statuses(seeded_db_path: Path) -> None:
    rows = fetch_all(seeded_db_path, "SELECT category, status FROM complaints")
    assert {r["category"] for r in rows} == CATEGORIES
    assert {r["status"] for r in rows} == STATUSES


@pytest.mark.m1
@pytest.mark.tier1
@pytest.mark.cli
def test_t1_f3_03_seed_chennai_coords_landmarks_and_languages(seeded_db_path: Path) -> None:
    rows = fetch_all(
        seeded_db_path, "SELECT lat, lng, landmark, landmark_en, language FROM complaints"
    )
    assert len(rows) == 20
    for row in rows:
        assert 12.85 <= float(row["lat"]) <= 13.25
        assert 80.05 <= float(row["lng"]) <= 80.35
        assert str(row["landmark"]).strip() != ""
        assert str(row["landmark_en"]).strip() != ""
        assert row["language"] in LANGUAGES


@pytest.mark.m1
@pytest.mark.tier1
@pytest.mark.cli
def test_t1_f3_04_seed_status_history_and_priority_scores(seeded_db_path: Path) -> None:
    complaints = fetch_all(
        seeded_db_path,
        "SELECT id, urgency, report_count, created_at, priority_score, status FROM complaints",
    )
    now_utc = datetime.now(timezone.utc)
    for comp in complaints:
        history = fetch_all(
            seeded_db_path,
            "SELECT status, changed_at FROM status_history WHERE complaint_id = ? ORDER BY changed_at ASC, id ASC",
            (comp["id"],),
        )
        assert len(history) >= 1
        assert history[-1]["status"] == comp["status"]
        expected = compute_priority_score(
            comp["urgency"], int(comp["report_count"]), comp["created_at"], now_utc=now_utc
        )
        assert float(comp["priority_score"]) > 0
        assert float(comp["priority_score"]) == pytest.approx(expected, abs=1.0)


@pytest.mark.m1
@pytest.mark.tier1
@pytest.mark.cli
def test_t1_f3_05_seed_includes_english_tamil_and_hindi_scripts(seeded_db_path: Path) -> None:
    rows = fetch_all(seeded_db_path, "SELECT language, description, landmark FROM complaints")
    langs = {r["language"] for r in rows}
    assert langs == {"en", "ta", "hi"}

    tamil_text = " ".join(f"{r['description']} {r['landmark']}" for r in rows if r["language"] == "ta")
    hindi_text = " ".join(f"{r['description']} {r['landmark']}" for r in rows if r["language"] == "hi")
    assert re.search(r"[\u0B80-\u0BFF]", tamil_text), "Expected Tamil script in seeded ta rows"
    assert re.search(r"[\u0900-\u097F]", hindi_text), "Expected Devanagari script in seeded hi rows"
