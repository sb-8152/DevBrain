"""Isolated build/test sandbox abstraction.

Docker is used when available.  If it is not installed/configured, or when the
stage is running the offline stub, the existing local test runner is used and
the degradation reason is recorded.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from . import config, gitops
from .models import Project

_IGNORE = shutil.ignore_patterns(
    ".git",
    "__pycache__",
    "node_modules",
    ".venv",
    "venv",
    "dist",
    "build",
    ".pytest_cache",
)


class SandboxUnavailable(RuntimeError):
    pass


@dataclass
class SandboxResult:
    project_name: str
    command: str
    status: str
    exit_code: int | None
    duration_ms: int
    stdout: str
    stderr: str
    mode: str
    build_command: str = ""
    test_command: str = ""
    image: str = ""
    degraded: bool = False
    reason: str = ""
    infrastructure_error: bool = False

    def public(self) -> dict:
        return {
            "project_name": self.project_name,
            "command": self.command,
            "status": self.status,
            "exit_code": self.exit_code,
            "duration_ms": self.duration_ms,
            "stdout": self.stdout[-6000:],
            "stderr": self.stderr[-6000:],
            "mode": self.mode,
            "build_command": self.build_command,
            "test_command": self.test_command,
            "image": self.image,
            "degraded": self.degraded,
            "reason": self.reason,
            "infrastructure_error": self.infrastructure_error,
        }


def _docker_executable() -> str:
    return config.SANDBOX_DOCKER_EXECUTABLE or "docker"


def docker_available() -> tuple[bool, str]:
    executable = shutil.which(_docker_executable()) or _docker_executable()
    try:
        completed = subprocess.run(
            [executable, "info", "--format", "{{.ServerVersion}}"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=8,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"Docker unavailable: {exc}"
    if completed.returncode == 0:
        return True, (completed.stdout or "").strip()
    detail = (completed.stderr or completed.stdout or "").strip().splitlines()
    return False, (detail[0] if detail else "Docker daemon is not available")[:300]


def sandbox_status() -> dict:
    available, detail = docker_available()
    return {
        "mode": config.SANDBOX_MODE,
        "docker_executable": _docker_executable(),
        "docker_available": available,
        "docker_detail": detail,
        "images": {
            "python": config.SANDBOX_PYTHON_IMAGE,
            "node": config.SANDBOX_NODE_IMAGE,
        },
        "autofix_enabled": config.AUTOFIX_ENABLED,
        "autofix_max_attempts": config.AUTOFIX_MAX_ATTEMPTS,
    }


def _image_for(language: str) -> str:
    language = (language or "").lower()
    if language in {"python", "py"}:
        return config.SANDBOX_PYTHON_IMAGE
    if language in {"javascript", "js", "typescript", "ts", "node"}:
        return config.SANDBOX_NODE_IMAGE
    raise SandboxUnavailable(f"no sandbox image configured for language: {language or 'unknown'}")


def _build_command(language: str) -> str:
    language = (language or "").lower()
    if language in {"python", "py"}:
        return "python -m compileall -q ."
    if language in {"javascript", "js", "typescript", "ts", "node"}:
        return "npm run build --if-present"
    return ""


def build_docker_command(
    *,
    image: str,
    workspace: Path,
    build_command: str,
    test_command: str,
) -> list[str]:
    shell_command = " && ".join(
        command for command in [build_command.strip(), test_command.strip()] if command
    )
    return [
        _docker_executable(),
        "run",
        "--rm",
        "--network",
        "none",
        "--memory",
        config.SANDBOX_MEMORY,
        "--cpus",
        config.SANDBOX_CPUS,
        "--pids-limit",
        "128",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--tmpfs",
        "/tmp:rw,exec,nosuid,size=128m",
        "-e",
        "HOME=/tmp",
        "-e",
        "PYTHONDONTWRITEBYTECODE=1",
        "-e",
        "CI=1",
        "-v",
        f"{workspace}:/workspace",
        "-w",
        "/workspace",
        image,
        "sh",
        "-lc",
        shell_command,
    ]


class DockerSandboxRunner:
    mode = "docker"

    def available(self) -> tuple[bool, str]:
        return docker_available()

    def run(self, project: Project, *, timeout: float | None = None) -> SandboxResult:
        started = time.perf_counter()
        available, detail = self.available()
        if not available:
            raise SandboxUnavailable(detail)
        language = project.language or ""
        image = _image_for(language)
        build_command = _build_command(language)
        test_command = (project.test_command or "").strip() or (
            "pytest -q" if language.lower() in {"python", "py"} else "node --test"
        )
        executable = _docker_executable()
        inspect = subprocess.run(
            [executable, "image", "inspect", image],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
        if inspect.returncode != 0:
            return SandboxResult(
                project_name=project.name,
                command=f"{build_command} && {test_command}".strip(" &&"),
                status="FAILED",
                exit_code=None,
                duration_ms=int((time.perf_counter() - started) * 1000),
                stdout="",
                stderr=(
                    f"Docker image {image!r} is not available. Build it with the "
                    "bundled Dockerfile or set DEVBRAIN_SANDBOX_*_IMAGE."
                ),
                mode=self.mode,
                build_command=build_command,
                test_command=test_command,
                image=image,
                degraded=True,
                reason="sandbox image is missing",
                infrastructure_error=True,
            )
        with tempfile.TemporaryDirectory(
            prefix="devbrain-sandbox-", dir=str(config.DATA_DIR)
        ) as temp_dir:
            workspace = Path(temp_dir) / "workspace"
            shutil.copytree(
                Path(project.repo_path),
                workspace,
                ignore=_IGNORE,
                dirs_exist_ok=True,
            )
            command = build_docker_command(
                image=image,
                workspace=workspace,
                build_command=build_command,
                test_command=test_command,
            )
            try:
                completed = subprocess.run(
                    command,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout or config.SANDBOX_TIMEOUT,
                )
                exit_code = completed.returncode
                stdout, stderr = completed.stdout, completed.stderr
            except subprocess.TimeoutExpired:
                exit_code = None
                stdout = ""
                stderr = f"Docker sandbox timed out after {timeout or config.SANDBOX_TIMEOUT}s"
            except OSError as exc:
                exit_code = None
                stdout = ""
                stderr = f"Could not run Docker sandbox: {exc}"
        status = "PASSED" if exit_code == 0 else "FAILED"
        return SandboxResult(
            project_name=project.name,
            command=" ".join(command[-1:]) if command else test_command,
            status=status,
            exit_code=exit_code,
            duration_ms=int((time.perf_counter() - started) * 1000),
            stdout=stdout,
            stderr=stderr,
            mode=self.mode,
            build_command=build_command,
            test_command=test_command,
            image=image,
            degraded=False,
            reason="",
            infrastructure_error=exit_code is None and "Could not run Docker" in stderr,
        )


class LocalSandboxRunner:
    mode = "local"

    def run(
        self,
        project: Project,
        *,
        timeout: float | None = None,
        degraded: bool = False,
        reason: str = "",
    ) -> SandboxResult:
        result = gitops.run_project_tests(project, timeout=timeout or config.SANDBOX_TIMEOUT)
        return SandboxResult(
            project_name=result.project_name,
            command=result.command,
            status=result.status,
            exit_code=result.exit_code,
            duration_ms=result.duration_ms,
            stdout=result.stdout,
            stderr=result.stderr,
            mode=self.mode,
            build_command="",
            test_command=project.test_command or "",
            image="",
            degraded=degraded,
            reason=reason,
            infrastructure_error=False,
        )


def run_project_tests(project: Project, runtime_key: str | None) -> SandboxResult:
    """Run tests through Docker when possible, otherwise explicit local fallback."""
    if runtime_key == "stub" or config.FORCE_STUB:
        return LocalSandboxRunner().run(
            project,
            degraded=False,
            reason="offline stub preserves the existing local test runner",
        )
    mode = (config.SANDBOX_MODE or "auto").strip().lower()
    if mode in {"off", "local", "disabled"}:
        return LocalSandboxRunner().run(
            project,
            degraded=mode != "local" and (runtime_key or "") != "stub",
            reason=f"sandbox mode is {mode}; using the existing local test runner",
        )
    available, detail = docker_available()
    if not available or mode not in {"auto", "docker"}:
        return LocalSandboxRunner().run(
            project,
            degraded=True,
            reason=f"Docker unavailable; using local test runner: {detail}",
        )
    try:
        result = DockerSandboxRunner().run(project)
    except SandboxUnavailable as exc:
        return LocalSandboxRunner().run(
            project,
            degraded=True,
            reason=f"Docker sandbox unavailable; using local test runner: {exc}",
        )
    except Exception as exc:
        return LocalSandboxRunner().run(
            project,
            degraded=True,
            reason=f"Docker sandbox failed; using local test runner: {exc}",
        )
    if result.infrastructure_error:
        fallback = LocalSandboxRunner().run(project)
        fallback.degraded = True
        fallback.reason = f"Docker sandbox fell back to local: {result.stderr[:500]}"
        return fallback
    return result
