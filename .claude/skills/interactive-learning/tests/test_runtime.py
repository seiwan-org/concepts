"""Integration tests for the installed runtime's CLI, HTTP API, and SQLite state."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
import errno
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import signal
import socket
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch
from urllib.parse import urlencode, urljoin, urlsplit

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
SCRIPT = SCRIPTS / "learning.py"
sys.path.insert(0, str(SCRIPTS))
from learning import Handler, Server, default_directory, file_lock
from storage import Conflict, LIBRARY_MIGRATION, NotFound, SCHEMA_VERSION, Store

MATERIAL = {
    "schema_version": 1,
    "title": "SQL の JOIN",
    "blocks": [
        {
            "id": "intro",
            "type": "reading",
            "heading": "はじめに",
            "paragraphs": [[{"text": "JOIN", "term_id": "join"}]],
            "terms": [{"id": "join", "definition": "テーブルを結合する。"}],
        },
        {
            "id": "q1",
            "type": "quiz",
            "question": "一致した行だけを返すのは？",
            "choices": [{"id": "inner", "text": "INNER JOIN"}, {"id": "left", "text": "LEFT JOIN"}],
            "correct_choice_id": "inner",
            "explanation": "INNER JOIN は一致した行だけを返します。",
            "reading_id": "intro",
        },
    ],
}


def request(url, *, method="GET", body=None, origin=None, headers=None, include_headers=False):
    address = urlsplit(url)
    headers = dict(headers or {})
    if origin is not None:
        headers["Origin"] = origin
    if body is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(body)
    connection = http.client.HTTPConnection(address.hostname, address.port, timeout=3)
    try:
        path = f"{address.path}?{address.query}" if address.query else address.path
        connection.request(method, path, body, headers)
        response = connection.getresponse()
        data = response.read()
        if response.headers.get_content_type() == "application/json":
            data = json.loads(data)
        if include_headers:
            return response.status, data, response.headers
        return response.status, data
    finally:
        connection.close()


LEGACY_SESSION = "_" + "a" * 42
OLD_RETRY = "-" + "b" * 42
OLD_COPY = "c" * 43
LEGACY_DOCUMENT = json.dumps(MATERIAL, ensure_ascii=False, indent=2)


def create_legacy_database(path):
    with closing(sqlite3.connect(path)) as db, db:
        # Reproduce the original on-disk format independently of the migration.
        db.executescript("""
            CREATE TABLE material_versions (id INTEGER PRIMARY KEY, document TEXT NOT NULL);
            CREATE TABLE sessions (
                id TEXT PRIMARY KEY,
                material_version_id INTEGER NOT NULL REFERENCES material_versions (id)
            );
            CREATE TABLE answers (
                session_id TEXT NOT NULL REFERENCES sessions (id),
                question_id TEXT NOT NULL, choice_id TEXT NOT NULL,
                correct INTEGER NOT NULL CHECK (correct IN (0, 1)),
                PRIMARY KEY (session_id, question_id)
            );
            CREATE TABLE readings (
                session_id TEXT NOT NULL REFERENCES sessions (id),
                reading_id TEXT NOT NULL,
                PRIMARY KEY (session_id, reading_id)
            );
        """)
        db.executemany(
            "INSERT INTO material_versions VALUES (?, ?)",
            ((4, LEGACY_DOCUMENT), (9, LEGACY_DOCUMENT)),
        )
        db.executemany(
            "INSERT INTO sessions VALUES (?, ?)",
            ((LEGACY_SESSION, 4), (OLD_RETRY, 4), (OLD_COPY, 9)),
        )
        db.executemany(
            "INSERT INTO answers VALUES (?, 'q1', 'left', 0)", ((LEGACY_SESSION,), (OLD_RETRY,))
        )
        db.execute("INSERT INTO readings VALUES (?, 'intro')", (LEGACY_SESSION,))


class LibraryStorageTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = Store(Path(directory.name))

    def test_migration_rolls_back_then_serializes_concurrent_initializers(self):
        create_legacy_database(self.store.path)
        with patch("storage.LIBRARY_MIGRATION", (*LIBRARY_MIGRATION, "INVALID SQL")):
            with self.assertRaises(sqlite3.OperationalError):
                self.store.initialize()
        with self.store.transaction() as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 0)
            columns = db.execute("PRAGMA table_info(answers)")
            self.assertEqual(
                [row["name"] for row in columns],
                ["session_id", "question_id", "choice_id", "correct"],
            )
            self.assertIsNone(
                db.execute(
                    "SELECT name FROM sqlite_master WHERE name = 'material_id_sequence'"
                ).fetchone()
            )

        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda _: self.store.initialize(), range(8)))
        self.store.initialize()
        with self.store.transaction() as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
            self.assertEqual(
                [
                    tuple(row)
                    for row in db.execute("SELECT id, document FROM material_versions ORDER BY id")
                ],
                [(4, LEGACY_DOCUMENT), (9, LEGACY_DOCUMENT)],
            )
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            for table, count in (("sessions", 3), ("answers", 2), ("readings", 1)):
                self.assertEqual(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], count)

        materials = self.store.search_materials(title="join")
        self.assertEqual({row["material_version_id"] for row in materials}, {4, 9})
        legacy = next(row for row in materials if row["material_version_id"] == 4)
        self.assertEqual(legacy["status"], "in_progress")
        self.assertEqual(legacy["continue_session_id"], OLD_RETRY)
        for field in ("registered_at", "last_used_at", "last_answered_at", "last_studied_at"):
            self.assertIsNone(legacy[field])

        # A replay of an old result preserves its unknown timestamp.
        self.assertFalse(self.store.submit_answer(LEGACY_SESSION, "q1", "inner")["correct"])
        self.store.finish_reading(LEGACY_SESSION, "intro")
        cutoff = datetime(2026, 11, 26, tzinfo=timezone.utc)
        attempts = self.store.list_attempts(4, last_answered_since=cutoff)
        self.assertEqual({row["session_id"] for row in attempts}, {LEGACY_SESSION, OLD_RETRY})
        self.assertEqual({row["status"] for row in attempts}, {"in_progress", "completed"})
        for row in attempts:
            self.assertIsNone(row["started_at"])
            self.assertIsNone(row["last_studied_at"])
            self.assertIsNone(row["last_answered_at"])
        self.assertEqual(self.store.search_materials(last_answered_since=cutoff), [legacy])

    def test_dates_search_progress_and_resume(self):
        self.store.initialize()
        t1 = "2026-11-26T14:00:00.000000+00:00"
        t2 = "2026-11-26T14:30:00.000000+00:00"
        t3 = "2026-11-26T15:30:00.000000+00:00"
        t4 = "2026-11-27T00:00:00.000000+00:00"
        t5 = "2026-11-27T01:00:00.000000+00:00"
        t6 = "2026-11-27T02:00:00.000000+00:00"
        with patch("storage.now_utc", return_value=t1):
            original = self.store.register(MATERIAL)
        material_id = self.store.result(original)["material_version_id"]

        with patch("storage.now_utc", return_value=t2):
            self.store.submit_answer(original, "q1", "left")
        with patch("storage.now_utc", return_value=t3):
            self.store.finish_reading(original, "intro")
        with patch("storage.now_utc", return_value=t4):
            self.store.submit_answer(original, "q1", "inner")
            self.store.finish_reading(original, "intro")

        (result,) = self.store.search_materials(kind="reading", status="completed")
        self.assertEqual(result["kinds"], ["quiz", "reading"])
        self.assertEqual(result["registered_at"], t1)
        self.assertEqual(result["last_used_at"], t3)
        self.assertEqual(result["last_answered_at"], t2)
        self.assertEqual(result["last_studied_at"], t3)
        self.assertIsNone(result["continue_session_id"])
        day = date(2026, 11, 27)
        japan = timezone(timedelta(hours=9))
        self.assertEqual(self.store.search_materials(studied_from=day), [])
        self.assertEqual(
            self.store.search_materials(
                title=" JOIN ",
                kind="quiz",
                studied_from=day,
                studied_through=day,
                display_timezone=japan,
            ),
            [result],
        )
        self.assertEqual(
            self.store.search_materials(last_answered_since=datetime.fromisoformat(t3)), []
        )
        self.assertEqual(
            self.store.search_materials(last_answered_since=datetime.fromisoformat(t2)), [result]
        )

        with patch("storage.now_utc", return_value=t4):
            with ThreadPoolExecutor(max_workers=3) as pool:
                sessions = list(
                    pool.map(lambda _: self.store.start_attempt(material_id, resume=True), range(3))
                )
        newer = sessions[0]
        self.assertEqual(sessions, [newer] * 3)
        self.assertNotEqual(newer, original)
        self.assertEqual(
            self.store.search_materials(status="completed")[0]["continue_session_id"], newer
        )
        with patch("storage.now_utc", return_value=t5):
            self.store.submit_answer(newer, "q1", "inner")
        with patch("storage.now_utc", return_value=t6):
            newest = self.store.start_attempt(material_id)
        (listing,) = self.store.search_materials(status="in_progress")
        self.assertEqual(listing["continue_session_id"], newer)
        self.assertEqual(self.store.start_attempt(material_id, resume=True), newer)
        self.assertEqual(self.store.list_attempts(material_id)[0]["session_id"], newest)
        self.store.move_to_trash(session_ids=[newer])
        (listing,) = self.store.search_materials(status="completed")
        self.assertEqual(listing["last_studied_at"], t3)
        self.assertEqual(listing["continue_session_id"], newest)

    def test_trash_restore_and_confirm_permanent_deletion(self):
        self.store.initialize()
        original = self.store.register(MATERIAL)
        material_id = self.store.result(original)["material_version_id"]
        individual = self.store.retry(original)
        second = self.store.register(MATERIAL)
        second_material_id = self.store.result(second)["material_version_id"]
        self.store.submit_answer(original, "q1", "inner")
        self.store.finish_reading(original, "intro")
        self.store.submit_answer(individual, "q1", "left")
        self.store.finish_reading(individual, "intro")

        saved_at = self.store.set_saved(material_id, True)
        self.assertIsNotNone(saved_at)
        self.assertEqual(self.store.set_saved(material_id, True), saved_at)
        self.assertIsNone(self.store.set_saved(second_material_id, False))
        with self.assertRaises(NotFound):
            self.store.move_to_trash(material_ids=[material_id], session_ids=["missing"])
        self.assertEqual(len(self.store.search_materials()), 2)
        with self.assertRaises(Conflict):
            self.store.deletion_preview(session_ids=[original])

        self.store.move_to_trash(session_ids=[individual])
        self.store.move_to_trash(material_ids=[material_id, second_material_id])
        self.assertEqual(self.store.search_materials(), [])
        self.assertEqual(self.store.list_trash()["attempts"], [])
        self.assertEqual(
            {row["attempt_count"] for row in self.store.list_trash()["materials"]}, {1, 2}
        )
        for action in (
            lambda: self.store.check_session(original, touch=True),
            lambda: self.store.result(original),
            lambda: self.store.submit_answer(original, "q1", "left"),
            lambda: self.store.finish_reading(original, "intro"),
            lambda: self.store.retry(original),
            lambda: self.store.start_attempt(material_id),
        ):
            with self.assertRaises(NotFound):
                action()

        preview = self.store.deletion_preview(material_ids=[material_id], session_ids=[individual])
        self.assertEqual(preview["attempt_count"], 2)
        self.assertEqual(preview["session_ids"], [])
        self.assertEqual(preview["materials"][0]["title"], MATERIAL["title"])
        self.store.restore(material_ids=[material_id, second_material_id])
        with self.assertRaises(Conflict):
            self.store.delete_permanently(preview)
        self.assertEqual(self.store.search_materials(status="completed")[0]["saved_at"], saved_at)
        self.assertEqual(
            [row["session_id"] for row in self.store.list_attempts(material_id)], [original]
        )
        self.assertEqual(self.store.list_trash()["attempts"][0]["session_id"], individual)
        with self.assertRaises(NotFound):
            self.store.finish_reading(individual, "intro")

        session_preview = self.store.deletion_preview(session_ids=[individual, individual])
        self.assertEqual(session_preview["attempt_count"], 1)
        self.store.delete_permanently(session_preview)
        self.assertEqual(self.store.result(original)["status"], "completed")
        self.assertEqual(self.store.result(second)["status"], "not_started")
        self.assertIsNone(self.store.set_saved(material_id, False))

        self.store.move_to_trash(material_ids=[material_id, second_material_id])
        stale_preview = self.store.deletion_preview(material_ids=[material_id, second_material_id])
        self.store.delete_permanently(self.store.deletion_preview(session_ids=[second]))
        with self.assertRaises(Conflict):
            self.store.delete_permanently(stale_preview)
        whole_preview = self.store.deletion_preview(material_ids=[material_id, second_material_id])
        self.assertEqual(whole_preview["attempt_count"], 1)
        self.store.delete_permanently(json.loads(json.dumps(whole_preview)))
        with self.store.transaction() as db:
            for table in ("material_versions", "sessions", "answers", "readings"):
                self.assertEqual(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
        replacement = self.store.register(MATERIAL)
        self.assertGreater(
            self.store.result(replacement)["material_version_id"], second_material_id
        )
        self.assertEqual(self.store.result(replacement)["status"], "not_started")
        with self.assertRaises(Conflict):
            self.store.delete_permanently(whole_preview)


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix="interactive learning ")
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.addCleanup(self.cli, "stop")

    def cli(self, *args, data=None, status=0):
        raw = json.dumps(data, ensure_ascii=False).encode() if data is not None else None
        process = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), "--data-dir", str(self.directory), *args],
            input=raw,
            capture_output=True,
            timeout=12,
        )
        log = self.directory / "server.log"
        diagnostic = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
        self.assertEqual(process.returncode, status, (process.stdout, process.stderr, diagnostic))
        return json.loads(process.stdout)

    def register(self, material=MATERIAL):
        session = self.cli("register", "-", data=material)
        return session["session_id"], session["url"], session["url"].split("/sessions/")[0]

    def test_default_directory_preserves_existing_library(self):
        with patch("learning.Path.home", return_value=self.directory):
            default = self.directory / ".interactive-learning"
            self.assertEqual(default_directory(), default)
            legacy = self.directory / "Library" / "Application Support" / "interactive-learning"
            legacy.mkdir(parents=True)
            create_legacy_database(Store(legacy).path)
            self.assertEqual(default_directory(), legacy)
            default.mkdir()
            Store(default).initialize()
            self.assertEqual(default_directory(), default)

    def test_search_and_attempt_history_without_server(self):
        store = Store(self.directory)
        create_legacy_database(store.path)
        day = datetime(2026, 11, 25, 16, 30, tzinfo=timezone.utc)
        store.initialize()
        modern = store.register(MATERIAL)
        with patch("storage.now_utc", return_value=day.isoformat(timespec="microseconds")):
            store.submit_answer(modern, "q1", "inner")
        version = self.cli("result", modern)["material_version_id"]
        materials = self.cli(
            "search",
            "--title",
            "join",
            "--kind",
            "quiz",
            "--status",
            "in_progress",
            "--studied-from",
            "2026-11-26",
            "--studied-through",
            "2026-11-26",
            "--timezone=+09:00",
            "--last-answered-since",
            "2026-11-25T16:30:00Z",
        )["materials"]
        self.assertEqual([item["material_version_id"] for item in materials], [version])
        self.assertEqual(materials[0]["title"], MATERIAL["title"])
        self.assertEqual(materials[0]["continue_session_id"], modern)

        future = ("--last-answered-since", "2099-01-01T00:00:00+00:00")
        legacy = self.cli("search", "--kind", "reading", *future)["materials"]
        self.assertTrue(all(item["has_undated_answers"] for item in legacy))
        self.assertTrue(any(item["material_version_id"] == 4 for item in legacy))
        attempts = self.cli("attempts", "4", *future)["attempts"]
        self.assertIn(LEGACY_SESSION, [item["session_id"] for item in attempts])
        self.assertTrue(all(item["last_answered_at"] is None for item in attempts))
        self.assertEqual(self.cli("attempts", str(version), *future), {"attempts": []})
        self.assertEqual(
            self.cli("attempts", "0", status=1)["error"]["field"], "$.material_version_id"
        )
        self.assertEqual(
            self.cli("search", "--last-answered-since", "2026-11-26", status=1)["error"]["field"],
            "$.last_answered_since",
        )
        self.assertFalse((self.directory / "runtime.json").exists())

    def test_library_return_search_history_and_trash(self):
        attempt, lesson_url, origin = self.register()
        version = self.cli("result", attempt)["material_version_id"]
        api = f"{origin}/library/api"
        materials = f"{api}/materials"
        material = f"{materials}/{version}"
        answer = f"{origin}/api/sessions/{attempt}/answers/q1"
        question = f"{api}/sessions/{attempt}/questions/q1"
        status, lesson, headers = request(lesson_url, include_headers=True)
        self.assertEqual(status, 200)
        self.assertNotIn("Set-Cookie", headers)
        back_link = re.search(r'<a\b[^>]*href="([^"]+)">教材ライブラリに戻る</a>', lesson.decode())
        self.assertIsNotNone(back_link)
        library_url = urljoin(lesson_url, back_link[1])
        self.assertEqual(library_url, f"{origin}/library")
        status, page, headers = request(library_url, include_headers=True)
        self.assertEqual(status, 200)
        self.assertEqual(headers.get_content_type(), "text/html")
        self.assertNotIn("Set-Cookie", headers)
        self.assertIn(b'<script type="module" src="/assets/library.js">', page)
        status, listing, headers = request(materials, include_headers=True)
        self.assertEqual(status, 200)
        self.assertEqual(listing, self.cli("search"))
        self.assertEqual([row["material_version_id"] for row in listing["materials"]], [version])
        self.assertNotIn("Set-Cookie", headers)

        self.assertEqual(self.cli("library"), {"url": library_url})
        status, _, headers = request(origin, include_headers=True)
        self.assertEqual(status, 303)
        self.assertEqual(headers["Location"], "/library")
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["Referrer-Policy"], "no-referrer")
        self.assertNotIn("Set-Cookie", headers)
        status, _, headers = request(f"{origin}/library/access/{'0' * 64}", include_headers=True)
        self.assertEqual(status, 404)
        self.assertNotIn("Set-Cookie", headers)

        def post(url, body):
            return request(url, method="POST", body=body, origin=origin)

        status, asset, headers = request(f"{origin}/assets/library.js", include_headers=True)
        self.assertEqual(status, 200)
        self.assertEqual(headers.get_content_type(), "text/javascript")
        self.assertIn(b'"/library/api"', asset)
        self.assertEqual(request(question)[0], 404)
        self.assertEqual(
            request(answer, method="POST", body={"choice_id": "left"}, origin=origin)[0], 200
        )
        detail = request(question)
        self.assertEqual(detail, (200, self.cli("result", attempt, "--question", "q1")))
        self.assertEqual(detail[1]["correct_choice_id"], "inner")
        self.assertEqual(request(materials, headers={"Host": "other.example"})[0], 403)
        status, _, headers = request(materials, origin="http://other.example", include_headers=True)
        self.assertEqual(status, 200)
        self.assertNotIn("Access-Control-Allow-Origin", headers)
        filters = urlencode({"title": "SQL の", "kind": "quiz", "status": "in_progress"})
        self.assertEqual(
            request(f"{materials}?{filters}"),
            (
                200,
                self.cli(
                    "search", "--title", "SQL の", "--kind", "quiz", "--status", "in_progress"
                ),
            ),
        )
        self.assertEqual(request(f"{materials}?kind=quiz&kind=reading")[0], 400)
        self.assertEqual(request(f"{materials}?studied_from=2026-02-30")[0], 400)
        self.assertEqual(request(f"{material}/attempts"), (200, self.cli("attempts", str(version))))
        for rejected_origin in (None, "http://other.example"):
            with self.subTest(origin=rejected_origin):
                self.assertEqual(
                    request(
                        f"{material}/saved",
                        method="POST",
                        body={"saved": True},
                        origin=rejected_origin,
                    )[0],
                    403,
                )
        self.assertEqual(
            request(
                f"{material}/saved",
                method="POST",
                body={"saved": True},
                origin=origin,
                headers={"Host": "other.example"},
            )[0],
            403,
        )
        self.assertEqual(post(f"{material}/saved", {"saved": 1})[0], 400)
        self.assertTrue(post(f"{material}/saved", {"saved": True})[1]["saved_at"])
        self.assertEqual(post(f"{material}/saved", {"saved": False}), (200, {"saved_at": None}))
        self.assertEqual(post(f"{material}/resume", {})[1]["session_id"], attempt)
        status, retry = post(f"{material}/retry", {})
        self.assertEqual(status, 200)
        self.assertNotEqual(retry["session_id"], attempt)
        self.assertEqual(request(origin + retry["url"])[0], 200)

        trash = f"{api}/trash"
        selection = {"material_ids": [version], "session_ids": []}
        self.assertEqual(post(f"{trash}/move", {"material_ids": None, "session_ids": []})[0], 400)
        self.assertEqual(post(f"{trash}/preview", selection)[0], 409)
        self.assertEqual(post(f"{trash}/move", selection), (200, {"ok": True}))
        self.assertEqual(request(materials), (200, {"materials": []}))
        self.assertEqual(request(question)[0], 404)
        self.assertEqual(request(trash)[1]["materials"][0]["attempt_count"], 2)
        status, preview = post(f"{trash}/preview", selection)
        self.assertEqual(status, 200)
        self.assertEqual(preview["materials"][0]["title"], MATERIAL["title"])
        self.assertEqual(preview["attempt_count"], 2)
        self.assertEqual(post(f"{trash}/restore", selection), (200, {"ok": True}))
        self.assertEqual(request(question), detail)
        self.assertEqual(post(f"{trash}/delete", preview)[0], 409)
        self.assertEqual(post(f"{trash}/move", selection)[0], 200)
        fresh = post(f"{trash}/preview", selection)[1]
        self.assertEqual(post(f"{trash}/delete", fresh), (200, fresh))
        self.assertEqual(request(trash), (200, {"materials": [], "attempts": []}))
        self.assertFalse((self.directory / "server.log").read_bytes())

    def test_library_history_after_restart(self):
        attempt, _, origin = self.register()
        answer = f"{origin}/api/sessions/{attempt}/answers/q1"
        self.assertEqual(
            request(answer, method="POST", body={"choice_id": "left"}, origin=origin)[0], 200
        )
        version = self.cli("result", attempt)["material_version_id"]
        history = self.cli("attempts", str(version))
        self.assertEqual(self.cli("stop"), {"stopped": True})
        link = self.cli("library")["url"]
        current_origin = self.cli("start")["origin"]
        self.assertEqual(link, f"{current_origin}/library")
        self.assertEqual(request(link)[0], 200)
        self.assertEqual(request(f"{link}/api/materials"), (200, self.cli("search")))
        self.assertEqual(request(f"{link}/api/materials/{version}/attempts"), (200, history))
        status, detail = request(f"{link}/api/sessions/{attempt}/questions/q1")
        self.assertEqual(status, 200)
        self.assertEqual(detail["choice_id"], "left")
        self.assertFalse((self.directory / "server.log").read_bytes())

    def test_upgrade_stops_legacy_runtime_before_migration(self):
        class LegacyHandler(Handler):
            def get_route(self):
                # A legacy server does not advertise a version.
                del self.headers["X-Learning-Version"]
                super().get_route()

        store = Store(self.directory)
        create_legacy_database(store.path)
        state = self.directory / "runtime.json"
        lock = self.directory / "server.lock"
        ready = threading.Event()
        schema_at_shutdown = []
        with Server(0, store, "0" * 64) as legacy:
            legacy.RequestHandlerClass = LegacyHandler
            state.write_text(
                json.dumps(
                    {
                        "port": legacy.server_port,
                        "token": legacy.token,
                        "pid": os.getpid(),
                    }
                ),
                encoding="utf-8",
            )

            def serve_legacy():
                with file_lock(lock):
                    ready.set()
                    legacy.serve_forever(poll_interval=0.05)
                    with closing(sqlite3.connect(store.path)) as db:
                        schema_at_shutdown.append(db.execute("PRAGMA user_version").fetchone()[0])
                    state.unlink()

            thread = threading.Thread(target=serve_legacy)
            thread.start()
            try:
                self.assertTrue(ready.wait(timeout=3))
                url = self.cli("library")["url"]
                self.assertEqual(request(url)[0], 200)
            finally:
                legacy.shutdown()
                thread.join()
        self.assertEqual(schema_at_shutdown, [0])
        self.assertEqual(self.cli("result", LEGACY_SESSION)["completed_reading_ids"], ["intro"])
        self.assertEqual(
            self.cli("result", LEGACY_SESSION, "--question", "q1")["choice_id"], "left"
        )

    def test_legacy_cli_and_open_page_after_move_to_trash(self):
        store = Store(self.directory)
        create_legacy_database(store.path)
        detail = self.cli("result", LEGACY_SESSION, "--question", "q1")
        self.assertEqual(detail["choice_id"], "left")
        self.assertFalse(detail["correct"])
        self.assertEqual(self.cli("result", OLD_RETRY, "--question", "q1")["choice_id"], "left")
        with store.transaction() as db:
            self.assertIsNone(
                db.execute("SELECT last_used_at FROM material_versions WHERE id = 4").fetchone()[0]
            )
        reopened = self.cli("open", LEGACY_SESSION)
        self.assertEqual(request(reopened["url"])[0], 200)
        with store.transaction() as db:
            self.assertIsNotNone(
                db.execute("SELECT last_used_at FROM material_versions WHERE id = 4").fetchone()[0]
            )
        retried = self.cli("retry", OLD_RETRY)["session_id"]
        self.assertEqual(self.cli("result", retried)["material_version_id"], 4)
        self.assertEqual(self.cli("result", retried)["status"], "not_started")
        registered, _, _ = self.register()
        self.assertGreater(self.cli("result", registered)["material_version_id"], 9)

        store.move_to_trash(material_ids=[4])
        self.assertEqual(request(reopened["url"])[0], 404)
        origin = reopened["url"].split("/sessions/")[0]
        api = f"{origin}/api/sessions/{LEGACY_SESSION}"
        self.assertEqual(
            request(f"{api}/answers/q1", method="POST", body={"choice_id": "left"}, origin=origin)[
                0
            ],
            404,
        )
        self.assertEqual(
            request(f"{api}/readings/intro", method="POST", body={}, origin=origin)[0], 404
        )
        self.assertEqual(self.cli("retry", OLD_RETRY, status=1)["error"]["code"], "not_found")
        store.restore(material_ids=[4])
        self.assertEqual(self.cli("result", LEGACY_SESSION, "--question", "q1"), detail)

    def test_persisted_session_and_material_version(self):
        session_id, url, origin = self.register()
        api = f"{origin}/api/sessions/{session_id}"
        status, page = request(url)
        self.assertEqual(status, 200)
        self.assertIn("学習セッション".encode(), page)
        self.assertEqual(self.cli("result", session_id)["status"], "not_started")
        self.assertEqual(
            self.cli("result", session_id, "--question", "q1", status=1)["error"]["code"],
            "not_found",
        )
        status, browser = request(api)
        self.assertEqual(status, 200)
        quiz = browser["material"]["blocks"][1]
        self.assertNotIn("correct_choice_id", quiz)
        self.assertNotIn("explanation", quiz)

        for rejected_origin in (None, "http://other.example"):
            with self.subTest(origin=rejected_origin):
                self.assertEqual(
                    request(
                        f"{api}/answers/q1",
                        method="POST",
                        body={"choice_id": "inner"},
                        origin=rejected_origin,
                    )[0],
                    403,
                )
        self.assertEqual(request(api, headers={"Host": "other.example"})[0], 403)
        self.assertEqual(
            request(
                f"{api}/answers/q1", method="POST", body={"choice_id": "unknown"}, origin=origin
            )[0],
            400,
        )
        self.assertEqual(self.cli("result", session_id)["status"], "not_started")

        answer_url = f"{api}/answers/q1"
        with ThreadPoolExecutor(max_workers=2) as pool:
            submissions = [
                pool.submit(
                    request, answer_url, method="POST", body={"choice_id": choice}, origin=origin
                )
                for choice in ("left", "inner")
            ]
            first, second = [submission.result() for submission in submissions]
        self.assertEqual(first[0], 200)
        self.assertEqual(first, second)
        self.assertEqual(first[1]["correct"], first[1]["choice_id"] == "inner")
        summary = self.cli("result", session_id)
        self.assertEqual(summary["status"], "in_progress")
        self.assertEqual(len(summary["answers"]), 1)
        self.assertNotIn("explanation", summary["answers"][0])
        self.assertEqual(request(api)[1]["answers"], [first[1]])

        reading_url = f"{api}/readings/intro"
        for _ in range(2):
            self.assertEqual(
                request(reading_url, method="POST", body={}, origin=origin),
                (200, {"reading_id": "intro", "completed": True}),
            )
        original = self.cli("result", session_id)
        self.assertEqual(original["status"], "completed")
        self.assertEqual(original["completed_reading_ids"], ["intro"])
        detail = self.cli("result", session_id, "--question", "q1")
        self.assertEqual(detail["explanation"], MATERIAL["blocks"][1]["explanation"])
        self.assertEqual(detail["choices"], MATERIAL["blocks"][1]["choices"])

        amended = deepcopy(MATERIAL)
        amended["blocks"][1]["explanation"] = "改訂した解説"
        material_path = self.directory / "revised.json"
        material_path.write_text(json.dumps(amended, ensure_ascii=False), encoding="utf-8")
        revised_id = self.cli("register", str(material_path))["session_id"]
        revised = self.cli("result", revised_id)
        self.assertNotEqual(revised["material_version_id"], original["material_version_id"])
        self.assertEqual(revised["status"], "not_started")
        retry = self.cli("retry", session_id)["session_id"]
        self.assertNotEqual(retry, session_id)
        self.assertEqual(
            self.cli("result", retry),
            {
                "session_id": retry,
                "material_version_id": original["material_version_id"],
                "status": "not_started",
                "answers": [],
                "completed_reading_ids": [],
            },
        )

        self.assertEqual(self.cli("stop"), {"stopped": True})
        self.assertEqual(self.cli("result", session_id), original)
        reopened = self.cli("open", session_id)
        self.assertEqual(reopened["session_id"], session_id)
        self.assertEqual(request(reopened["url"])[0], 200)
        self.assertEqual(self.cli("result", session_id, "--question", "q1"), detail)
        new_api = reopened["url"].replace("/sessions/", "/api/sessions/")
        self.assertEqual(request(new_api)[1]["answers"], [first[1]])

    def test_validation_does_not_write_partial_data(self):
        self.register()
        for block, key, value, error_path in (
            (1, "correct_choice_id", "missing", "$.blocks[1].correct_choice_id"),
            (1, "reading_id", "q1", "$.blocks[1].reading_id"),
            (1, "id", "intro", "$.blocks[1].id"),
            (1, "type", [], "$.blocks[1].type"),
            (0, "terms", [], "$.blocks[0].paragraphs[0][0].term_id"),
            (0, "heading", None, "$.blocks[0].heading"),
        ):
            with self.subTest(field=key):
                invalid = deepcopy(MATERIAL)
                invalid["blocks"][block][key] = value
                error = self.cli("register", "-", data=invalid, status=1)["error"]
                self.assertEqual(error["field"], error_path)
        with closing(sqlite3.connect(self.directory / "learning.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM material_versions").fetchone(), (1,))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM sessions").fetchone(), (1,))

    def test_concurrent_start_fallback_and_unexpected_exit(self):
        with socket.socket() as occupied:
            occupied.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                occupied.bind(("127.0.0.1", 8765))
            except OSError as error:
                if error.errno != errno.EADDRINUSE:
                    raise
            else:
                occupied.listen()
            with ThreadPoolExecutor(max_workers=4) as pool:
                starts = list(pool.map(lambda _: self.cli("start"), range(4)))
            self.assertTrue(all(result == starts[0] for result in starts))
            self.assertNotEqual(urlsplit(starts[0]["origin"]).port, 8765)
            session_id, _, origin = self.register()
            self.assertEqual(origin, starts[0]["origin"])

            state_path = self.directory / "runtime.json"
            state = json.loads(state_path.read_text())
            # This is the child launched for this test's isolated data directory.
            os.kill(state["pid"], signal.SIGTERM if os.name == "nt" else signal.SIGKILL)
            reopened = self.cli("open", session_id)
            self.assertEqual(request(reopened["url"])[0], 200)
            self.assertNotEqual(json.loads(state_path.read_text())["pid"], state["pid"])

    def test_stop_ignores_identity_from_stale_port(self):
        class OtherHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"proof":"different runtime"}')

            def do_POST(self):
                self.server.posts.append(self.path)
                self.send_response(200)
                self.end_headers()

            def log_message(self, *_):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), OtherHandler) as other:
            other.posts = []
            thread = threading.Thread(target=other.serve_forever)
            thread.start()
            try:
                state = {"port": other.server_port, "token": "0" * 64, "pid": 1}
                (self.directory / "runtime.json").write_text(json.dumps(state))
                self.assertEqual(self.cli("stop"), {"stopped": False})
                self.assertNotEqual(urlsplit(self.cli("start")["origin"]).port, other.server_port)
                self.assertEqual(other.posts, [])
            finally:
                other.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
