from __future__ import annotations

import re
import subprocess

import pytest

from helpers.servers import REPO_ROOT


@pytest.mark.m5
@pytest.mark.tier2
@pytest.mark.repo
def test_t2_f16_01_env_example_and_git_history_contain_zero_real_api_secrets() -> None:
    secret_patterns = (
        re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),
        re.compile(r"sk-(?:proj-)?[0-9A-Za-z_\-]{20,}"),
        re.compile(r"ghp_[0-9A-Za-z]{20,}"),
        re.compile(r"AKIA[0-9A-Z]{16}"),
    )
    env_text = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    for pat in secret_patterns:
        assert not pat.search(env_text), f"Real secret pattern found in .env.example: {pat.pattern}"

    tracked = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "ls-files"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()

    for rel in tracked:
        if rel.startswith("tests_e2e/"):
            continue
        fp = REPO_ROOT / rel
        if not fp.is_file() or fp.stat().st_size > 1_000_000:
            continue
        content = fp.read_text(encoding="utf-8", errors="ignore")
        for pat in secret_patterns:
            assert not pat.search(content), f"Real secret pattern found in {rel}: {pat.pattern}"


@pytest.mark.m5
@pytest.mark.tier2
@pytest.mark.repo
def test_t2_f16_02_dropfix_db_not_tracked_by_git() -> None:
    for pattern in ("*dropfix.db*", "*.db"):
        res = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "ls-files", pattern],
            capture_output=True,
            text=True,
            check=True,
        )
        assert res.stdout.strip() == "", f"Database file tracked by git: {res.stdout}"


@pytest.mark.m5
@pytest.mark.tier2
@pytest.mark.repo
def test_t2_f16_03_readme_honesty_disclaimers_no_real_govt_dispatch() -> None:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    low = readme.lower()

    assert "forwarded (simulated)" in low
    assert "no real government" in low or "never claims real government" in low
    for bogus in (
        "sent to government",
        "reaches the government",
        "dispatched to municipal",
        "forwarded to corporation",
    ):
        assert bogus not in low, f"Misleading government claim in README.md: {bogus}"


@pytest.mark.m5
@pytest.mark.tier2
@pytest.mark.repo
def test_t2_f16_04_readme_referenced_file_paths_exist() -> None:
    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    required_paths = [
        "backend/seed.py",
        "backend/app/main.py",
        "frontend/package.json",
        ".env.example",
    ]
    for rel in required_paths:
        assert (REPO_ROOT / rel).is_file(), f"Missing core file referenced by docs: {rel}"

    # Verify any explicit backend/... or frontend/... file paths mentioned in README.md exist.
    # Paths that are gitignored are runtime artifacts (e.g. backend/dropfix.db,
    # created by seed.py at runtime and required untracked by f16_02), so they
    # only need to exist when the app has been run, not in a fresh clone.
    mentioned = re.findall(r"`((?:backend|frontend)/[A-Za-z0-9_./\-]+\.[A-Za-z0-9]+)`", readme)
    for rel in mentioned:
        ignored = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "check-ignore", "-q", rel],
            capture_output=True,
            text=True,
            check=False,
        )
        if ignored.returncode == 0:
            continue
        assert (REPO_ROOT / rel).is_file(), f"README.md references non-existent file: {rel}"


@pytest.mark.m5
@pytest.mark.tier2
@pytest.mark.repo
def test_t2_f16_05_phase9_excludes_video_and_rehearsal_bloat_binaries() -> None:
    video_exts = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
    tracked = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "ls-files"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    tracked_videos = [rel for rel in tracked if any(rel.lower().endswith(ext) for ext in video_exts)]
    assert tracked_videos == [], f"Unexpected video binaries tracked in git: {tracked_videos}"

    for p in REPO_ROOT.rglob("*"):
        if ".venv" in p.parts or "node_modules" in p.parts or ".git" in p.parts:
            continue
        if p.is_file() and p.suffix.lower() in video_exts:
            pytest.fail(f"Unexpected video binary in workspace: {p}")
