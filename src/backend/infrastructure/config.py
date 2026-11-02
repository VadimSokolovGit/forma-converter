"""Все лимиты и пути проекта находятся здесь."""

from pathlib import Path

from infrastructure.paths import resolve_paths

PATHS = resolve_paths(Path(__file__))
ROOT = PATHS.root
BACKEND_DIR = PATHS.backend
FRONTEND_DIR = PATHS.frontend
STORAGE_DIR = PATHS.storage
DATA_DIR = PATHS.jobs
MAX_FILES = 20
MAX_FILE_BYTES = 100 * 1024 * 1024
MAX_REQUEST_BYTES = 500 * 1024 * 1024
MAX_JOBS = 20
MAX_PAGES = 150
MAX_PIXELS = 40_000_000
RESULT_TTL_SECONDS = 3600
PROCESS_TIMEOUT_SECONDS = 600
MAX_RETRY_BYTES = 1024 * 1024 * 1024
