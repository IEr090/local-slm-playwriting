import logging
import os
import platform
import subprocess
from dataclasses import dataclass
from typing import Protocol

import httpx
from ollama import Client

from anton.infrastructure.config import BACKEND_DIR


logger = logging.getLogger(__name__)

UNKNOWN = "unknown"
DEFAULT_OLLAMA_HOST = "http://127.0.0.1:11434"
DEFAULT_KV_CACHE_TYPE = "default"
BYTES_PER_GIGABYTE = 1024 ** 3
REQUEST_TIMEOUT_SECONDS = 10


@dataclass
class MachineInfo:
    """Describe what stays the same during one experiment: the machine, the model server and the code."""

    chip: str
    ram_gb: float | None
    os: str
    ollama_version: str
    kv_cache_type: str
    git_commit: str
    git_dirty: bool | None


@dataclass
class ModelInfo:
    """Describe the model as the model server knows it."""

    parameter_size: str
    quantization_level: str
    digest: str


class EnvironmentSource(Protocol):
    """Define an interface that tells which machine, server, code and model an experiment runs with."""

    def read_machine(self) -> MachineInfo:
        """Return the machine, the model server and the code of the experiment."""
        ...

    def read_model(self, model: str) -> ModelInfo:
        """Return the details of the model."""
        ...


class LocalEnvironment(EnvironmentSource):
    """Read the environment of this Mac, the local Ollama server and the git checkout of the backend.

    Nothing here may stop an experiment: whatever cannot be read is written down as "unknown".
    """

    def __init__(self) -> None:
        """Initialize the reader with the Ollama host the ollama package uses too."""
        self.ollama_host = _ollama_host()

    def read_machine(self) -> MachineInfo:
        """Return the chip, memory and system, the Ollama version and KV cache type, and the git commit."""
        logger.debug("Reading machine info")
        status = _run_command(["git", "status", "--porcelain"])
        git_dirty = None
        if status is not None:
            git_dirty = bool(status)

        return MachineInfo(
            chip=_run_command(["sysctl", "-n", "machdep.cpu.brand_string"]) or UNKNOWN,
            ram_gb=_ram_gb(),
            os=platform.platform(),
            ollama_version=self._ollama_version(),
            kv_cache_type=os.environ.get("OLLAMA_KV_CACHE_TYPE") or DEFAULT_KV_CACHE_TYPE,
            git_commit=_run_command(["git", "rev-parse", "HEAD"]) or UNKNOWN,
            git_dirty=git_dirty,
        )

    def read_model(self, model: str) -> ModelInfo:
        """Return the parameter size and quantization from `ollama show` and the digest from `ollama list`."""
        logger.debug("Reading model info model=%s", model)
        client = Client(host=self.ollama_host)
        try:
            details = client.show(model).details
            listed_models = client.list().models
        except Exception as error:
            # The run itself reports a missing model or server; here it only leaves the details unknown.
            logger.warning("Could not read model info model=%s error=%s", model, error)
            return ModelInfo(parameter_size=UNKNOWN, quantization_level=UNKNOWN, digest=UNKNOWN)

        digest = UNKNOWN
        for listed in listed_models:
            if listed.model == model or listed.model == f"{model}:latest":
                digest = listed.digest or UNKNOWN

        parameter_size = UNKNOWN
        quantization_level = UNKNOWN
        if details is not None:
            parameter_size = details.parameter_size or UNKNOWN
            quantization_level = details.quantization_level or UNKNOWN
        return ModelInfo(parameter_size=parameter_size, quantization_level=quantization_level, digest=digest)

    def _ollama_version(self) -> str:
        """Ask the Ollama server for its version."""
        try:
            response = httpx.get(f"{self.ollama_host}/api/version", timeout=REQUEST_TIMEOUT_SECONDS)
            response.raise_for_status()
        except httpx.HTTPError as error:
            logger.warning("Could not read Ollama version error=%s", error)
            return UNKNOWN
        return response.json().get("version", UNKNOWN)


def _ollama_host() -> str:
    """Return the Ollama address from OLLAMA_HOST, with a scheme, or the default local address."""
    host = os.environ.get("OLLAMA_HOST", "").strip()
    if not host:
        return DEFAULT_OLLAMA_HOST
    if not host.startswith("http://") and not host.startswith("https://"):
        host = f"http://{host}"
    return host.rstrip("/")


def _ram_gb() -> float | None:
    """Return the memory of the machine in gigabytes, None when it cannot be read."""
    memory = _run_command(["sysctl", "-n", "hw.memsize"])
    if memory is None or not memory.isdigit():
        return None
    return round(int(memory) / BYTES_PER_GIGABYTE, 1)


def _run_command(command: list[str]) -> str | None:
    """Run a command in the backend folder and return its stripped output; None when it fails."""
    try:
        completed = subprocess.run(command, cwd=BACKEND_DIR, capture_output=True, text=True, check=False)
    except OSError as error:
        logger.warning("Could not run command command=%s error=%s", command[0], error)
        return None
    if completed.returncode != 0:
        logger.warning("Command failed command=%s returncode=%s", command[0], completed.returncode)
        return None
    return completed.stdout.strip()
