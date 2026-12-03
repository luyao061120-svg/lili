import hashlib
import hmac
import re
import secrets
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from .config import DATA_DIR

AUTH_DB_PATH = DATA_DIR / "auth.db"
USERS_DIR = DATA_DIR / "users"
SESSION_DAYS = 30
PBKDF2_ROUNDS = 200_000


class AuthError(Exception):
    pass


def _now() -> datetime:
    return datetime.now()


class AuthManager:
    """账号与会话管理。账号库与每个用户的数据库分离，便于隔离和删除。"""

    def __init__(self, path: str | Path = AUTH_DB_PATH, users_dir: str | Path = USERS_DIR):
        self.path = str(path)
        self.users_dir = Path(users_dir)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.users_dir.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                display_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                salt TEXT NOT NULL,
                created_at TEXT NOT NULL,
                last_login TEXT
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            );
            """
        )
        self.conn.execute("DELETE FROM sessions WHERE expires_at < ?", (_now().isoformat(timespec="seconds"),))
        self.conn.commit()

    @staticmethod
    def _validate(username: str, password: str, display_name: str) -> None:
        if not re.fullmatch(r"[A-Za-z0-9_\u4e00-\u9fa5]{2,20}", username or ""):
            raise AuthError("用户名需为 2-20 位中文、字母、数字或下划线。")
        if len(password or "") < 8:
            raise AuthError("密码至少 8 位。")
        if not (1 <= len(display_name or "") <= 20):
            raise AuthError("称呼需为 1-20 个字符。")

    @staticmethod
    def _hash(password: str, salt_hex: str) -> str:
        return hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), PBKDF2_ROUNDS
        ).hex()

    @staticmethod
    def _public_user(row: sqlite3.Row) -> dict:
        return {
            "id": row["id"],
            "username": row["username"],
            "display_name": row["display_name"],
            "created_at": row["created_at"],
        }

    def register(self, username: str, password: str, display_name: str) -> dict:
        username = (username or "").strip()
        display_name = (display_name or "").strip()
        self._validate(username, password, display_name)
        exists = self.conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone()
        if exists:
            raise AuthError("这个用户名已经被注册了。")
        salt = secrets.token_hex(16)
        pw_hash = self._hash(password, salt)
        now = _now().isoformat(timespec="seconds")
        cur = self.conn.execute(
            "INSERT INTO users(username, display_name, password_hash, salt, created_at) VALUES (?, ?, ?, ?, ?)",
            (username, display_name, pw_hash, salt, now),
        )
        self.conn.commit()
        row = self.conn.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
        return self._public_user(row)

    def login(self, username: str, password: str) -> tuple[dict, str]:
        row = self.conn.execute("SELECT * FROM users WHERE username = ?", ((username or "").strip(),)).fetchone()
        if not row:
            raise AuthError("用户名或密码不正确。")
        candidate = self._hash(password or "", row["salt"])
        if not hmac.compare_digest(candidate, row["password_hash"]):
            raise AuthError("用户名或密码不正确。")
        now = _now()
        token = secrets.token_urlsafe(32)
        self.conn.execute(
            "INSERT INTO sessions(token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (
                token,
                row["id"],
                now.isoformat(timespec="seconds"),
                (now + timedelta(days=SESSION_DAYS)).isoformat(timespec="seconds"),
            ),
        )
        self.conn.execute(
            "UPDATE users SET last_login = ? WHERE id = ?",
            (now.isoformat(timespec="seconds"), row["id"]),
        )
        self.conn.commit()
        return self._public_user(row), token

    def get_user_by_token(self, token: str | None) -> dict | None:
        if not token:
            return None
        row = self.conn.execute(
            "SELECT u.*, s.expires_at FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token = ?",
            (token,),
        ).fetchone()
        if not row:
            return None
        if row["expires_at"] < _now().isoformat(timespec="seconds"):
            self.conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
            self.conn.commit()
            return None
        return self._public_user(row)

    def logout(self, token: str | None) -> None:
        if token:
            self.conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
            self.conn.commit()

    def db_path_for(self, user: dict) -> Path:
        return self.users_dir / f"user_{int(user['id'])}.db"

    def user_count(self) -> int:
        return int(self.conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"])
