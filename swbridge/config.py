from dataclasses import dataclass
import os
from pathlib import Path
from typing import Literal

class BridgeError(RuntimeError):
    """An operation could not be completed."""

@dataclass(frozen=True)
class Settings:
    workspace: Path
    backend: Literal["solidworks", "mock"] = "solidworks"
    allow_write: bool = False
    part_template: Path | None = None
    comsol_exe: Path | None = None
    cad_engine: Literal["csharp", "python"] = "csharp"
    csharp_transport: Literal["stdio", "pythonnet"] = "stdio"
    csharp_worker: Path | None = None
    worker_timeout_sec: int = 180
    assembly_template: Path | None = None
    ffmpeg_exe: Path | None = None

    @classmethod
    def from_env(cls):
        backend = os.getenv("SWBRIDGE_BACKEND", "solidworks")
        if backend not in ("solidworks", "mock"):
            raise BridgeError("SWBRIDGE_BACKEND must be solidworks or mock")
        mode = os.getenv("SWBRIDGE_ALLOW_WRITE", "0")
        if mode not in ("0", "1"):
            raise BridgeError("SWBRIDGE_ALLOW_WRITE must be 0 or 1")
        def optional_path(key):
            value = os.getenv(key)
            return Path(value).expanduser().resolve() if value else None
        engine=os.getenv("SWBRIDGE_CAD_ENGINE","csharp")
        transport=os.getenv("SWBRIDGE_CSHARP_TRANSPORT","stdio")
        if engine not in ("csharp","python") or transport not in ("stdio","pythonnet"):
            raise BridgeError("Invalid CAD engine or C# transport")
        try:
            timeout=int(os.getenv("SWBRIDGE_WORKER_TIMEOUT_SEC","180"))
        except ValueError as e:
            raise BridgeError("Invalid worker timeout") from e
        if not 1<=timeout<=86400:
            raise BridgeError("Worker timeout must be 1..86400 seconds")
        return cls(Path(os.getenv("SWBRIDGE_WORKSPACE", "work")).expanduser().resolve(),
                   backend, mode == "1", optional_path("SWBRIDGE_PART_TEMPLATE"),
                   optional_path("SWBRIDGE_COMSOL_EXE"), engine, transport, optional_path("SWBRIDGE_CSHARP_WORKER"), timeout, optional_path("SWBRIDGE_ASSEMBLY_TEMPLATE"), optional_path("SWBRIDGE_FFMPEG_EXE"))

    def require_write(self):
        if not self.allow_write:
            raise BridgeError("Read-only mode. Enable SWBRIDGE_ALLOW_WRITE=1 only for approved copies.")

    def path(self, name: str | Path, *, suffixes: tuple[str,...] = (),
             exists: bool = False, new: bool = False) -> Path:
        root = self.workspace.resolve()
        raw = Path(name)
        # Reject alternate data streams, UNC paths outside the workspace, and traversal.
        if any(":" in part for part in raw.parts if part != raw.anchor):
            raise BridgeError("Invalid path component")
        candidate = (root / raw).resolve()
        if candidate == root or not candidate.is_relative_to(root):
            raise BridgeError("Path must be inside the configured workspace")
        if suffixes and candidate.suffix.lower() not in suffixes:
            raise BridgeError(f"Allowed extensions: {suffixes}")
        if exists and not candidate.is_file():
            raise BridgeError(f"Input file not found: {candidate.name}")
        if new and candidate.exists():
            raise BridgeError(f"Refusing to overwrite: {candidate.name}")
        return candidate
