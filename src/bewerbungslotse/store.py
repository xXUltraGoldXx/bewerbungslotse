"""SQLite storage, settings and encryption of stored credentials."""
import contextlib
import datetime as dt
import hashlib
import os
import time
import sqlite3
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

# Settings stored encrypted. The web UI never renders these back.
SECRETS = {"ai.key", "mail.smtp_password", "mail.imap_password", "telegram.token"}

DEFAULTS = {
    "ui.lang": "de",
    "search.days": "7",
    "search.radius": "40",
    "search.remote": "any",
    "sources.ba": "1",
    "sources.arbeitnow": "1",
    "salary.rule": "on_request",
    "ai.provider": "none",
    "ai.max_per_run": "20",
    "mail.smtp_port": "465",
    "mail.smtp_security": "ssl",
    "mail.imap_port": "993",
    "mail.imap_folder": "INBOX",
    "telegram.api_url": "https://api.telegram.org",
    "auto.enabled": "0",
    "inbox.auto_status": "1",
    "followup.days": "14",
    "auto.threshold": "5",
    "auto.daily_max": "3",
    "schedule.search_time": "",
    "schedule.inbox_minutes": "0",
    "letter.lang": "de",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY, uid TEXT UNIQUE NOT NULL, source TEXT, company TEXT, title TEXT, url TEXT,
    location TEXT, posted TEXT, salary TEXT, text TEXT, email TEXT, remote INTEGER DEFAULT 0,
    fit INTEGER DEFAULT 0, rule_fit INTEGER DEFAULT 0, points INTEGER DEFAULT 0, reasons TEXT DEFAULT '[]', ai_note TEXT DEFAULT '',
    excluded TEXT DEFAULT '', state TEXT DEFAULT 'new', found_at TEXT);
CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT, job_id INTEGER, company TEXT NOT NULL, position TEXT NOT NULL, link TEXT DEFAULT '',
    channel TEXT DEFAULT '', applied_on TEXT DEFAULT '', status TEXT DEFAULT 'prepared', salary_wish TEXT DEFAULT '',
    contact TEXT DEFAULT '', contact_email TEXT DEFAULT '', next_step TEXT DEFAULT '', appointment TEXT DEFAULT '',
    notes TEXT DEFAULT '', created TEXT, updated TEXT);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY, application_id INTEGER NOT NULL REFERENCES applications(id) ON DELETE CASCADE,
    at TEXT, text TEXT);
CREATE TABLE IF NOT EXISTS drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, job_id INTEGER, to_addr TEXT DEFAULT '', subject TEXT DEFAULT '', body TEXT DEFAULT '',
    state TEXT DEFAULT 'draft', auto INTEGER DEFAULT 0, created TEXT, sent_at TEXT DEFAULT '');
CREATE UNIQUE INDEX IF NOT EXISTS one_live_draft ON drafts(job_id) WHERE state IN ('draft','sending','unclear');
CREATE TABLE IF NOT EXISTS mails (
    id INTEGER PRIMARY KEY, msgid TEXT UNIQUE NOT NULL, from_addr TEXT, subject TEXT, date TEXT, kind TEXT,
    application_id INTEGER, snippet TEXT, seen_at TEXT);
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, stored TEXT NOT NULL, size INTEGER, attach INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS log (id INTEGER PRIMARY KEY, at TEXT, level TEXT, text TEXT);
"""


def default_data_dir() -> Path:
    if os.environ.get("BL_DATA_DIR"):
        return Path(os.environ["BL_DATA_DIR"])
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "bewerbungslotse"


def now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def _load_key(data_dir: Path) -> bytes:
    """BL_SECRET_KEY keeps the key out of the data directory; otherwise a key file is created next to the database."""
    env = os.environ.get("BL_SECRET_KEY", "").strip()
    if env:
        return env.encode()
    path = data_dir / "secret.key"
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        pass  # already there, or a second process created it a moment ago
    else:
        with os.fdopen(fd, "wb") as f:
            f.write(Fernet.generate_key())
    for _ in range(50):  # another process may have created the file and not written it yet
        key = path.read_bytes().strip()
        if key:
            return key
        time.sleep(0.05)
    return b""


class Store:
    def __init__(self, data_dir: Path | str | None = None):
        self.dir = Path(data_dir) if data_dir else default_data_dir()
        self.dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        (self.dir / "documents").mkdir(exist_ok=True, mode=0o700)
        self.path = self.dir / "lotse.db"
        key = _load_key(self.dir)
        try:
            self._fernet = Fernet(key)
        except ValueError as e:
            raise SystemExit("BL_SECRET_KEY / secret.key is not a valid Fernet key "
                             "(create one with: bewerbungslotse genkey)") from e
        self.session_key = hashlib.sha256(b"session:" + key).digest()
        with self.db() as c:
            c.executescript(SCHEMA)
        os.chmod(self.path, 0o600)
        with contextlib.suppress(OSError):
            os.chmod(self.dir, 0o700)
        for row in self.q("SELECT key, value FROM settings WHERE value != ''"):
            if row["key"] in SECRETS and self._decrypt(row["value"]) is None:
                self.log("Gespeicherte Zugangsdaten sind mit dem aktuellen Schlüssel nicht lesbar "
                         "(BL_SECRET_KEY oder secret.key geändert?). Bitte neu eintragen.", "error")
                break

    @contextlib.contextmanager
    def db(self):
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def q(self, sql: str, args=()) -> list:
        with self.db() as c:
            return c.execute(sql, args).fetchall()

    def one(self, sql: str, args=()):
        rows = self.q(sql, args)
        return rows[0] if rows else None

    def x(self, sql: str, args=()) -> int:
        with self.db() as c:
            return c.execute(sql, args).lastrowid or 0

    def change(self, sql: str, args=()) -> int:
        """Number of rows an UPDATE/DELETE touched."""
        with self.db() as c:
            return c.execute(sql, args).rowcount

    def _decrypt(self, value: str) -> str | None:
        try:
            return self._fernet.decrypt(value.encode()).decode()
        except InvalidToken:
            return None

    # ---- settings
    def get(self, key: str, default: str | None = None) -> str:
        row = self.one("SELECT value FROM settings WHERE key=?", (key,))
        if row is None:
            return DEFAULTS.get(key, "") if default is None else default
        value = row["value"]
        if key in SECRETS:
            # Wrong key (e.g. BL_SECRET_KEY changed): treat as unset instead of crashing every page.
            return self._decrypt(value) or ""
        return value

    def set(self, key: str, value: str) -> None:
        value = str(value)
        if key in SECRETS and value.strip():
            # Pasted tokens often carry a trailing blank or line break.
            value = self._fernet.encrypt(value.strip().encode()).decode()
        self.x("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               (key, value))

    def has(self, key: str) -> bool:
        return bool(self.get(key))

    def lines(self, key: str) -> list:
        return [z.strip() for z in self.get(key).splitlines() if z.strip()]

    def num(self, key: str, default: int = 0) -> int:
        try:
            return int(self.get(key) or default)
        except ValueError:
            return default

    def flag(self, key: str) -> bool:
        return self.get(key) == "1"

    def log(self, text: str, level: str = "info") -> None:
        self.x("INSERT INTO log(at,level,text) VALUES(?,?,?)", (now(), level, text[:2000]))
        self.x("DELETE FROM log WHERE id < (SELECT MAX(id) FROM log) - 500")
