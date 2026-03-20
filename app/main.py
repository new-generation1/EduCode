from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .auth import clear_session_cookie, hash_password, resolve_user_id, set_session_cookie, verify_password
from .config import (
    MAX_CODE_LENGTH,
    MAX_DESCRIPTION_LENGTH,
    MAX_REVIEW_COMMENT_LENGTH,
    MAX_REVIEW_SCORE,
    MAX_TITLE_LENGTH,
    MAX_USERNAME_LENGTH,
    MIN_REVIEW_SCORE,
    MIN_PASSWORD_LENGTH,
    SESSION_COOKIE_NAME,
)
from .db import get_connection, init_db

APP_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(APP_DIR / "templates"))
_MISSING = object()

app = FastAPI(
    title="EduCode MVP",
    description="Базовая веб-платформа для обучения программированию на FastAPI и SQLite.",
)
app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")


@app.on_event("startup")
def startup() -> None:
    init_db()


def redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url=url, status_code=status.HTTP_303_SEE_OTHER)


def row_to_dict(row: Optional[sqlite3.Row]) -> Optional[dict[str, Any]]:
    if row is None:
        return None
    return dict(row)


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(row) for row in rows]


def get_current_user(request: Request) -> Optional[dict[str, Any]]:
    cached_user = getattr(request.state, "current_user", _MISSING)
    if cached_user is not _MISSING:
        return cached_user

    session_value = request.cookies.get(SESSION_COOKIE_NAME)
    user_id = resolve_user_id(session_value)
    if user_id is None:
        request.state.current_user = None
        return None

    with get_connection() as connection:
        user = connection.execute(
            "SELECT id, username, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()

    current_user = row_to_dict(user)
    request.state.current_user = current_user
    return current_user


def render_template(
    request: Request,
    template_name: str,
    context: Optional[dict[str, Any]] = None,
    status_code: int = status.HTTP_200_OK,
) -> HTMLResponse:
    payload = {
        "request": request,
        "current_user": get_current_user(request),
        "notice": request.query_params.get("notice"),
    }
    if context:
        payload.update(context)
    return templates.TemplateResponse(
        request=request,
        name=template_name,
        context=payload,
        status_code=status_code,
    )


def require_user(request: Request) -> tuple[Optional[dict[str, Any]], Optional[RedirectResponse]]:
    current_user = get_current_user(request)
    if current_user is None:
        return None, redirect("/login?notice=Войдите, чтобы продолжить")
    return current_user, None


def build_error_response(
    request: Request,
    title: str,
    message: str,
    status_code: int,
) -> HTMLResponse:
    return render_template(
        request,
        "error.html",
        {
            "page_title": title,
            "error_title": title,
            "error_message": message,
        },
        status_code=status_code,
    )


def validate_username(username: str) -> Optional[str]:
    if not username:
        return "Введите username."
    if len(username) > MAX_USERNAME_LENGTH:
        return f"Username должен быть не длиннее {MAX_USERNAME_LENGTH} символов."
    if not re.fullmatch(r"[A-Za-z0-9_]+", username):
        return "Username может содержать только латинские буквы, цифры и _."
    return None


def validate_password(password: str) -> Optional[str]:
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Пароль должен содержать минимум {MIN_PASSWORD_LENGTH} символов."
    return None


def validate_task(title: str, description: str) -> Optional[str]:
    if not title:
        return "Введите название задачи."
    if len(title) > MAX_TITLE_LENGTH:
        return f"Название должно быть не длиннее {MAX_TITLE_LENGTH} символов."
    if not description:
        return "Введите описание задачи."
    if len(description) > MAX_DESCRIPTION_LENGTH:
        return f"Описание должно быть не длиннее {MAX_DESCRIPTION_LENGTH} символов."
    return None


def validate_code(code: str) -> Optional[str]:
    if not code.strip():
        return "Добавьте код решения."
    if len(code) > MAX_CODE_LENGTH:
        return f"Решение должно быть не длиннее {MAX_CODE_LENGTH} символов."
    return None


def validate_review(comment: str, score: int) -> Optional[str]:
    if not comment.strip():
        return "Добавьте комментарий к проверке."
    if len(comment) > MAX_REVIEW_COMMENT_LENGTH:
        return f"Комментарий должен быть не длиннее {MAX_REVIEW_COMMENT_LENGTH} символов."
    if score < MIN_REVIEW_SCORE or score > MAX_REVIEW_SCORE:
        return f"Оценка должна быть от {MIN_REVIEW_SCORE} до {MAX_REVIEW_SCORE}."
    return None


@app.get("/", response_class=HTMLResponse)
def root(request: Request) -> Response:
    if get_current_user(request):
        return redirect("/tasks")
    return redirect("/login")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/register", response_class=HTMLResponse)
def register_page(request: Request) -> Response:
    if get_current_user(request):
        return redirect("/tasks")
    return render_template(request, "register.html", {"page_title": "Регистрация"})


@app.post("/register", response_class=HTMLResponse)
def register(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
) -> Response:
    if get_current_user(request):
        return redirect("/tasks")

    username = username.strip()
    error = validate_username(username) or validate_password(password)
    if error:
        return render_template(
            request,
            "register.html",
            {
                "page_title": "Регистрация",
                "error": error,
                "form_data": {"username": username},
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    with get_connection() as connection:
        try:
            cursor = connection.execute(
                "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                (username, hash_password(password)),
            )
            connection.commit()
        except sqlite3.IntegrityError:
            return render_template(
                request,
                "register.html",
                {
                    "page_title": "Регистрация",
                    "error": "Пользователь с таким username уже существует.",
                    "form_data": {"username": username},
                },
                status_code=status.HTTP_400_BAD_REQUEST,
            )

    response = redirect("/tasks?notice=Аккаунт создан. Добро пожаловать в EduCode!")
    set_session_cookie(response, cursor.lastrowid)
    return response


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request) -> Response:
    if get_current_user(request):
        return redirect("/tasks")
    return render_template(request, "login.html", {"page_title": "Вход"})


@app.post("/login", response_class=HTMLResponse)
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
) -> Response:
    if get_current_user(request):
        return redirect("/tasks")

    username = username.strip()

    with get_connection() as connection:
        user = connection.execute(
            "SELECT id, username, password_hash FROM users WHERE username = ?",
            (username,),
        ).fetchone()

    if user is None or not verify_password(password, user["password_hash"]):
        return render_template(
            request,
            "login.html",
            {
                "page_title": "Вход",
                "error": "Неверный username или пароль.",
                "form_data": {"username": username},
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    response = redirect("/tasks?notice=Вы успешно вошли в систему.")
    set_session_cookie(response, user["id"])
    return response


@app.post("/logout")
def logout() -> Response:
    response = redirect("/login?notice=Сессия завершена.")
    clear_session_cookie(response)
    return response


@app.get("/tasks", response_class=HTMLResponse)
def tasks_list(request: Request) -> Response:
    current_user, redirect_response = require_user(request)
    if redirect_response:
        return redirect_response

    with get_connection() as connection:
        tasks = connection.execute(
            """
            SELECT tasks.id, tasks.title, tasks.description, tasks.created_at,
                   users.username AS author_username
            FROM tasks
            JOIN users ON users.id = tasks.author_id
            ORDER BY tasks.id DESC
            """
        ).fetchall()

    return render_template(
        request,
        "tasks.html",
        {
            "page_title": "Задачи",
            "tasks": rows_to_dicts(tasks),
            "current_user": current_user,
        },
    )


@app.get("/tasks/new", response_class=HTMLResponse)
def create_task_page(request: Request) -> Response:
    _, redirect_response = require_user(request)
    if redirect_response:
        return redirect_response

    return render_template(
        request,
        "create_task.html",
        {
            "page_title": "Новая задача",
            "limits": {
                "title": MAX_TITLE_LENGTH,
                "description": MAX_DESCRIPTION_LENGTH,
            },
        },
    )


@app.post("/tasks", response_class=HTMLResponse)
def create_task(
    request: Request,
    title: str = Form(...),
    description: str = Form(...),
) -> Response:
    current_user, redirect_response = require_user(request)
    if redirect_response:
        return redirect_response

    title = title.strip()
    description = description.strip()
    error = validate_task(title, description)
    if error:
        return render_template(
            request,
            "create_task.html",
            {
                "page_title": "Новая задача",
                "error": error,
                "form_data": {"title": title, "description": description},
                "limits": {
                    "title": MAX_TITLE_LENGTH,
                    "description": MAX_DESCRIPTION_LENGTH,
                },
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    with get_connection() as connection:
        cursor = connection.execute(
            "INSERT INTO tasks (title, description, author_id) VALUES (?, ?, ?)",
            (title, description, current_user["id"]),
        )
        connection.commit()

    return redirect(f"/tasks/{cursor.lastrowid}?notice=Задача успешно создана.")


@app.get("/tasks/{task_id}", response_class=HTMLResponse)
def task_detail(task_id: int, request: Request) -> Response:
    current_user, redirect_response = require_user(request)
    if redirect_response:
        return redirect_response

    with get_connection() as connection:
        task = connection.execute(
            """
            SELECT tasks.id, tasks.title, tasks.description, tasks.created_at,
                   users.username AS author_username
            FROM tasks
            JOIN users ON users.id = tasks.author_id
            WHERE tasks.id = ?
            """,
            (task_id,),
        ).fetchone()

        my_submissions = connection.execute(
            """
            SELECT id, code, created_at
            FROM submissions
            WHERE user_id = ? AND task_id = ?
            ORDER BY id DESC
            """,
            (current_user["id"], task_id),
        ).fetchall()

        review_stats = connection.execute(
            """
            SELECT COUNT(*) AS submission_count
            FROM submissions
            WHERE task_id = ? AND user_id != ?
            """,
            (task_id, current_user["id"]),
        ).fetchone()

    if task is None:
        return build_error_response(
            request,
            "Задача не найдена",
            "Запрошенная задача отсутствует в базе данных.",
            status.HTTP_404_NOT_FOUND,
        )

    return render_template(
        request,
        "task_detail.html",
        {
            "page_title": task["title"],
            "task": row_to_dict(task),
            "my_submissions": rows_to_dicts(my_submissions),
            "limits": {"code": MAX_CODE_LENGTH},
            "review_stats": row_to_dict(review_stats),
        },
    )


@app.post("/submit", response_class=HTMLResponse)
def submit_solution(
    request: Request,
    task_id: int = Form(...),
    code: str = Form(...),
) -> Response:
    current_user, redirect_response = require_user(request)
    if redirect_response:
        return redirect_response

    code = code.rstrip()
    error = validate_code(code)

    with get_connection() as connection:
        task = connection.execute(
            """
            SELECT tasks.id, tasks.title, tasks.description, tasks.created_at,
                   users.username AS author_username
            FROM tasks
            JOIN users ON users.id = tasks.author_id
            WHERE tasks.id = ?
            """,
            (task_id,),
        ).fetchone()

        if task is None:
            return build_error_response(
                request,
                "Нельзя отправить решение",
                "Сначала должна существовать задача, к которой относится решение.",
                status.HTTP_404_NOT_FOUND,
            )

        if error:
            my_submissions = connection.execute(
                """
                SELECT id, code, created_at
                FROM submissions
                WHERE user_id = ? AND task_id = ?
                ORDER BY id DESC
                """,
                (current_user["id"], task_id),
            ).fetchall()
            return render_template(
                request,
                "task_detail.html",
                {
                    "page_title": task["title"],
                    "task": row_to_dict(task),
                    "my_submissions": rows_to_dicts(my_submissions),
                    "error": error,
                    "form_data": {"code": code},
                    "limits": {"code": MAX_CODE_LENGTH},
                    "review_stats": {"submission_count": 0},
                },
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        connection.execute(
            "INSERT INTO submissions (user_id, task_id, code) VALUES (?, ?, ?)",
            (current_user["id"], task_id, code),
        )
        connection.commit()

    return redirect("/my-submissions?notice=Решение отправлено.")


@app.get("/tasks/{task_id}/submissions", response_class=HTMLResponse)
def task_submissions(task_id: int, request: Request) -> Response:
    current_user, redirect_response = require_user(request)
    if redirect_response:
        return redirect_response

    with get_connection() as connection:
        task = connection.execute(
            """
            SELECT tasks.id, tasks.title, tasks.description, users.username AS author_username
            FROM tasks
            JOIN users ON users.id = tasks.author_id
            WHERE tasks.id = ?
            """,
            (task_id,),
        ).fetchone()

        submissions = connection.execute(
            """
            SELECT submissions.id, submissions.code, submissions.created_at,
                   users.username AS author_username,
                   COALESCE(review_stats.review_count, 0) AS review_count,
                   ROUND(COALESCE(review_stats.avg_score, 0), 2) AS avg_score,
                   CASE WHEN existing_reviews.id IS NULL THEN 0 ELSE 1 END AS is_reviewed_by_me
            FROM submissions
            JOIN users ON users.id = submissions.user_id
            LEFT JOIN (
                SELECT submission_id,
                       COUNT(*) AS review_count,
                       AVG(score) AS avg_score
                FROM reviews
                GROUP BY submission_id
            ) AS review_stats ON review_stats.submission_id = submissions.id
            LEFT JOIN reviews AS existing_reviews
                ON existing_reviews.submission_id = submissions.id
               AND existing_reviews.reviewer_id = ?
            WHERE submissions.task_id = ?
              AND submissions.user_id != ?
            ORDER BY submissions.id DESC
            """,
            (current_user["id"], task_id, current_user["id"]),
        ).fetchall()

    if task is None:
        return build_error_response(
            request,
            "Задача не найдена",
            "Невозможно показать решения по несуществующей задаче.",
            status.HTTP_404_NOT_FOUND,
        )

    return render_template(
        request,
        "task_submissions.html",
        {
            "page_title": f"Решения по задаче #{task_id}",
            "task": row_to_dict(task),
            "submissions": rows_to_dicts(submissions),
        },
    )


@app.get("/submissions/{submission_id}", response_class=HTMLResponse)
def submission_detail(submission_id: int, request: Request) -> Response:
    current_user, redirect_response = require_user(request)
    if redirect_response:
        return redirect_response

    with get_connection() as connection:
        submission = connection.execute(
            """
            SELECT submissions.id, submissions.code, submissions.created_at,
                   submissions.user_id, submissions.task_id,
                   tasks.title AS task_title,
                   users.username AS author_username,
                   COALESCE(review_stats.review_count, 0) AS review_count,
                   ROUND(COALESCE(review_stats.avg_score, 0), 2) AS avg_score
            FROM submissions
            JOIN tasks ON tasks.id = submissions.task_id
            JOIN users ON users.id = submissions.user_id
            LEFT JOIN (
                SELECT submission_id,
                       COUNT(*) AS review_count,
                       AVG(score) AS avg_score
                FROM reviews
                GROUP BY submission_id
            ) AS review_stats ON review_stats.submission_id = submissions.id
            WHERE submissions.id = ?
            """,
            (submission_id,),
        ).fetchone()

        reviews = connection.execute(
            """
            SELECT reviews.id, reviews.comment, reviews.score, reviews.created_at,
                   users.username AS reviewer_username
            FROM reviews
            JOIN users ON users.id = reviews.reviewer_id
            WHERE reviews.submission_id = ?
            ORDER BY reviews.id DESC
            """,
            (submission_id,),
        ).fetchall()

        existing_review = connection.execute(
            """
            SELECT id, comment, score
            FROM reviews
            WHERE submission_id = ? AND reviewer_id = ?
            """,
            (submission_id, current_user["id"]),
        ).fetchone()

    if submission is None:
        return build_error_response(
            request,
            "Решение не найдено",
            "Запрошенное решение отсутствует в базе данных.",
            status.HTTP_404_NOT_FOUND,
        )

    submission_data = row_to_dict(submission)
    can_review = submission_data["user_id"] != current_user["id"] and existing_review is None

    return render_template(
        request,
        "submission_detail.html",
        {
            "page_title": f"Решение #{submission_id}",
            "submission": submission_data,
            "reviews": rows_to_dicts(reviews),
            "existing_review": row_to_dict(existing_review),
            "can_review": can_review,
            "limits": {
                "comment": MAX_REVIEW_COMMENT_LENGTH,
                "min_score": MIN_REVIEW_SCORE,
                "max_score": MAX_REVIEW_SCORE,
            },
        },
    )


@app.get("/submissions/{submission_id}/reviews")
def submission_reviews(submission_id: int, request: Request) -> dict[str, Any]:
    _, redirect_response = require_user(request)
    if redirect_response:
        return {"error": "authentication_required"}

    with get_connection() as connection:
        submission = connection.execute(
            "SELECT id FROM submissions WHERE id = ?",
            (submission_id,),
        ).fetchone()
        if submission is None:
            return {"error": "submission_not_found"}

        reviews = connection.execute(
            """
            SELECT reviews.id, reviews.comment, reviews.score, reviews.created_at,
                   users.username AS reviewer_username
            FROM reviews
            JOIN users ON users.id = reviews.reviewer_id
            WHERE reviews.submission_id = ?
            ORDER BY reviews.id DESC
            """,
            (submission_id,),
        ).fetchall()

    return {
        "submission_id": submission_id,
        "reviews": rows_to_dicts(reviews),
    }


@app.post("/review", response_class=HTMLResponse)
def create_review(
    request: Request,
    submission_id: int = Form(...),
    comment: str = Form(...),
    score: int = Form(...),
) -> Response:
    current_user, redirect_response = require_user(request)
    if redirect_response:
        return redirect_response

    comment = comment.strip()
    validation_error = validate_review(comment, score)

    with get_connection() as connection:
        submission = connection.execute(
            """
            SELECT submissions.id, submissions.user_id, submissions.task_id,
                   submissions.code, submissions.created_at,
                   tasks.title AS task_title,
                   users.username AS author_username,
                   COALESCE(review_stats.review_count, 0) AS review_count,
                   ROUND(COALESCE(review_stats.avg_score, 0), 2) AS avg_score
            FROM submissions
            JOIN tasks ON tasks.id = submissions.task_id
            JOIN users ON users.id = submissions.user_id
            LEFT JOIN (
                SELECT submission_id,
                       COUNT(*) AS review_count,
                       AVG(score) AS avg_score
                FROM reviews
                GROUP BY submission_id
            ) AS review_stats ON review_stats.submission_id = submissions.id
            WHERE submissions.id = ?
            """,
            (submission_id,),
        ).fetchone()

        reviews = connection.execute(
            """
            SELECT reviews.id, reviews.comment, reviews.score, reviews.created_at,
                   users.username AS reviewer_username
            FROM reviews
            JOIN users ON users.id = reviews.reviewer_id
            WHERE reviews.submission_id = ?
            ORDER BY reviews.id DESC
            """,
            (submission_id,),
        ).fetchall()

        existing_review = connection.execute(
            """
            SELECT id, comment, score
            FROM reviews
            WHERE submission_id = ? AND reviewer_id = ?
            """,
            (submission_id, current_user["id"]),
        ).fetchone()

        if submission is None:
            return build_error_response(
                request,
                "Нельзя создать review",
                "Такого решения не существует.",
                status.HTTP_404_NOT_FOUND,
            )

        if submission["user_id"] == current_user["id"]:
            validation_error = "Нельзя оценивать собственное решение."
        elif existing_review is not None:
            validation_error = "Вы уже оставили review для этого решения."

        if validation_error:
            return render_template(
                request,
                "submission_detail.html",
                {
                    "page_title": f"Решение #{submission_id}",
                    "submission": row_to_dict(submission),
                    "reviews": rows_to_dicts(reviews),
                    "existing_review": row_to_dict(existing_review),
                    "can_review": existing_review is None and submission["user_id"] != current_user["id"],
                    "error": validation_error,
                    "form_data": {"comment": comment, "score": score},
                    "limits": {
                        "comment": MAX_REVIEW_COMMENT_LENGTH,
                        "min_score": MIN_REVIEW_SCORE,
                        "max_score": MAX_REVIEW_SCORE,
                    },
                },
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        try:
            connection.execute(
                """
                INSERT INTO reviews (submission_id, reviewer_id, comment, score)
                VALUES (?, ?, ?, ?)
                """,
                (submission_id, current_user["id"], comment, score),
            )
            connection.commit()
        except sqlite3.IntegrityError:
            return render_template(
                request,
                "submission_detail.html",
                {
                    "page_title": f"Решение #{submission_id}",
                    "submission": row_to_dict(submission),
                    "reviews": rows_to_dicts(reviews),
                    "existing_review": row_to_dict(existing_review),
                    "can_review": False,
                    "error": "Review уже существует для этого решения.",
                    "form_data": {"comment": comment, "score": score},
                    "limits": {
                        "comment": MAX_REVIEW_COMMENT_LENGTH,
                        "min_score": MIN_REVIEW_SCORE,
                        "max_score": MAX_REVIEW_SCORE,
                    },
                },
                status_code=status.HTTP_400_BAD_REQUEST,
            )

    return redirect(f"/submissions/{submission_id}?notice=Review сохранён.")


@app.get("/my-submissions", response_class=HTMLResponse)
def my_submissions(request: Request) -> Response:
    current_user, redirect_response = require_user(request)
    if redirect_response:
        return redirect_response

    with get_connection() as connection:
        submissions = connection.execute(
            """
            SELECT submissions.id, submissions.code, submissions.created_at,
                   tasks.id AS task_id, tasks.title AS task_title,
                   COALESCE(review_stats.review_count, 0) AS review_count,
                   ROUND(COALESCE(review_stats.avg_score, 0), 2) AS avg_score
            FROM submissions
            JOIN tasks ON tasks.id = submissions.task_id
            LEFT JOIN (
                SELECT submission_id,
                       COUNT(*) AS review_count,
                       AVG(score) AS avg_score
                FROM reviews
                GROUP BY submission_id
            ) AS review_stats ON review_stats.submission_id = submissions.id
            WHERE submissions.user_id = ?
            ORDER BY submissions.id DESC
            """,
            (current_user["id"],),
        ).fetchall()

    return render_template(
        request,
        "my_submissions.html",
        {
            "page_title": "Мои решения",
            "submissions": rows_to_dicts(submissions),
        },
    )


@app.get("/ratings", response_class=HTMLResponse)
def ratings(request: Request) -> Response:
    _, redirect_response = require_user(request)
    if redirect_response:
        return redirect_response

    with get_connection() as connection:
        users = connection.execute(
            """
            SELECT users.id,
                   users.username,
                   ROUND(COALESCE(author_stats.avg_score, 0), 2) AS author_avg_score,
                   COALESCE(author_stats.reviewed_submissions, 0) AS reviewed_submissions,
                   COALESCE(reviewer_stats.review_count, 0) AS review_count
            FROM users
            LEFT JOIN (
                SELECT submissions.user_id AS user_id,
                       AVG(reviews.score) AS avg_score,
                       COUNT(DISTINCT submissions.id) AS reviewed_submissions
                FROM submissions
                JOIN reviews ON reviews.submission_id = submissions.id
                GROUP BY submissions.user_id
            ) AS author_stats ON author_stats.user_id = users.id
            LEFT JOIN (
                SELECT reviewer_id AS user_id, COUNT(*) AS review_count
                FROM reviews
                GROUP BY reviewer_id
            ) AS reviewer_stats ON reviewer_stats.user_id = users.id
            ORDER BY author_avg_score DESC, review_count DESC, users.username ASC
            """
        ).fetchall()

    return render_template(
        request,
        "ratings.html",
        {
            "page_title": "Рейтинг пользователей",
            "users": rows_to_dicts(users),
        },
    )
