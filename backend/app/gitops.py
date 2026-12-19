"""Local Git and test-command tooling.

The demo uses real Git repositories and real bare remotes under the local data
directory.  No command in this module talks to a company Git server.
"""
from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import config
from .models import Project


class GitError(RuntimeError):
    pass


@dataclass
class TestResult:
    project_name: str
    command: str
    status: str
    exit_code: int | None
    duration_ms: int
    stdout: str
    stderr: str

    def public(self) -> dict:
        return {
            "project_name": self.project_name,
            "command": self.command,
            "status": self.status,
            "exit_code": self.exit_code,
            "duration_ms": self.duration_ms,
            "stdout": self.stdout[-6000:],
            "stderr": self.stderr[-6000:],
        }


@dataclass
class BranchResult:
    branch: str
    base_branch: str
    base_commit: str
    created: bool
    changed_files: list[dict] = field(default_factory=list)


def _git_env() -> dict[str, str]:
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def run_git(repo: Path, *args: str, check: bool = True, timeout: float = 120.0) -> subprocess.CompletedProcess:
    cmd = ["git", *args]
    try:
        completed = subprocess.run(
            cmd,
            cwd=str(repo),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=_git_env(),
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise GitError(f"Git command timed out: {' '.join(cmd)}") from exc
    except OSError as exc:
        raise GitError(f"Could not run Git: {exc}") from exc
    if check and completed.returncode != 0:
        raise GitError(
            f"Git command failed ({completed.returncode}): {' '.join(cmd)}\n"
            f"{completed.stderr.strip() or completed.stdout.strip()}"
        )
    return completed


def git_stdout(repo: Path, *args: str, timeout: float = 120.0) -> str:
    completed = run_git(repo, *args, timeout=timeout)
    return completed.stdout.strip()


def init_repo_with_remote(
    source_dir: Path, repo_dir: Path, remote_dir: Path, default_branch: str = "main"
) -> None:
    """Copy a sample project into the demo workspace and initialize Git."""
    if not repo_dir.exists():
        shutil.copytree(source_dir, repo_dir)
    if not (repo_dir / ".git").exists():
        run_git(repo_dir, "init", "-b", default_branch, check=False)
        # Older Git versions may not support -b; fall back to checkout -b.
        if not (repo_dir / ".git").exists():
            run_git(repo_dir, "init")
            run_git(repo_dir, "checkout", "-b", default_branch)
        run_git(repo_dir, "config", "user.name", "DevBrain Demo")
        run_git(repo_dir, "config", "user.email", "demo@devbrain.local")
        run_git(repo_dir, "add", "-A")
        run_git(repo_dir, "commit", "-m", "chore: initial sample project")
    if not remote_dir.exists():
        remote_dir.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["git", "init", "--bare", str(remote_dir)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=_git_env(),
            check=False,
        )
    remotes = run_git(repo_dir, "remote", check=False).stdout
    if "origin" not in remotes.split():
        run_git(repo_dir, "remote", "add", "origin", str(remote_dir))
    else:
        run_git(repo_dir, "remote", "set-url", "origin", str(remote_dir))
    # Make sure the sample project is on its default branch and pushed.
    run_git(repo_dir, "checkout", default_branch, check=False)
    run_git(repo_dir, "push", "-u", "origin", default_branch, check=False)


def feature_number(feature_code: str, fallback_id: int | None = None) -> str:
    digits = re.sub(r"\D", "", feature_code or "")
    if digits:
        return digits
    return str(fallback_id or 0)


def branch_name_for(project_name: str, feature_code: str, fallback_id: int | None = None) -> str:
    return f"{project_name}_feature{feature_number(feature_code, fallback_id)}"


def status_porcelain(repo: Path) -> str:
    return run_git(repo, "status", "--porcelain").stdout.strip()


def ensure_clean(repo: Path) -> None:
    dirty = status_porcelain(repo)
    if dirty:
        raise GitError(
            "Working tree is not clean; commit, stash or reset changes before continuing:\n" + dirty
        )


def branch_exists(repo: Path, branch: str) -> bool:
    completed = run_git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}", check=False)
    return completed.returncode == 0


def checkout_branch(repo: Path, branch: str, base_branch: str) -> tuple[bool, str]:
    """Check out (or create from base_branch) a feature branch. Returns (created, base_commit)."""
    ensure_clean(repo)
    if branch_exists(repo, branch):
        run_git(repo, "checkout", branch)
        base_commit = git_stdout(repo, "merge-base", base_branch, branch)
        return False, base_commit
    # Ensure the base branch is available locally.
    base_exists = run_git(
        repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{base_branch}", check=False
    ).returncode == 0
    if not base_exists:
        raise GitError(f"Base branch {base_branch!r} does not exist in {repo}")
    base_commit = git_stdout(repo, "rev-parse", base_branch)
    run_git(repo, "checkout", "-b", branch, base_branch)
    return True, base_commit


def validate_edit_path(path: str) -> str:
    normalized = path.replace("\\", "/").strip()
    if not normalized:
        raise GitError("Edit path is empty")
    if normalized.startswith("/") or re.match(r"^[A-Za-z]:", normalized):
        raise GitError(f"Edit path must be relative to the project: {path}")
    parts = [part for part in normalized.split("/") if part not in ("", ".")]
    if any(part == ".." for part in parts):
        raise GitError(f"Edit path may not escape the project: {path}")
    if parts and parts[0] == ".git":
        raise GitError(f"Edit path may not touch .git: {path}")
    return "/".join(parts)


