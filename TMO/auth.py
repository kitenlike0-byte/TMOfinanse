# auth.py
import sqlite3
import secrets
import datetime
from passlib.context import CryptContext
from fastapi import HTTPException, Request, Response

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

DB_PATH = "app_finance.db"
SESSION_DURATION_DAYS = 30


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_auth_tables():
    conn = get_conn()
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS accounts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        display_name TEXT,
        created_at TEXT
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS sessions (
        token TEXT PRIMARY KEY,
        account_id INTEGER NOT NULL,
        created_at TEXT,
        expires_at TEXT,
        FOREIGN KEY (account_id) REFERENCES accounts(id)
    )""")
    conn.commit()
    conn.close()


def validate_username(username: str):
    username = username.strip()
    if len(username) < 3 or len(username) > 24:
        raise HTTPException(400, "Имя пользователя должно быть от 3 до 24 символов")
    if not username.replace("_", "").isalnum():
        raise HTTPException(400, "Только буквы, цифры и подчёркивание")
    return username


def validate_password(password: str):
    if len(password) < 6:
        raise HTTPException(400, "Пароль должен быть минимум 6 символов")
    if len(password) > 72:
        raise HTTPException(400, "Пароль слишком длинный")
    return password


def register(username: str, password: str, display_name: str = "") -> dict:
    username = validate_username(username)
    validate_password(password)

    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT id FROM accounts WHERE username=?", (username,))
    if c.fetchone():
        conn.close()
        raise HTTPException(409, "Это имя уже занято")

    password_hash = pwd_context.hash(password)
    now = datetime.datetime.now().isoformat()
    c.execute(
        "INSERT INTO accounts (username, password_hash, display_name, created_at) VALUES (?,?,?,?)",
        (username, password_hash, display_name.strip() or username, now)
    )
    account_id = c.lastrowid
    conn.commit()
    conn.close()
    return {"account_id": account_id, "username": username}


def login(username: str, password: str) -> dict:
    username = username.strip()
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM accounts WHERE username=?", (username,))
    row = c.fetchone()
    conn.close()

    if not row or not pwd_context.verify(password, row["password_hash"]):
        raise HTTPException(401, "Неверное имя пользователя или пароль")

    return {"account_id": row["id"], "username": row["username"], "display_name": row["display_name"]}


def create_session(account_id: int) -> str:
    token = secrets.token_urlsafe(32)
    now = datetime.datetime.now()
    expires = now + datetime.timedelta(days=SESSION_DURATION_DAYS)

    conn = get_conn()
    conn.execute(
        "INSERT INTO sessions (token, account_id, created_at, expires_at) VALUES (?,?,?,?)",
        (token, account_id, now.isoformat(), expires.isoformat())
    )
    conn.commit()
    conn.close()
    return token


def get_account_from_token(token: str) -> dict:
    if not token:
        raise HTTPException(401, "Не авторизован")

    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM sessions WHERE token=?", (token,))
    session = c.fetchone()

    if not session:
        conn.close()
        raise HTTPException(401, "Сессия не найдена")

    expires_at = datetime.datetime.fromisoformat(session["expires_at"])
    if datetime.datetime.now() > expires_at:
        conn.execute("DELETE FROM sessions WHERE token=?", (token,))
        conn.commit()
        conn.close()
        raise HTTPException(401, "Сессия истекла, войдите снова")

    c.execute("SELECT * FROM accounts WHERE id=?", (session["account_id"],))
    account = c.fetchone()
    conn.close()

    if not account:
        raise HTTPException(401, "Аккаунт не найден")

    return dict(account)


def delete_session(token: str):
    conn = get_conn()
    conn.execute("DELETE FROM sessions WHERE token=?", (token,))
    conn.commit()
    conn.close()


def get_current_account(request: Request) -> dict:
    """Dependency для защищённых эндпоинтов — достаёт аккаунт из cookie."""
    token = request.cookies.get("session_token")
    return get_account_from_token(token)


def set_session_cookie(response: Response, token: str):
    response.set_cookie(
        key="session_token",
        value=token,
        httponly=True,
        secure=True,       # Только HTTPS в продакшене (на Render будет HTTPS)
        samesite="lax",
        max_age=SESSION_DURATION_DAYS * 24 * 3600,
        path="/",
    )


def clear_session_cookie(response: Response):
    response.delete_cookie(key="session_token", path="/")
