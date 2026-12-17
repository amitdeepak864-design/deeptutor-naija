"""SQLite storage and versioned migrations for NaijaTutor.

The database lives at ``$NAIJATUTOR_DB_PATH`` or
``data/system/naijatutor/naijatutor.db``. Migrations are append-only: each
entry in :data:`MIGRATIONS` runs once, in order, inside a transaction, and is
recorded in ``nt_schema_migrations``. Never edit a migration that has shipped;
add a new one.

Run pending migrations explicitly with::

    python -m deeptutor.naijatutor.db migrate

They also run automatically the first time the database is opened.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
import sys
import threading

_LOCK = threading.Lock()
_MIGRATED: set[str] = set()

MIGRATIONS: list[tuple[str, str]] = [
    (
        "0001_initial",
        """
        CREATE TABLE nt_settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            updated_by TEXT NOT NULL DEFAULT ''
        );

        -- One row per student account (user_id is DeepTutor's account id).
        CREATE TABLE nt_profiles (
            user_id TEXT PRIMARY KEY,
            username TEXT NOT NULL,
            full_name TEXT NOT NULL DEFAULT '',
            email TEXT NOT NULL DEFAULT '',
            phone TEXT NOT NULL DEFAULT '',
            exam_category TEXT NOT NULL DEFAULT 'JAMB',
            subjects TEXT NOT NULL DEFAULT '[]',
            exam_date TEXT NOT NULL DEFAULT '',
            target_course TEXT NOT NULL DEFAULT '',
            guardian_name TEXT NOT NULL DEFAULT '',
            guardian_email TEXT NOT NULL DEFAULT '',
            guardian_phone TEXT NOT NULL DEFAULT '',
            signup_network TEXT NOT NULL DEFAULT '',
            signup_device TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE UNIQUE INDEX nt_profiles_email ON nt_profiles(email) WHERE email <> '';

        -- Premium entitlement, attached to the account (not a device).
        CREATE TABLE nt_entitlements (
            user_id TEXT PRIMARY KEY,
            plan TEXT NOT NULL DEFAULT 'premium_lifetime',
            status TEXT NOT NULL CHECK (status IN ('active', 'revoked')),
            source TEXT NOT NULL CHECK (source IN ('paystack', 'admin')),
            payment_reference TEXT NOT NULL DEFAULT '',
            granted_at TEXT NOT NULL,
            revoked_at TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL
        );

        -- Daily usage counters per account and per device/network fingerprint.
        CREATE TABLE nt_usage (
            subject_kind TEXT NOT NULL CHECK (subject_kind IN ('user', 'device', 'network')),
            subject_id TEXT NOT NULL,
            day TEXT NOT NULL,
            kind TEXT NOT NULL,
            count INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (subject_kind, subject_id, day, kind)
        );

        CREATE TABLE nt_signups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            network TEXT NOT NULL,
            device TEXT NOT NULL DEFAULT '',
            user_id TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE INDEX nt_signups_network ON nt_signups(network, created_at);
        CREATE INDEX nt_signups_device ON nt_signups(device, created_at);

        CREATE TABLE nt_payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            reference TEXT NOT NULL UNIQUE,
            user_id TEXT NOT NULL,
            amount_kobo INTEGER NOT NULL,
            currency TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('pending', 'success', 'failed', 'abandoned')),
            payer_email TEXT NOT NULL DEFAULT '',
            paid_by TEXT NOT NULL DEFAULT 'student' CHECK (paid_by IN ('student', 'guardian')),
            guardian_name TEXT NOT NULL DEFAULT '',
            authorization_url TEXT NOT NULL DEFAULT '',
            access_code TEXT NOT NULL DEFAULT '',
            gateway_transaction_id TEXT NOT NULL DEFAULT '',
            gateway_response TEXT NOT NULL DEFAULT '',
            channel TEXT NOT NULL DEFAULT '',
            paid_at TEXT NOT NULL DEFAULT '',
            verified_at TEXT NOT NULL DEFAULT '',
            receipt_number TEXT UNIQUE,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX nt_payments_user ON nt_payments(user_id, created_at);
        CREATE INDEX nt_payments_status ON nt_payments(status, created_at);

        CREATE TABLE nt_webhook_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_key TEXT NOT NULL UNIQUE,
            event TEXT NOT NULL,
            reference TEXT NOT NULL DEFAULT '',
            signature_valid INTEGER NOT NULL,
            outcome TEXT NOT NULL DEFAULT '',
            received_at TEXT NOT NULL
        );

        CREATE TABLE nt_questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            exam TEXT NOT NULL DEFAULT 'GENERAL'
                CHECK (exam IN ('JAMB', 'WAEC', 'NECO', 'POST_UTME', 'GENERAL')),
            subject TEXT NOT NULL,
            topic TEXT NOT NULL DEFAULT '',
            year INTEGER,
            stem TEXT NOT NULL,
            image_url TEXT NOT NULL DEFAULT '',
            options TEXT NOT NULL,
            answer TEXT NOT NULL CHECK (answer IN ('A', 'B', 'C', 'D', 'E')),
            explanation TEXT NOT NULL DEFAULT '',
            difficulty INTEGER NOT NULL DEFAULT 2,
            is_demo INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'published' CHECK (status IN ('draft', 'published', 'archived')),
            -- Provenance: 'original', 'licensed', 'authorised'. Past questions need a licence note.
            source TEXT NOT NULL DEFAULT 'original' CHECK (source IN ('original', 'licensed', 'authorised')),
            license_note TEXT NOT NULL DEFAULT '',
            seed_key TEXT UNIQUE,
            created_by TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX nt_questions_subject ON nt_questions(exam, subject, topic, status);

        CREATE TABLE nt_cbt_attempts (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            exam TEXT NOT NULL,
            mode TEXT NOT NULL CHECK (mode IN ('practice', 'exam')),
            status TEXT NOT NULL DEFAULT 'in_progress' CHECK (status IN ('in_progress', 'submitted')),
            subjects TEXT NOT NULL,
            topic TEXT NOT NULL DEFAULT '',
            year INTEGER,
            question_ids TEXT NOT NULL,
            -- {question_id: "A"} and [question_id, ...], saved as the student works.
            answers TEXT NOT NULL DEFAULT '{}',
            flags TEXT NOT NULL DEFAULT '[]',
            current_index INTEGER NOT NULL DEFAULT 0,
            duration_seconds INTEGER NOT NULL,
            started_at TEXT NOT NULL,
            deadline_at TEXT NOT NULL,
            submitted_at TEXT NOT NULL DEFAULT '',
            auto_submitted INTEGER NOT NULL DEFAULT 0,
            total INTEGER NOT NULL,
            correct INTEGER NOT NULL DEFAULT 0,
            score_percent REAL NOT NULL DEFAULT 0,
            scaled_score REAL NOT NULL DEFAULT 0,
            result TEXT NOT NULL DEFAULT '{}'
        );
        CREATE INDEX nt_cbt_user ON nt_cbt_attempts(user_id, started_at);

        CREATE TABLE nt_topic_progress (
            user_id TEXT NOT NULL,
            subject TEXT NOT NULL,
            topic TEXT NOT NULL,
            attempted INTEGER NOT NULL DEFAULT 0,
            correct INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL,
            PRIMARY KEY (user_id, subject, topic)
        );

        CREATE TABLE nt_saved_questions (
            user_id TEXT NOT NULL,
            question_id INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (user_id, question_id)
        );

        CREATE TABLE nt_lessons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject TEXT NOT NULL,
            topic TEXT NOT NULL DEFAULT '',
            title TEXT NOT NULL,
            body TEXT NOT NULL,
            exam TEXT NOT NULL DEFAULT 'GENERAL',
            is_demo INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'published' CHECK (status IN ('draft', 'published', 'archived')),
            seed_key TEXT UNIQUE,
            created_by TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE nt_lesson_views (
            user_id TEXT NOT NULL,
            lesson_id INTEGER NOT NULL,
            viewed_at TEXT NOT NULL,
            PRIMARY KEY (user_id, lesson_id)
        );

        -- Changing exam information (dates, fees, cut-offs) editable by admins.
        CREATE TABLE nt_exam_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            exam TEXT NOT NULL,
            title TEXT NOT NULL,
            starts_on TEXT NOT NULL DEFAULT '',
            ends_on TEXT NOT NULL DEFAULT '',
            details TEXT NOT NULL DEFAULT '',
            source_url TEXT NOT NULL DEFAULT '',
            confirmed INTEGER NOT NULL DEFAULT 0,
            seed_key TEXT UNIQUE,
            updated_by TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL
        );

        CREATE TABLE nt_activity (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            summary TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE INDEX nt_activity_user ON nt_activity(user_id, created_at);

        CREATE TABLE nt_audit (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor_id TEXT NOT NULL,
            actor_name TEXT NOT NULL,
            action TEXT NOT NULL,
            target_user_id TEXT NOT NULL DEFAULT '',
            reason TEXT NOT NULL DEFAULT '',
            details TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL
        );
        CREATE INDEX nt_audit_target ON nt_audit(target_user_id, created_at);
        """,
    ),
]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def db_path() -> Path:
    override = os.environ.get("NAIJATUTOR_DB_PATH", "").strip()
    if override:
        return Path(override)
    from deeptutor.multi_user import paths

    return paths.SYSTEM_ROOT / "naijatutor" / "naijatutor.db"


def _open(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 30000")
    try:
        conn.execute("PRAGMA journal_mode = WAL")
    except sqlite3.DatabaseError:
        pass
    return conn


def migrate(path: Path | None = None) -> list[str]:
    """Apply pending migrations; return the names applied."""
    target = path or db_path()
    applied: list[str] = []
    with _LOCK:
        conn = _open(target)
        try:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS nt_schema_migrations ("
                "name TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
            )
            done = {row["name"] for row in conn.execute("SELECT name FROM nt_schema_migrations")}
            for name, sql in MIGRATIONS:
                if name in done:
                    continue
                conn.execute("BEGIN IMMEDIATE")
                try:
                    for statement in _split_sql(sql):
                        conn.execute(statement)
                    conn.execute(
                        "INSERT INTO nt_schema_migrations(name, applied_at) VALUES (?, ?)",
                        (name, utc_now()),
                    )
                    conn.execute("COMMIT")
                except Exception:
                    conn.execute("ROLLBACK")
                    raise
                applied.append(name)
        finally:
            conn.close()
        _MIGRATED.add(str(target))
    return applied


def _split_sql(sql: str) -> list[str]:
    lines = [line for line in sql.splitlines() if not line.strip().startswith("--")]
    return [part.strip() for part in "\n".join(lines).split(";") if part.strip()]


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Yield a connection to the migrated database (autocommit mode)."""
    target = db_path()
    if str(target) not in _MIGRATED or not target.exists():
        _MIGRATED.discard(str(target))
        migrate(target)
        from .seed import seed_defaults

        seed_defaults()
    conn = _open(target)
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    """Yield a connection inside ``BEGIN IMMEDIATE`` … ``COMMIT``."""
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        conn.execute("COMMIT")


def _main(argv: list[str]) -> int:
    if not argv or argv[0] not in {"migrate", "status"}:
        print("usage: python -m deeptutor.naijatutor.db migrate|status")
        return 2
    if argv[0] == "migrate":
        names = migrate()
        from .seed import seed_defaults

        seed_defaults()
        print(f"Database: {db_path()}")
        print("Applied: " + (", ".join(names) if names else "nothing (up to date)"))
        return 0
    conn = _open(db_path())
    try:
        rows = conn.execute("SELECT name, applied_at FROM nt_schema_migrations").fetchall()
    except sqlite3.OperationalError:
        rows = []
    finally:
        conn.close()
    known = {r["name"] for r in rows}
    print(f"Database: {db_path()}")
    for name, _ in MIGRATIONS:
        print(f"  [{'x' if name in known else ' '}] {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv[1:]))
