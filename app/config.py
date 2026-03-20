from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATABASE_PATH = Path(os.environ.get("EDUCODE_DATABASE_PATH", str(BASE_DIR / "educode.db")))

SESSION_COOKIE_NAME = "educode_session"
SESSION_MAX_AGE_SECONDS = 60 * 60 * 24 * 7
SESSION_SECRET = os.environ.get(
    "EDUCODE_SESSION_SECRET",
    "educode-mvp-change-this-secret-before-production",
)
SESSION_COOKIE_SECURE = os.environ.get("EDUCODE_SESSION_COOKIE_SECURE", "false").lower() == "true"

MAX_USERNAME_LENGTH = 32
MIN_PASSWORD_LENGTH = 6
MAX_TITLE_LENGTH = 120
MAX_DESCRIPTION_LENGTH = 5000
MAX_CODE_LENGTH = 10000
MAX_REVIEW_COMMENT_LENGTH = 3000
MIN_REVIEW_SCORE = 1
MAX_REVIEW_SCORE = 5
