"""Sandbox execution interface for running untrusted candidate code."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class VolumeMount:
    """Host-to-container bind mount specification."""

    host_path: Path
    container_path: str
    read_only: bool = True


@dataclass(frozen=True)
class ExecutionRequest:
    """Specification for running tests inside an isolated sandbox container."""

    workspace_path: Path
    command: list[str]
    timeout_seconds: int = 60
    environment: dict[str, str] = field(default_factory=dict)
    extra_mounts: list[VolumeMount] = field(default_factory=list)
    cpu_limit: str = "1.0"
    memory_limit: str = "512m"
    pids_limit: int = 128
    network_disabled: bool = True
    read_only_root: bool = True


@dataclass(frozen=True)
class ExecutionResult:
    """Outcome of a sandboxed command execution."""

    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False
    duration_ms: int = 0
    container_name: str = ""
    docker_command: list[str] = field(default_factory=list)
    isolation_error: bool = False


class SandboxRunner(ABC):
    """Abstract execution runner for isolated candidate validation."""

    @abstractmethod
    def is_available(self) -> bool:
        """Return True when the isolated container runtime is available."""

    @abstractmethod
    def run(self, request: ExecutionRequest) -> ExecutionResult:
        """Execute a command in an isolated environment."""
