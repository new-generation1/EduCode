from __future__ import annotations

import sqlite3

from .config import (
    DATABASE_PATH,
    MAX_CODE_LENGTH,
    MAX_DESCRIPTION_LENGTH,
    MAX_REVIEW_COMMENT_LENGTH,
    MAX_REVIEW_SCORE,
    MAX_TITLE_LENGTH,
    MIN_REVIEW_SCORE,
)


def get_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db() -> None:
    with get_connection() as connection:
        connection.executescript(
            f"""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL CHECK (length(title) <= {MAX_TITLE_LENGTH}),
                description TEXT NOT NULL CHECK (length(description) <= {MAX_DESCRIPTION_LENGTH}),
                author_id INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (author_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS submissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                task_id INTEGER NOT NULL,
                code TEXT NOT NULL CHECK (length(code) <= {MAX_CODE_LENGTH}),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                submission_id INTEGER NOT NULL,
                reviewer_id INTEGER NOT NULL,
                comment TEXT NOT NULL CHECK (length(comment) <= {MAX_REVIEW_COMMENT_LENGTH}),
                score INTEGER NOT NULL CHECK (score BETWEEN {MIN_REVIEW_SCORE} AND {MAX_REVIEW_SCORE}),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (submission_id) REFERENCES submissions(id) ON DELETE CASCADE,
                FOREIGN KEY (reviewer_id) REFERENCES users(id) ON DELETE CASCADE,
                UNIQUE (submission_id, reviewer_id)
            );

            CREATE INDEX IF NOT EXISTS idx_tasks_author_id ON tasks(author_id);
            CREATE INDEX IF NOT EXISTS idx_submissions_user_id ON submissions(user_id);
            CREATE INDEX IF NOT EXISTS idx_submissions_task_id ON submissions(task_id);
            CREATE INDEX IF NOT EXISTS idx_reviews_submission_id ON reviews(submission_id);
            CREATE INDEX IF NOT EXISTS idx_reviews_reviewer_id ON reviews(reviewer_id);
            """
        )
        connection.commit()