def apply_edits(repo: Path, edits: list[tuple[str, str]]) -> list[str]:
    """Atomically write full-file edits into a clean working tree."""
    ensure_clean(repo)
    normalized: list[tuple[str, str]] = []
    seen: set[str] = set()
    for raw_path, content in edits:
        rel = validate_edit_path(raw_path)
        if rel in seen:
            raise GitError(f"Duplicate edit path: {rel}")
        seen.add(rel)
        normalized.append((rel, content))
    written: list[str] = []
    try:
        for rel, content in normalized:
            target = (repo / rel).resolve()
            if not str(target).startswith(str(repo.resolve()) + os.sep):
                raise GitError(f"Resolved path escaped project: {rel}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            written.append(rel)
    except Exception:
        # Restore the clean baseline; edits are applied atomically.
        run_git(repo, "reset", "--hard", "HEAD", check=False)
        run_git(repo, "clean", "-fd", check=False)
        raise
    return written


def apply_edits_overlay(repo: Path, edits: list[tuple[str, str]]) -> list[str]:
    """Apply full-file edits on top of an already-dirty working tree.

    Initial model edits are intentionally uncommitted while tests run, so the
    auto-fix loop cannot use the clean-tree apply helper. This variant snapshots
    every target first and rolls back if any write fails.
    """
    normalized: list[tuple[str, str]] = []
    seen: set[str] = set()
    for raw_path, content in edits:
        rel = validate_edit_path(raw_path)
        if rel in seen:
            raise GitError(f"Duplicate edit path: {rel}")
        seen.add(rel)
        normalized.append((rel, content))
    backups: dict[Path, str | None] = {}
    written: list[str] = []
    try:
        for rel, content in normalized:
            target = (repo / rel).resolve()
            if not str(target).startswith(str(repo.resolve()) + os.sep):
                raise GitError(f"Resolved path escaped project: {rel}")
            backups[target] = target.read_text(encoding="utf-8") if target.exists() else None
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            written.append(rel)
    except Exception:
        for target, previous in backups.items():
            if previous is None:
                if target.exists():
                    target.unlink()
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(previous, encoding="utf-8")
        raise
    return written


def diff_name_status(repo: Path, base: str, head: str) -> list[dict]:
    completed = run_git(repo, "diff", "--name-status", f"{base}..{head}")
    files: list[dict] = []
    for line in completed.stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        status = parts[0]
        if status.startswith("R") and len(parts) >= 3:
            files.append({"status": "R", "path": parts[2], "from": parts[1]})
        elif len(parts) >= 2:
            files.append({"status": status[:1], "path": parts[1]})
    return files


def diff_text(repo: Path, base: str, head: str, max_chars: int = 120_000) -> str:
    text = run_git(repo, "diff", "--unified=3", f"{base}..{head}").stdout
    if len(text) > max_chars:
        return text[:max_chars] + "\n... [diff truncated]"
    return text


def commit_all_and_push(repo: Path, branch: str, message: str) -> tuple[str, bool, str]:
    """Commit all changes (if any) and push the branch.

    Returns ``(head, pushed, error)``.  A push failure is reported to the
    caller instead of being swallowed.
    """
    run_git(repo, "add", "-A")
    cached = run_git(repo, "diff", "--cached", "--quiet", check=False)
    has_changes = cached.returncode != 0
    if has_changes:
        run_git(repo, "commit", "-m", message or "chore: apply agent changes")
    head = git_stdout(repo, "rev-parse", "HEAD")
    pushed = True
    error = ""
    push = run_git(repo, "push", "-u", "origin", branch, check=False, timeout=300.0)
    if push.returncode != 0:
        pushed = False
        error = (push.stderr or push.stdout).strip() or f"git push failed ({push.returncode})"
    return head, pushed, error


def test_argv(project: Project) -> tuple[list[str], str]:
    command = (project.test_command or "").strip()
    parts = shlex.split(command)
    if not parts:
        parts = ["pytest", "-q"]
    if parts[0] == "pytest":
        argv = [sys.executable, "-m", "pytest", *parts[1:]]
    elif parts[0] in {"python", "python3"} and "-m" in parts[1:]:
        argv = [sys.executable, *parts[1:]]
    elif parts[0] == "node":
        node = config.NODE_EXECUTABLE or shutil.which("node")
        if not node:
            raise GitError(
                "Node.js executable not found. Install Node or set NODE_EXECUTABLE."
            )
        argv = [node, *parts[1:]]
    else:
        argv = parts
    return argv, command


def run_project_tests(project: Project, timeout: float = 180.0) -> TestResult:
    started = time.perf_counter()
    try:
        argv, command = test_argv(project)
    except GitError as exc:
        return TestResult(
            project_name=project.name,
            command=project.test_command or "",
            status="FAILED",
            exit_code=None,
            duration_ms=int((time.perf_counter() - started) * 1000),
            stdout="",
            stderr=str(exc),
        )
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        completed = subprocess.run(
            argv,
            cwd=str(project.repo_path),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env=env,
        )
        status = "PASSED" if completed.returncode == 0 else "FAILED"
        stdout, stderr = completed.stdout, completed.stderr
        code = completed.returncode
    except subprocess.TimeoutExpired:
        status, stdout, stderr, code = "FAILED", "", f"Test command timed out after {timeout}s", None
    except OSError as exc:
        status, stdout, stderr, code = "FAILED", "", f"Could not run test command: {exc}", None
    return TestResult(
        project_name=project.name,
        command=command,
        status=status,
        exit_code=code,
        duration_ms=int((time.perf_counter() - started) * 1000),
        stdout=stdout,
        stderr=stderr,
    )


def head_of(repo: Path, ref: str = "HEAD") -> str:
    return git_stdout(repo, "rev-parse", ref)


def repo_dirty_ignored_ok(repo: Path) -> bool:
    return status_porcelain(repo) == ""
