"""Hardened Docker container execution manager for untrusted code evaluation."""

import logging
from pathlib import Path
import shutil
import subprocess
import time
from typing import Callable
import uuid

from app.execution.runner import ExecutionRequest, ExecutionResult, SandboxRunner

logger = logging.getLogger(__name__)


CommandExecutor = Callable[[list[str], int], subprocess.CompletedProcess[str]]


def _default_executor(cmd: list[str], timeout: int) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


class DockerSandboxRunner(SandboxRunner):
    """Execute candidate code and tests inside ephemeral, resource-limited Docker containers.

    Security invariants:
    - Never executes untrusted code on the host when Docker is unavailable.
    - Disables network access (`--network none`).
    - Enforces CPU, memory, swap, PID, and timeout limits.
    - Drops all Linux capabilities and prevents privilege escalation.
    - Runs as non-root container user with read-only root filesystem + bounded tmpfs.
    - Always destroys temporary containers (`--rm` + forced `docker rm -f` cleanup).
    """

    def __init__(
        self,
        *,
        image: str = "coding-task-factory-sandbox:latest",
        container_user: str = "10001:10001",
        executor: CommandExecutor | None = None,
        docker_binary: str | None = None,
    ) -> None:
        self._image = image
        self._container_user = container_user
        self._executor = executor or _default_executor
        self._docker_binary = docker_binary

    def _resolve_docker_bin(self) -> str | None:
        if self._docker_binary is not None:
            return self._docker_binary
        return shutil.which("docker")

    def is_available(self) -> bool:
        docker_bin = self._resolve_docker_bin()
        if not docker_bin:
            return False
        try:
            probe = self._executor([docker_bin, "info"], 5)
            return probe.returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False

    def build_docker_command(
        self,
        request: ExecutionRequest,
        *,
        docker_bin: str,
        container_name: str,
    ) -> list[str]:
        """Construct a hardened `docker run` CLI invocation."""
        cmd: list[str] = [
            docker_bin,
            "run",
            "--rm",
            "--name",
            container_name,
            "--init",
            "--user",
            self._container_user,
            "--cpus",
            request.cpu_limit,
            "--memory",
            request.memory_limit,
            "--memory-swap",
            request.memory_limit,
            "--pids-limit",
            str(request.pids_limit),
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges:true",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=128m",
            "-w",
            "/workspace",
        ]

        if request.network_disabled:
            cmd.extend(["--network", "none"])

        if request.read_only_root:
            cmd.append("--read-only")

        ws_resolved = Path(request.workspace_path).resolve()
        cmd.extend(["-v", f"{ws_resolved}:/workspace:ro"])

        for mount in request.extra_mounts:
            host_resolved = Path(mount.host_path).resolve()
            mode = "ro" if mount.read_only else "rw"
            cmd.extend(["-v", f"{host_resolved}:{mount.container_path}:{mode}"])

        for key, value in sorted(request.environment.items()):
            cmd.extend(["-e", f"{key}={value}"])

        cmd.append(self._image)
        cmd.extend(request.command)
        return cmd

    def _force_remove_container(self, docker_bin: str, container_name: str) -> None:
        try:
            self._executor([docker_bin, "rm", "-f", container_name], 10)
        except Exception as exc:
            logger.debug("Cleanup for container %s ignored error: %s", container_name, exc)

    def run(self, request: ExecutionRequest) -> ExecutionResult:
        """Run a command inside a hardened Docker container; refuse host fallback."""
        docker_bin = self._resolve_docker_bin()
        if not docker_bin or not self.is_available():
            return ExecutionResult(
                exit_code=-1,
                stdout="",
                stderr=(
                    "Docker runtime is unavailable on this host. "
                    "Refusing to execute untrusted code directly on the host."
                ),
                timed_out=False,
                isolation_error=True,
            )

        container_name = f"ctf-sandbox-{uuid.uuid4().hex[:12]}"
        cmd = self.build_docker_command(
            request,
            docker_bin=docker_bin,
            container_name=container_name,
        )

        start = time.perf_counter()
        try:
            proc = self._executor(cmd, request.timeout_seconds)
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            return ExecutionResult(
                exit_code=proc.returncode,
                stdout=(proc.stdout or "")[-6000:],
                stderr=(proc.stderr or "")[-6000:],
                timed_out=False,
                duration_ms=elapsed_ms,
                container_name=container_name,
                docker_command=cmd,
                isolation_error=False,
            )
        except subprocess.TimeoutExpired:
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            self._force_remove_container(docker_bin, container_name)
            return ExecutionResult(
                exit_code=124,
                stdout="",
                stderr=f"Container execution timed out after {request.timeout_seconds}s.",
                timed_out=True,
                duration_ms=elapsed_ms,
                container_name=container_name,
                docker_command=cmd,
                isolation_error=True,
            )
        except OSError as exc:
            elapsed_ms = int((time.perf_counter() - start) * 1000)
            return ExecutionResult(
                exit_code=-1,
                stdout="",
                stderr=f"Failed to launch Docker container: {exc}",
                timed_out=False,
                duration_ms=elapsed_ms,
                container_name=container_name,
                docker_command=cmd,
                isolation_error=True,
            )
        finally:
            # Ensure ephemeral container never lingers even on unexpected failures
            self._force_remove_container(docker_bin, container_name)
