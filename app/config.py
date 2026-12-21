"""Runtime settings, all overridable with environment variables."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

DB_PATH = Path(os.getenv("DB_PATH", BASE_DIR / "data" / "talentlens.db"))
STATIC_DIR = BASE_DIR / "static"
SAMPLES_DIR = Path(__file__).resolve().parent / "samples"

MAX_FILE_MB = float(os.getenv("MAX_FILE_MB", "5"))
MAX_FILE_BYTES = int(MAX_FILE_MB * 1024 * 1024)
MAX_FILES = int(os.getenv("MAX_FILES", "30"))
MIN_JD_CHARS = 80
MAX_JD_CHARS = 20_000
MIN_RESUME_CHARS = 120          # below this we assume a scanned / image-only file
RATE_LIMIT_PER_MIN = int(os.getenv("RATE_LIMIT_PER_MIN", "20"))

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}

# Default score weights (must sum to 1.0). The UI can re-weight live.
DEFAULT_WEIGHTS = {
    "required": 0.35,     # must-have skills, weighted by evidence of use
    "relevance": 0.20,    # best roles/projects vs the job
    "semantic": 0.15,     # whole-resume text similarity
    "experience": 0.10,
    "ats": 0.10,          # ATS resume score
    "nice": 0.10,
}
