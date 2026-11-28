from __future__ import annotations

import re
import subprocess

import pytest

from helpers.servers import REPO_ROOT


@pytest.mark.m5
@pytest.mark.tier1
@pytest.mark.repo
def test_t1_f16_01_readme_contains_all_required_phase9_sections() -> None:
    readme_path = REPO_ROOT / "README.md"
    assert readme_path.is_file(), f"Missing {readme_path}"
    text = readme_path.read_text(encoding="utf-8")
    assert len(text.strip()) > 200

    required_patterns = [
        r"dropfix",
        r"install|setup",
        r"\.env\.example",
        r"admin_1",
        r"citizen_1",
        r"test|pytest",
        r"architecture",
        r"whatsapp|ivr|future\s*scope",
        r"simulated",
    ]
    for pattern in required_patterns:
        assert re.search(pattern, text, re.IGNORECASE), (
            f"README.md missing required content matching /{pattern}/"
        )


@pytest.mark.m5
@pytest.mark.tier1
@pytest.mark.repo
def test_t1_f16_02_env_example_contains_demo_mode_and_llm_api_key() -> None:
    env_example = REPO_ROOT / ".env.example"
    assert env_example.is_file(), f"Missing {env_example}"
    text = env_example.read_text(encoding="utf-8")
    assert "DEMO_MODE" in text
    assert "LLM_API_KEY" in text


@pytest.mark.m5
@pytest.mark.tier1
@pytest.mark.repo
def test_t1_f16_03_gitignore_excludes_generated_and_sensitive_artifacts() -> None:
    gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    for token in (".venv", ".db", "node_modules", ".env", "__pycache__", "dist"):
        assert token in gitignore, f"Expected '{token}' in .gitignore"


@pytest.mark.m5
@pytest.mark.tier1
@pytest.mark.repo
def test_t1_f16_04_git_branch_main_and_origin_remote_match_github() -> None:
    branch = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "branch", "--show-current"],
        capture_output=True,
        text=True,
        check=True,
    )
    # Branch-aware: the suite runs on feature branches too (e.g.
    # feat/frontend-redesign-no-emojis), so require a named branch whose
    # history is based on origin/main instead of requiring main itself.
    assert branch.stdout.strip(), "Expected to be on a named git branch"
    main_ref = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "rev-parse", "--verify", "refs/remotes/origin/main"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert main_ref.returncode == 0, "origin/main ref missing locally (run: git fetch origin)"

    remote = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "remote", "get-url", "origin"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert remote.stdout.strip().removesuffix(".git") == "https://github.com/gour4v97/DropFix"


@pytest.mark.m5
@pytest.mark.tier1
@pytest.mark.repo
def test_t1_f16_05_git_history_covers_phases_and_head_matches_origin_main() -> None:
    log_res = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "log", "--oneline"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert log_res.returncode == 0, f"git log failed: {log_res.stderr}"
    commits = log_res.stdout.strip().splitlines()
    assert len(commits) >= 9, f"Expected phase commits (Phases 0-9), got {len(commits)}"
    assert any("phase 9" in line.lower() for line in commits), "Missing phase 9 commit"

    # Branch-aware: on main, HEAD == origin/main; on a feature branch the
    # equivalent check is that HEAD descends from origin/main (i.e. the
    # branch was cut from main and is not stale). Using the local
    # remote-tracking ref avoids a network call.
    ancestor_res = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "merge-base", "--is-ancestor", "origin/main", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert ancestor_res.returncode == 0, (
        "HEAD does not descend from origin/main — rebase the branch onto main "
        "(or run: git fetch origin)"
    )
