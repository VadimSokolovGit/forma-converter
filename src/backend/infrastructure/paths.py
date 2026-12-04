"""Пути исходной версии и portable-сборки PyInstaller."""

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping


def user_data_dir(environ: Mapping[str, str] | None = None) -> Path:
    env = os.environ if environ is None else environ
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Forma"
    base = env.get("LOCALAPPDATA")
    return Path(base) / "Forma" if base else Path.home() / "AppData" / "Local" / "Forma"


@dataclass(frozen=True)
class RuntimePaths:
    root: Path
    backend: Path
    frontend: Path
    storage: Path
    jobs: Path


def resolve_paths(
    module_file: Path,
    *,
    frozen: bool | None = None,
    bundle_dir: Path | None = None,
    executable: Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> RuntimePaths:
    env = os.environ if environ is None else environ
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    if frozen:
        root = (executable or Path(sys.executable)).resolve().parent
        backend = bundle_dir or Path(getattr(sys, "_MEIPASS", root))
        frontend = backend / "frontend"
    else:
        root = module_file.resolve().parents[3]
        backend = root / "src" / "backend"
        frontend = root / "src" / "frontend"
    default_storage = user_data_dir(env) if frozen or env.get("FORMA_DESKTOP") == "1" else root / "storage"
    storage = Path(env.get("FORMA_STORAGE_DIR", str(default_storage))).resolve()
    jobs = Path(env.get("FORMA_DATA_DIR", str(storage / "jobs"))).resolve()
    return RuntimePaths(root, backend, frontend, storage, jobs)
