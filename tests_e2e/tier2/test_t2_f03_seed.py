from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest

from helpers.db_inspect import count_rows, fetch_all, list_tables
from helpers.servers import LIVE_DB_PATH, run_seed, snapshot_file_state


@pytest.mark.m1
@pytest.mark.tier2
@pytest.mark.cli
def test_t2_f3_01_seed_is_idempotent_on_second_run(seeded_db_path: Path) -> None:
    assert count_rows(seeded_db_path, "complaints") == 20
    second_run = run_seed(seeded_db_path)
    assert second_run.returncode == 0, f"Second seed run failed: {second_run.stderr}\n{second_run.stdout}"
    assert count_rows(seeded_db_path, "complaints") == 20


@pytest.mark.m1
@pytest.mark.tier2
@pytest.mark.cli
def test_t2_f3_02_seed_initializes_schema_on_brand_new_db_path(tmp_path: Path) -> None:
    fresh_db = tmp_path / "nested_dir" / "brand_new.db"
    assert not fresh_db.exists()
    res = run_seed(fresh_db)
    assert res.returncode == 0, f"seed.py failed on fresh path: {res.stderr}\n{res.stdout}"
    assert fresh_db.is_file()
    assert list_tables(fresh_db) == {"complaints", "status_history", "verifications", "users"}
    assert count_rows(fresh_db, "complaints") == 20


@pytest.mark.m1
@pytest.mark.tier2
@pytest.mark.cli
def test_t2_f3_03_seed_rows_satisfy_numeric_bounds_timestamps_and_non_nulls(
    seeded_db_path: Path,
) -> None:
    rows = fetch_all(seeded_db_path, "SELECT * FROM complaints")
    assert len(rows) == 20
    required_non_null = (
        "id",
        "category",
        "description",
        "language",
        "lat",
        "lng",
        "landmark",
        "landmark_en",
        "urgency",
        "created_at",
        "confidence",
        "report_count",
        "verification_count",
        "priority_score",
        "status",
    )
    for row in rows:
        for col in required_non_null:
            assert row[col] is not None, f"NULL value in column {col}: {row}"
        conf = float(row["confidence"])
        assert 0.0 <= conf <= 1.0
        assert int(row["report_count"]) >= 1
        assert int(row["verification_count"]) >= 0
        dt = datetime.fromisoformat(str(row["created_at"]).replace("Z", "+00:00"))
        assert dt.tzinfo is not None


@pytest.mark.m1
@pytest.mark.tier2
@pytest.mark.cli
def test_t2_f3_04_seed_utf8_strings_have_no_mojibake_or_replacement_chars(
    seeded_db_path: Path,
) -> None:
    rows = fetch_all(seeded_db_path, "SELECT id, description, landmark, landmark_en FROM complaints")
    assert len(rows) == 20
    for row in rows:
        for field in ("description", "landmark", "landmark_en"):
            val = str(row[field])
            assert "\ufffd" not in val, f"Replacement char U+FFFD in row {row['id']} {field}: {val}"
            assert "???" not in val, f"Mojibake '???' in row {row['id']} {field}: {val}"


@pytest.mark.m1
@pytest.mark.tier2
@pytest.mark.cli
def test_t2_f3_05_seed_respects_database_path_and_leaves_live_db_untouched(
    empty_db_path: Path,
) -> None:
    before = snapshot_file_state(LIVE_DB_PATH)
    res = run_seed(empty_db_path)
    assert res.returncode == 0, res.stderr
    assert count_rows(empty_db_path, "complaints") == 20
    after = snapshot_file_state(LIVE_DB_PATH)
    assert after == before
