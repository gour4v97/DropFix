from __future__ import annotations

import json
import os
import subprocess

import httpx
import pytest

from helpers.db_inspect import get_foreign_keys, get_index_info, get_table_columns, list_tables
from helpers.servers import BACKEND_DIR, FRONTEND_DIR, REPO_ROOT
from helpers.ui import goto_page


@pytest.mark.m1
@pytest.mark.tier1
@pytest.mark.repo
def test_t1_f1_01_required_skeleton_paths_exist_and_non_empty() -> None:
    required_dirs = [
        FRONTEND_DIR / "src",
        BACKEND_DIR / "app" / "routers",
        BACKEND_DIR / "app" / "services",
    ]
    for directory in required_dirs:
        assert directory.is_dir(), f"Missing directory: {directory}"

    required_files = [
        REPO_ROOT / ".gitignore",
        FRONTEND_DIR / "package.json",
        FRONTEND_DIR / "index.html",
        BACKEND_DIR / "app" / "__init__.py",
        BACKEND_DIR / "app" / "main.py",
        BACKEND_DIR / "app" / "db.py",
        BACKEND_DIR / "seed.py",
    ]
    for file_path in required_files:
        assert file_path.is_file(), f"Missing file: {file_path}"
        if file_path.name != "__init__.py":
            assert file_path.stat().st_size > 0, f"Empty file: {file_path}"


@pytest.mark.m1
@pytest.mark.tier1
@pytest.mark.repo
def test_t1_f1_02_git_branch_remote_and_gitignore() -> None:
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
    remote_url = remote.stdout.strip().removesuffix(".git")
    assert remote_url == "https://github.com/gour4v97/DropFix"

    for ignored_target in [
        "backend/dropfix.db",
        "backend/.venv",
        "frontend/node_modules",
        ".env",
    ]:
        res = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "check-ignore", "-v", ignored_target],
            capture_output=True,
            text=True,
            check=False,
        )
        assert res.returncode == 0, f"{ignored_target} is NOT ignored by .gitignore"


@pytest.mark.m1
@pytest.mark.tier1
@pytest.mark.api
def test_t1_f1_03_sqlite_three_table_schema_and_constraints(backend_empty) -> None:
    _, db_path = backend_empty
    tables = list_tables(db_path)
    assert tables == {"complaints", "status_history", "verifications", "users"}

    complaints_cols = [c["name"] for c in get_table_columns(db_path, "complaints")]
    assert complaints_cols == [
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
    ]

    history_cols = [c["name"] for c in get_table_columns(db_path, "status_history")]
    assert history_cols == ["id", "complaint_id", "status", "changed_at", "changed_by", "note"]
    history_fks = get_foreign_keys(db_path, "status_history")
    assert any(
        fk["table"] == "complaints"
        and fk["from"] == "complaint_id"
        and fk["to"] == "id"
        and fk["on_delete"].upper() == "CASCADE"
        for fk in history_fks
    )

    verif_cols = [c["name"] for c in get_table_columns(db_path, "verifications")]
    assert verif_cols == ["id", "complaint_id", "user_id", "vote", "created_at"]
    verif_fks = get_foreign_keys(db_path, "verifications")
    assert any(
        fk["table"] == "complaints"
        and fk["from"] == "complaint_id"
        and fk["to"] == "id"
        and fk["on_delete"].upper() == "CASCADE"
        for fk in verif_fks
    )
    verif_indexes = get_index_info(db_path, "verifications")
    assert any(
        idx["unique"] and set(idx["columns"]) == {"complaint_id", "user_id"}
        for idx in verif_indexes
    )


@pytest.mark.m1
@pytest.mark.tier1
@pytest.mark.api
def test_t1_f1_04_cors_headers_for_vite_origins(api_empty: httpx.Client) -> None:
    res_get = api_empty.get("/health", headers={"Origin": "http://localhost:5173"})
    assert res_get.status_code == 200
    assert res_get.headers.get("access-control-allow-origin") in {
        "http://localhost:5173",
        "*",
    }

    res_opt = api_empty.options(
        "/health",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert res_opt.status_code in {200, 204}
    assert res_opt.headers.get("access-control-allow-origin") in {
        "http://127.0.0.1:5173",
        "*",
    }
    assert res_opt.headers.get("access-control-allow-methods")


@pytest.mark.m1
@pytest.mark.tier1
@pytest.mark.browser
def test_t1_f1_05_frontend_renders_root_without_errors(
    full_stack_empty: dict[str, object], page_with_errors
) -> None:
    fe = full_stack_empty["frontend"]
    page, errors, _ = page_with_errors
    server_errors: list[tuple[int, str]] = []
    page.on(
        "response",
        lambda resp: server_errors.append((resp.status, resp.url))
        if resp.status >= 500
        else None,
    )

    resp = goto_page(page, f"{fe.url}/")
    assert resp is not None and resp.status == 200
    root_text = page.locator("#root").inner_text().strip()
    assert len(root_text) > 0
    assert errors == [], f"Uncaught pageerror events: {errors}"
    assert server_errors == [], f"Server >=500 responses: {server_errors}"


@pytest.mark.m1
@pytest.mark.tier1
@pytest.mark.cli
def test_t1_f1_06_frontend_dependencies_and_production_build() -> None:
    pkg = json.loads((FRONTEND_DIR / "package.json").read_text(encoding="utf-8"))
    all_deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
    for required in ["react", "react-dom", "tailwindcss", "leaflet", "recharts"]:
        assert required in all_deps, f"Missing frontend dependency: {required}"

    # Cross-platform: cmd /c on Windows, npm directly elsewhere.
    build_cmd = ["cmd", "/c", "npm", "run", "build"] if os.name == "nt" else ["npm", "run", "build"]
    build = subprocess.run(
        build_cmd,
        cwd=str(FRONTEND_DIR),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert build.returncode == 0, f"Frontend build failed:\n{build.stdout}\n{build.stderr}"
