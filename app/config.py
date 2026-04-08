from __future__ import annotations

import os
from pathlib import Path

from app.env_utils import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROMPTS_DIR = PROJECT_ROOT / "prompts"
DESIGN_KIT_DIR = PROJECT_ROOT / "design_kit"
INPUT_DIR = PROJECT_ROOT / "input"
JOBS_DIR = PROJECT_ROOT / "jobs"
DOTENV_PATH = PROJECT_ROOT / ".env"

load_dotenv(DOTENV_PATH)

DEFAULT_GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-pro")
DEFAULT_GEMINI_TIMINGS_MODEL = os.getenv("GEMINI_TIMINGS_MODEL", DEFAULT_GEMINI_MODEL)
DEFAULT_GEMINI_SCENES_MODEL = os.getenv("GEMINI_SCENES_MODEL", DEFAULT_GEMINI_MODEL)
DEFAULT_GEMINI_API_BASE = os.getenv(
    "GEMINI_API_BASE",
    "https://generativelanguage.googleapis.com/v1beta",
)
DEFAULT_GEMINI_TIMEOUT_SECONDS = int(os.getenv("GEMINI_TIMEOUT_SECONDS", "600"))
DEFAULT_GEMINI_MAX_RETRIES = int(os.getenv("GEMINI_MAX_RETRIES", "3"))
