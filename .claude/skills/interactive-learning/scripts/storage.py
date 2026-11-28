"""Persist the material library and session-scoped progress in SQLite."""

from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import secrets
import sqlite3

from material import InputError

SCHEMA_VERSION = 1

# Version zero was used both by the original runtime and by newly created files.
LEGACY_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS material_versions (
        id INTEGER PRIMARY KEY,
        document TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS sessions (
        id TEXT PRIMARY KEY,
        material_version_id INTEGER NOT NULL REFERENCES material_versions (id)
    )""",
    """CREATE TABLE IF NOT EXISTS answers (
        session_id TEXT NOT NULL REFERENCES sessions (id),
        question_id TEXT NOT NULL,
        choice_id TEXT NOT NULL,
        correct INTEGER NOT NULL CHECK (correct IN (0, 1)),
        PRIMARY KEY (session_id, question_id)
    )""",
    """CREATE TABLE IF NOT EXISTS readings (
        session_id TEXT NOT NULL REFERENCES sessions (id),
        reading_id TEXT NOT NULL,
        PRIMARY KEY (session_id, reading_id)
    )""",
)

LIBRARY_MIGRATION = (
    "ALTER TABLE material_versions ADD COLUMN registered_at TEXT",
    "ALTER TABLE material_versions ADD COLUMN last_used_at TEXT",
    "ALTER TABLE material_versions ADD COLUMN saved_at TEXT",
    "ALTER TABLE material_versions ADD COLUMN trashed_at TEXT",
    "ALTER TABLE sessions ADD COLUMN started_at TEXT",
    "ALTER TABLE sessions ADD COLUMN trashed_at TEXT",
    "ALTER TABLE answers ADD COLUMN answered_at TEXT",
    "ALTER TABLE readings ADD COLUMN completed_at TEXT",
    "CREATE INDEX sessions_by_material ON sessions (material_version_id)",
    # Keep the high-water mark even after the highest material ID is deleted.
    "CREATE TABLE material_id_sequence (last_id INTEGER NOT NULL)",
    "INSERT INTO material_id_sequence SELECT COALESCE(MAX(id), 0) FROM material_versions",
)

ATTEMPTS = """
    SELECT s.id, s.started_at,
           (SELECT COUNT(*) FROM answers WHERE session_id = s.id) AS answered_count,
           (SELECT COUNT(*) FROM readings WHERE session_id = s.id) AS completed_reading_count,
           (SELECT MAX(answered_at) FROM answers WHERE session_id = s.id) AS last_answered_at,
           (SELECT MAX(completed_at) FROM readings WHERE session_id = s.id) AS last_read_at,
           EXISTS (SELECT 1 FROM answers WHERE session_id = s.id AND answered_at IS NULL)
               AS has_undated_answers
    FROM sessions AS s
    WHERE s.material_version_id = ? AND s.trashed_at IS NULL
    ORDER BY s.started_at DESC, s.rowid DESC
"""


class NotFound(LookupError):
    pass


class Conflict(ValueError):
    """The requested change requires a current selection or confirmation."""


def utc_timestamp(moment):
    return moment.astimezone(timezone.utc).isoformat(timespec="microseconds")


def now_utc():
    return utc_timestamp(datetime.now(timezone.utc))


def latest(*timestamps):
    return max((value for value in timestamps if value is not None), default=None)


def learning_status(completed, total):
    if completed == total:
        return "completed"
    return "in_progress" if completed else "not_started"


class Store:
    def __init__(self, directory: Path):
        self.path = directory / "learning.sqlite3"

    @contextmanager
    def transaction(self, *, write=False):
        db = sqlite3.connect(self.path, isolation_level=None, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
        finally:
            db.close()

    def initialize(self):
        with self.transaction(write=True) as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == SCHEMA_VERSION:
                return
            if version != 0:
                raise RuntimeError(f"Unsupported learning database version: {version}")
            for statement in (*LEGACY_SCHEMA, *LIBRARY_MIGRATION):
                db.execute(statement)
            db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def check_session(self, session_id, *, touch=False):
        with self.transaction(write=touch) as db:
            row = self.session_row(db, session_id)
            if touch:
                self.touch_material(db, row["material_version_id"], now_utc())

    def register(self, material):
        with self.transaction(write=True) as db:
            timestamp = now_utc()
            db.execute("UPDATE material_id_sequence SET last_id = last_id + 1")
            version = db.execute("SELECT last_id FROM material_id_sequence").fetchone()[0]
            db.execute(
                """INSERT INTO material_versions (id, document, registered_at) VALUES (?, ?, ?)""",
                (version, json.dumps(material, ensure_ascii=False), timestamp),
            )
            return self.new_session(db, version, timestamp)

    def retry(self, session_id):
        with self.transaction(write=True) as db:
            row = self.session_row(db, session_id)
            return self.new_session(db, row["material_version_id"], now_utc())

    def start_attempt(self, material_id, *, resume=False):
        with self.transaction(write=True) as db:
            row = self.material_row(db, material_id)
            timestamp = now_utc()
            if resume:
                material = json.loads(row["document"])
                attempts = self.attempts(db, material_id, len(material["blocks"]))
                session_id = self.continuation(attempts)
                if session_id is not None:
                    self.touch_material(db, material_id, timestamp)
                    return session_id
            return self.new_session(db, material_id, timestamp)

    @staticmethod
    def touch_material(db, version, timestamp):
        db.execute(
            "UPDATE material_versions SET last_used_at = ? WHERE id = ?", (timestamp, version)
        )

    @staticmethod
    def new_session(db, version, timestamp):
        session_id = secrets.token_urlsafe(32)
        db.execute(
            "INSERT INTO sessions (id, material_version_id, started_at) VALUES (?, ?, ?)",
            (session_id, version, timestamp),
        )
        Store.touch_material(db, version, timestamp)
        return session_id

    @staticmethod
    def material_row(db, version, *, include_trash=False):
        row = db.execute("SELECT * FROM material_versions WHERE id = ?", (version,)).fetchone()
        if row is None or (not include_trash and row["trashed_at"] is not None):
            raise NotFound("Unknown material")
        return row

    @staticmethod
    def session_row(db, session_id, *, include_trash=False):
        row = db.execute(
            """SELECT s.*, m.document, m.trashed_at AS material_trashed_at FROM sessions AS s
               JOIN material_versions AS m ON m.id = s.material_version_id
               WHERE s.id = ?""",
            (session_id,),
        ).fetchone()
        if row is None or (
            not include_trash
            and (row["trashed_at"] is not None or row["material_trashed_at"] is not None)
        ):
            raise NotFound("Unknown session")
        return row

    @staticmethod
    def load(db, session_id):
        row = Store.session_row(db, session_id)
        return row["material_version_id"], json.loads(row["document"])

    @staticmethod
    def attempts(db, material_id, block_count):
        attempts = []
        for row in db.execute(ATTEMPTS, (material_id,)):
            completed = row["answered_count"] + row["completed_reading_count"]
            attempts.append(
                {
                    "session_id": row["id"],
                    "material_version_id": material_id,
                    "status": learning_status(completed, block_count),
                    "block_count": block_count,
                    "answered_count": row["answered_count"],
                    "completed_reading_count": row["completed_reading_count"],
                    "started_at": row["started_at"],
                    "last_answered_at": row["last_answered_at"],
                    "last_studied_at": latest(row["last_answered_at"], row["last_read_at"]),
                    "has_undated_answers": bool(row["has_undated_answers"]),
                }
            )
        return attempts

    @staticmethod
    def continuation(attempts):
        for status in ("in_progress", "not_started"):
            for attempt in attempts:
                if attempt["status"] == status:
                    return attempt["session_id"]
        return None

    def list_attempts(self, material_id, *, last_answered_since=None):
        cutoff = self.answer_cutoff(last_answered_since)
        with self.transaction() as db:
            row = self.material_row(db, material_id)
            block_count = len(json.loads(row["document"])["blocks"])
            return [
                attempt
                for attempt in self.attempts(db, material_id, block_count)
                if self.matches_answer_cutoff(attempt, cutoff)
            ]

    @staticmethod
    def answer_cutoff(moment):
        if moment is None:
            return None
        if moment.utcoffset() is None:
            raise InputError("$.last_answered_since", "Expected a timestamp with a time zone")
        return utc_timestamp(moment)

    @staticmethod
    def matches_answer_cutoff(item, cutoff):
        answered_at = item["last_answered_at"]
        return (
            cutoff is None
            or item["has_undated_answers"]
            or (answered_at is not None and answered_at >= cutoff)
        )

    def search_materials(
        self,
        *,
        title="",
        kind=None,
        status=None,
        studied_from=None,
        studied_through=None,
        display_timezone=timezone.utc,
        last_answered_since=None,
    ):
        """Search active materials by title, block type, status, local dates, and answer time."""
        cutoff = self.answer_cutoff(last_answered_since)
        title = title.strip().casefold()
        results = []
        with self.transaction() as db:
            for row in db.execute("SELECT * FROM material_versions WHERE trashed_at IS NULL"):
                material = json.loads(row["document"])
                if title not in material["title"].casefold():
                    continue
                kinds = sorted({block["type"] for block in material["blocks"]})
                if kind is not None and kind not in kinds:
                    continue
                attempts = self.attempts(db, row["id"], len(material["blocks"]))
                statuses = {attempt["status"] for attempt in attempts}
                current = next(
                    (value for value in ("in_progress", "completed") if value in statuses),
                    "not_started",
                )
                if status is not None and status != current:
                    continue
                studied_at = latest(*(attempt["last_studied_at"] for attempt in attempts))
                if studied_from is not None or studied_through is not None:
                    if studied_at is None:
                        continue
                    day = datetime.fromisoformat(studied_at).astimezone(display_timezone).date()
                    if (studied_from is not None and day < studied_from) or (
                        studied_through is not None and day > studied_through
                    ):
                        continue
                result = {
                    "material_version_id": row["id"],
                    "title": material["title"],
                    "kinds": kinds,
                    "status": current,
                    "registered_at": row["registered_at"],
                    "last_used_at": row["last_used_at"],
                    "saved_at": row["saved_at"],
                    "last_studied_at": studied_at,
                    "last_answered_at": latest(
                        *(attempt["last_answered_at"] for attempt in attempts)
                    ),
                    "has_undated_answers": any(
                        attempt["has_undated_answers"] for attempt in attempts
                    ),
                    "attempt_count": len(attempts),
                    "continue_session_id": self.continuation(attempts),
                }
                if self.matches_answer_cutoff(result, cutoff):
                    results.append(result)
        sort_field = "last_answered_at" if cutoff is not None else "last_studied_at"
        return sorted(
            results,
            key=lambda item: (item[sort_field] or "", item["material_version_id"]),
            reverse=True,
        )

    def set_saved(self, material_id, saved):
        with self.transaction(write=True) as db:
            row = self.material_row(db, material_id)
            saved_at = (row["saved_at"] or now_utc()) if saved else None
            db.execute(
                "UPDATE material_versions SET saved_at = ? WHERE id = ?", (saved_at, material_id)
            )
            return saved_at

    def list_trash(self):
        """Return trashed materials and individually trashed attempts of active materials."""
        with self.transaction() as db:
            materials = [
                {
                    "material_version_id": row["id"],
                    "title": json.loads(row["document"])["title"],
                    "trashed_at": row["trashed_at"],
                    "attempt_count": row["attempt_count"],
                }
                for row in db.execute("""
                    SELECT m.*, (SELECT COUNT(*) FROM sessions WHERE material_version_id = m.id)
                        AS attempt_count
                    FROM material_versions AS m WHERE m.trashed_at IS NOT NULL
                    ORDER BY m.trashed_at DESC, m.id DESC
                """)
            ]
            attempts = [
                {
                    "session_id": row["id"],
                    "material_version_id": row["material_version_id"],
                    "title": json.loads(row["document"])["title"],
                    "started_at": row["started_at"],
                    "trashed_at": row["trashed_at"],
                }
                for row in db.execute("""
                    SELECT s.*, m.document FROM sessions AS s
                    JOIN material_versions AS m ON m.id = s.material_version_id
                    WHERE s.trashed_at IS NOT NULL AND m.trashed_at IS NULL
                    ORDER BY s.trashed_at DESC, s.rowid DESC
                """)
            ]
        return {"materials": materials, "attempts": attempts}

    @staticmethod
    def selection(material_ids, session_ids):
        material_ids, session_ids = tuple(material_ids), tuple(session_ids)
        if any(type(value) is not int or not 0 < value < 2**63 for value in material_ids):
            raise InputError("$.material_ids", "Expected positive material IDs")
        if any(not isinstance(value, str) or not value for value in session_ids):
            raise InputError("$.session_ids", "Expected session IDs")
        material_ids, session_ids = sorted(set(material_ids)), sorted(set(session_ids))
        if not material_ids and not session_ids:
            raise InputError("$", "Select at least one material or session")
        return material_ids, session_ids

    def move_to_trash(self, *, material_ids=(), session_ids=()):
        self.set_trash(material_ids, session_ids, trashed=True)

    def restore(self, *, material_ids=(), session_ids=()):
        self.set_trash(material_ids, session_ids, trashed=False)

    def set_trash(self, material_ids, session_ids, *, trashed):
        material_ids, session_ids = self.selection(material_ids, session_ids)
        with self.transaction(write=True) as db:
            timestamp = now_utc() if trashed else None
            for material_id in material_ids:
                row = self.material_row(db, material_id, include_trash=True)
                trashed_at = (row["trashed_at"] or timestamp) if trashed else None
                db.execute(
                    "UPDATE material_versions SET trashed_at = ? WHERE id = ?",
                    (trashed_at, material_id),
                )
            for session_id in session_ids:
                row = self.session_row(db, session_id, include_trash=True)
                trashed_at = (row["trashed_at"] or timestamp) if trashed else None
                db.execute(
                    "UPDATE sessions SET trashed_at = ? WHERE id = ?", (trashed_at, session_id)
                )

    def deletion_preview(self, *, material_ids=(), session_ids=()):
        material_ids, session_ids = self.selection(material_ids, session_ids)
        with self.transaction() as db:
            preview, _ = self.deletion_plan(db, material_ids, session_ids)
        return preview

    def deletion_plan(self, db, material_ids, session_ids):
        materials = {}
        attempts = {}
        markers = []
        for material_id in material_ids:
            row = self.material_row(db, material_id, include_trash=True)
            if row["trashed_at"] is None:
                raise Conflict("Only trashed materials can be permanently deleted")
            markers.append((material_id, row["trashed_at"]))
            materials[material_id] = (json.loads(row["document"])["title"], True)
            attempts[material_id] = {
                attempt["id"]: attempt["trashed_at"]
                for attempt in db.execute(
                    "SELECT id, trashed_at FROM sessions WHERE material_version_id = ?",
                    (material_id,),
                )
            }
        standalone_ids = []
        for session_id in session_ids:
            row = self.session_row(db, session_id, include_trash=True)
            material_id = row["material_version_id"]
            if material_id in material_ids:
                continue
            if row["trashed_at"] is None and row["material_trashed_at"] is None:
                raise Conflict("Only trashed sessions can be permanently deleted")
            standalone_ids.append(session_id)
            materials[material_id] = (json.loads(row["document"])["title"], False)
            attempts.setdefault(material_id, {})[session_id] = row["trashed_at"]
            markers.append((session_id, row["material_trashed_at"]))
        affected = [
            {
                "material_version_id": material_id,
                "title": title,
                "delete_material": delete_material,
                "attempt_count": len(attempts[material_id]),
            }
            for material_id, (title, delete_material) in sorted(materials.items())
        ]
        targets = sorted(
            (session_id, trashed_at)
            for sessions in attempts.values()
            for session_id, trashed_at in sessions.items()
        )
        token = sha256(json.dumps([markers, targets]).encode()).hexdigest()
        return {
            "material_ids": material_ids,
            "session_ids": standalone_ids,
            "materials": affected,
            "attempt_count": len(targets),
            "token": token,
        }, [session_id for session_id, _ in targets]

    def delete_permanently(self, confirmation):
        material_ids, session_ids = self.selection(
            confirmation["material_ids"], confirmation["session_ids"]
        )
        with self.transaction(write=True) as db:
            try:
                preview, attempts = self.deletion_plan(db, material_ids, session_ids)
            except (NotFound, Conflict) as error:
                raise Conflict("Trash selection changed. Request a new deletion preview") from error
            if preview != confirmation:
                raise Conflict("Trash selection changed. Request a new deletion preview")
            session_keys = [(session_id,) for session_id in attempts]
            db.executemany("DELETE FROM answers WHERE session_id = ?", session_keys)
            db.executemany("DELETE FROM readings WHERE session_id = ?", session_keys)
            db.executemany("DELETE FROM sessions WHERE id = ?", session_keys)
            db.executemany(
                "DELETE FROM material_versions WHERE id = ?", ((value,) for value in material_ids)
            )
            return preview

    @staticmethod
    def block(material, block_id, kind):
        for block in material["blocks"]:
            if block["id"] == block_id and block["type"] == kind:
                return block
        raise NotFound(f"Unknown {kind} block")

    @staticmethod
    def answer_result(row):
        return {
            "question_id": row["question_id"],
            "choice_id": row["choice_id"],
            "correct": bool(row["correct"]),
        }

    def submit_answer(self, session_id, question_id, choice_id):
        with self.transaction(write=True) as db:
            version, material = self.load(db, session_id)
            question = self.block(material, question_id, "quiz")
            row = db.execute(
                "SELECT * FROM answers WHERE session_id = ? AND question_id = ?",
                (session_id, question_id),
            ).fetchone()
            if row is None:
                if not any(choice["id"] == choice_id for choice in question["choices"]):
                    raise InputError("$.choice_id", "Unknown choice ID")
                correct = choice_id == question["correct_choice_id"]
                timestamp = now_utc()
                db.execute(
                    """INSERT INTO answers (session_id, question_id, choice_id, correct, answered_at)
                       VALUES (?, ?, ?, ?, ?)""",
                    (session_id, question_id, choice_id, correct, timestamp),
                )
                self.touch_material(db, version, timestamp)
                row = {"question_id": question_id, "choice_id": choice_id, "correct": correct}
            return {**self.answer_result(row), "explanation": question["explanation"]}

    def finish_reading(self, session_id, reading_id):
        with self.transaction(write=True) as db:
            version, material = self.load(db, session_id)
            self.block(material, reading_id, "reading")
            timestamp = now_utc()
            inserted = db.execute(
                """INSERT INTO readings (session_id, reading_id, completed_at) VALUES (?, ?, ?)
                   ON CONFLICT (session_id, reading_id) DO NOTHING""",
                (session_id, reading_id, timestamp),
            )
            if inserted.rowcount:
                self.touch_material(db, version, timestamp)
        return {"reading_id": reading_id, "completed": True}

    def result(self, session_id, question_id=None, *, for_browser=False):
        with self.transaction() as db:
            version, material = self.load(db, session_id)
            if question_id is not None:
                answer = db.execute(
                    "SELECT * FROM answers WHERE session_id = ? AND question_id = ?",
                    (session_id, question_id),
                ).fetchone()
                if answer is None:
                    raise NotFound("No submitted answer for this question")
                question = self.block(material, question_id, "quiz")
                return {
                    "session_id": session_id,
                    "material_version_id": version,
                    **self.answer_result(answer),
                    "question": question["question"],
                    "choices": question["choices"],
                    "correct_choice_id": question["correct_choice_id"],
                    "explanation": question["explanation"],
                }
            answers = {
                row["question_id"]: self.answer_result(row)
                for row in db.execute("SELECT * FROM answers WHERE session_id = ?", (session_id,))
            }
            readings = {
                row["reading_id"]
                for row in db.execute(
                    "SELECT reading_id FROM readings WHERE session_id = ?", (session_id,)
                )
            }
        return self.summary(session_id, version, material, answers, readings, for_browser)

    @staticmethod
    def summary(session_id, version, material, answers, readings, for_browser):
        result = {
            "session_id": session_id,
            "material_version_id": version,
            "status": learning_status(len(answers) + len(readings), len(material["blocks"])),
            "answers": [],
            "completed_reading_ids": [],
        }
        if for_browser:
            result["material"] = {**material, "blocks": []}

        for block in material["blocks"]:
            block_id = block["id"]
            if block_id in readings:
                result["completed_reading_ids"].append(block_id)
            if block_id in answers:
                answer = answers[block_id]
                if for_browser:
                    answer = {**answer, "explanation": block["explanation"]}
                result["answers"].append(answer)
            if for_browser:
                public_block = {
                    key: value
                    for key, value in block.items()
                    if key not in ("correct_choice_id", "explanation")
                }
                result["material"]["blocks"].append(public_block)

        return result
