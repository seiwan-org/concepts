"""CLI and loopback HTTP entry point for interactive learning."""

import argparse
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
import errno
import hmac
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import socket
import sqlite3
import subprocess
import sys
from tempfile import NamedTemporaryFile
import threading
import time
from typing import NamedTuple
from urllib.parse import parse_qs
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from material import (
    MAX_JSON_BYTES,
    InputError,
    decode_json,
    fields,
    identifier,
    items,
    validate_material,
)
from storage import Conflict, NotFound, Store

if os.name == "nt":
    import msvcrt
else:
    import fcntl

DEFAULT_PORT = 8765
LOOPBACK = "127.0.0.1"
RUNTIME_VERSION = 3
WEB = Path(__file__).resolve().parents[1] / "web"
SESSION_ID = r"[A-Za-z0-9_-]{43}"
PAGE_ROUTE = re.compile(rf"/sessions/({SESSION_ID})")
API_ROUTE = re.compile(rf"/api/sessions/({SESSION_ID})(?:/(answers|readings)/([^/]+))?")
LIBRARY_API = "/library/api"
MATERIAL_ROUTE = re.compile(
    rf"{LIBRARY_API}/materials/([0-9]{{1,19}})/(attempts|resume|retry|saved)"
)
QUESTION_ROUTE = re.compile(rf"{LIBRARY_API}/sessions/({SESSION_ID})/questions/([^/]+)")
KINDS = ("quiz", "reading")
STATUSES = ("not_started", "in_progress", "completed")
SEARCH_KEYS = (
    "title",
    "kind",
    "status",
    "studied_from",
    "studied_through",
    "timezone",
    "last_answered_since",
)
STATIC = {
    "/assets/styles.css": ("styles.css", "text/css"),
    "/assets/app.js": ("app.js", "text/javascript"),
    "/assets/library.js": ("library.js", "text/javascript"),
    "/assets/quiz.js": ("quiz.js", "text/javascript"),
    "/assets/reading.js": ("reading.js", "text/javascript"),
}


def json_bytes(data):
    return json.dumps(data, ensure_ascii=False).encode("utf-8")


def error_body(error, code):
    detail = {"code": code, "message": str(error)}
    if isinstance(error, InputError):
        detail["field"] = error.field
    return {"error": detail}


def proof(token, purpose, challenge):
    return hmac.digest(token.encode(), f"{purpose}:{challenge}".encode(), "sha256").hex()


def default_directory():
    home = Path.home()
    directory = home / ".interactive-learning"
    legacy = home / "Library" / "Application Support" / "interactive-learning"
    if not (directory / "learning.sqlite3").exists() and (legacy / "learning.sqlite3").exists():
        return legacy
    return directory


def material_id(value, field="$.material_version_id"):
    if type(value) is not int or not 0 < value < 2**63:
        raise InputError(field, "Expected a positive material ID")
    return value


def session_id(value, field="$.session_id"):
    if not isinstance(value, str) or not re.fullmatch(SESSION_ID, value):
        raise InputError(field, "Expected a session ID")
    return value


def date_filter(value, field):
    if value is None:
        return None
    try:
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            return date.fromisoformat(value)
    except ValueError:
        pass
    raise InputError(field, "Expected a date in YYYY-MM-DD format")


def answer_filter(value):
    if value is None:
        return None
    try:
        moment = datetime.fromisoformat(value)
        if moment.utcoffset() is not None:
            return moment.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        pass
    raise InputError("$.last_answered_since", "Expected an ISO timestamp with a time zone")


def display_zone(value):
    if value is None or value == "UTC":
        return timezone.utc
    offset = re.fullmatch(r"([+-])([01][0-9]|2[0-3]):([0-5][0-9])", value)
    if offset:
        minutes = 60 * int(offset[2]) + int(offset[3])
        return timezone(timedelta(minutes=minutes if offset[1] == "+" else -minutes))
    try:
        return ZoneInfo(value)
    except (ValueError, ZoneInfoNotFoundError) as error:
        raise InputError(
            "$.timezone", "Expected an available IANA time zone or an offset such as +09:00"
        ) from error


def search_options(options):
    kind, status = options.get("kind"), options.get("status")
    if kind is not None and kind not in KINDS:
        raise InputError("$.kind", "Expected quiz or reading")
    if status is not None and status not in STATUSES:
        raise InputError("$.status", "Expected not_started, in_progress or completed")
    start = date_filter(options.get("studied_from"), "$.studied_from")
    end = date_filter(options.get("studied_through"), "$.studied_through")
    if start is not None and end is not None and start > end:
        raise InputError("$.studied_through", "Expected a date on or after studied_from")
    return {
        "title": options.get("title") or "",
        "kind": kind,
        "status": status,
        "studied_from": start,
        "studied_through": end,
        "display_timezone": display_zone(options.get("timezone")),
        "last_answered_since": answer_filter(options.get("last_answered_since")),
    }


def query_options(query, allowed):
    try:
        params = parse_qs(query, keep_blank_values=True, errors="strict", max_num_fields=16)
    except ValueError as error:
        raise InputError("$", "Invalid query string") from error
    for name, values in params.items():
        if name not in allowed or len(values) != 1:
            raise InputError(f"$.{name}", "Unexpected or repeated query parameter")
    return {name: values[0] for name, values in params.items()}


def trash_selection(data):
    return {
        "material_ids": [
            material_id(value, field)
            for field, value in items(data["material_ids"], "$.material_ids", minimum=0)
        ],
        "session_ids": [
            session_id(value, field)
            for field, value in items(data["session_ids"], "$.session_ids", minimum=0)
        ],
    }


class Server(ThreadingHTTPServer):
    daemon_threads = False
    allow_reuse_address = os.name != "nt"
    allow_reuse_port = False

    def __init__(self, port, store, token):
        super().__init__((LOOPBACK, port), Handler)
        self.store = store
        self.token = token
        self.host = f"{LOOPBACK}:{self.server_port}"

    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class HTTPError(Exception):
    def __init__(self, status, code, message):
        self.status = status
        self.code = code
        super().__init__(message)


class Handler(BaseHTTPRequestHandler):
    timeout = 3

    def log_message(self, *_):
        # Keep session URLs out of the runtime logs.
        pass

    def reply(self, status, data, media_type="application/json", *, headers=()):
        if media_type == "application/json":
            data = json_bytes(data)
        self.send_response(status)
        self.send_header("Content-Type", f"{media_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        for name, value in headers:
            self.send_header(name, value)
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    def handle_request(self, route):
        try:
            if self.headers.get_all("Host") != [self.server.host]:
                raise HTTPError(403, "forbidden", "Expected the runtime host")
            route()
        except HTTPError as error:
            self.reply(error.status, error_body(error, error.code))
        except InputError as error:
            self.reply(400, error_body(error, "invalid_input"))
        except NotFound as error:
            self.reply(404, error_body(error, "not_found"))
        except Conflict as error:
            self.reply(409, error_body(error, "conflict"))
        except (OSError, sqlite3.Error) as error:
            self.reply(500, error_body(error, "runtime_error"))

    def do_GET(self):
        self.handle_request(self.get_route)

    def do_POST(self):
        self.handle_request(self.post_route)

    def get_route(self):
        if self.path == "/_health":
            challenge = self.read_challenge()
            health = {"proof": proof(self.server.token, "health", challenge)}
            if self.headers.get("X-Learning-Version") == "1":
                health["version"] = RUNTIME_VERSION
            self.reply(200, health)
            return

        if self.path == "/":
            self.reply(303, b"", "text/plain", headers=(("Location", "/library"),))
            return
        if self.path == "/library":
            self.serve_asset("library.html", "text/html")
            return
        if self.path.startswith(f"{LIBRARY_API}/"):
            self.get_library()
            return

        page = PAGE_ROUTE.fullmatch(self.path)
        if page:
            self.server.store.check_session(page[1], touch=True)
            self.serve_asset("index.html", "text/html")
            return

        api = API_ROUTE.fullmatch(self.path)
        if api and api[2] is None:
            self.reply(200, self.server.store.result(api[1], for_browser=True))
            return

        if self.path in STATIC:
            self.serve_asset(*STATIC[self.path])
            return

        raise NotFound("Unknown route")

    def get_library(self):
        path, _, query = self.path.partition("?")
        store = self.server.store
        material = MATERIAL_ROUTE.fullmatch(path)
        question = QUESTION_ROUTE.fullmatch(path)
        if path == f"{LIBRARY_API}/materials":
            options = search_options(query_options(query, SEARCH_KEYS))
            data = {"materials": store.search_materials(**options)}
        elif material and material[2] == "attempts":
            options = query_options(query, ("last_answered_since",))
            cutoff = answer_filter(options.get("last_answered_since"))
            version = material_id(int(material[1]))
            data = {"attempts": store.list_attempts(version, last_answered_since=cutoff)}
        elif path == f"{LIBRARY_API}/trash" and not query:
            data = store.list_trash()
        elif question and not query:
            identifier(question[2], "$.question")
            data = store.result(question[1], question[2])
        else:
            raise NotFound("Unknown route")
        self.reply(200, data)

    def serve_asset(self, name, media_type):
        try:
            data = (WEB / name).read_bytes()
        except FileNotFoundError as error:
            raise NotFound("Unknown asset") from error
        self.reply(200, data, media_type)

    def post_route(self):
        if self.path == "/_stop":
            challenge = self.read_challenge()
            signature = self.headers.get("X-Learning-Proof", "")
            expected = proof(self.server.token, "stop", challenge)
            if not hmac.compare_digest(signature.encode(), expected.encode()):
                raise HTTPError(403, "forbidden", "Invalid stop proof")
            self.reply(200, {"stopping": True})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return

        if self.path.startswith(f"{LIBRARY_API}/"):
            self.require_origin()
            self.post_library()
            return

        api = API_ROUTE.fullmatch(self.path)
        if not api or api[2] is None:
            raise NotFound("Unknown route")
        self.require_origin()
        session_id, action, block_id = api.groups()
        identifier(block_id, "$.block_id")
        data = self.read_json()
        if action == "answers":
            fields(data, "$", ("choice_id",))
            identifier(data["choice_id"], "$.choice_id")
            result = self.server.store.submit_answer(session_id, block_id, data["choice_id"])
        else:
            fields(data, "$", ())
            result = self.server.store.finish_reading(session_id, block_id)
        self.reply(200, result)

    def require_origin(self):
        if self.headers.get_all("Origin") != [f"http://{self.server.host}"]:
            raise HTTPError(403, "forbidden", "Expected the runtime origin")

    def post_library(self):
        store = self.server.store
        material = MATERIAL_ROUTE.fullmatch(self.path)
        data = self.read_json()
        if material and material[2] in ("resume", "retry"):
            fields(data, "$", ())
            attempt = store.start_attempt(
                material_id(int(material[1])), resume=material[2] == "resume"
            )
            result = {"session_id": attempt, "url": f"/sessions/{attempt}"}
        elif material and material[2] == "saved":
            fields(data, "$", ("saved",))
            if type(data["saved"]) is not bool:
                raise InputError("$.saved", "Expected true or false")
            result = {"saved_at": store.set_saved(material_id(int(material[1])), data["saved"])}
        else:
            result = self.post_trash(data)
        self.reply(200, result)

    def post_trash(self, data):
        store = self.server.store
        actions = {
            f"{LIBRARY_API}/trash/move": store.move_to_trash,
            f"{LIBRARY_API}/trash/restore": store.restore,
            f"{LIBRARY_API}/trash/preview": store.deletion_preview,
        }
        if self.path in actions:
            fields(data, "$", ("material_ids", "session_ids"))
            result = actions[self.path](**trash_selection(data))
            return {"ok": True} if result is None else result
        if self.path == f"{LIBRARY_API}/trash/delete":
            fields(
                data, "$", ("material_ids", "session_ids", "materials", "attempt_count", "token")
            )
            trash_selection(data)
            return store.delete_permanently(data)
        raise NotFound("Unknown route")

    def read_challenge(self):
        challenge = self.headers.get("X-Learning-Challenge", "")
        if not re.fullmatch(r"[0-9a-f]{32}", challenge):
            raise HTTPError(400, "invalid_input", "Expected a runtime challenge")
        return challenge

    def read_json(self):
        if self.headers.get_content_type() != "application/json":
            raise HTTPError(415, "invalid_input", "Expected application/json")
        length = self.headers.get("Content-Length", "")
        if self.headers.get("Transfer-Encoding") or not re.fullmatch(r"[0-9]{1,10}", length):
            raise HTTPError(400, "invalid_input", "Expected a valid Content-Length")
        if int(length) > MAX_JSON_BYTES:
            raise HTTPError(413, "invalid_input", "JSON exceeds 2 MiB")
        try:
            raw = self.rfile.read(int(length))
        except TimeoutError as error:
            raise HTTPError(408, "invalid_input", "Timed out while reading JSON") from error
        if len(raw) != int(length):
            raise HTTPError(400, "invalid_input", "Incomplete request body")
        return decode_json(raw)


@contextmanager
def file_lock(path, *, blocking=True):
    with path.open("a+b") as lock_file:
        # Closing the handle releases the lock even when the process exits abruptly.
        if os.name == "nt":
            lock_file.seek(0)
            while True:
                try:
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError as error:
                    if error.errno not in (errno.EACCES, errno.EAGAIN):
                        raise
                    if not blocking:
                        raise BlockingIOError(errno.EAGAIN, "Lock is busy", path) from error
                    time.sleep(0.05)
        else:
            mode = fcntl.LOCK_EX if blocking else fcntl.LOCK_EX | fcntl.LOCK_NB
            fcntl.flock(lock_file, mode)
        yield


def runtime_request(port, method, path, headers):
    connection = HTTPConnection(LOOPBACK, port, timeout=0.5)
    try:
        connection.request(method, path, headers=headers)
        response = connection.getresponse()
        if response.status == 200:
            return json.loads(response.read(1024))
    except (OSError, HTTPException, ValueError, RecursionError):
        pass
    finally:
        connection.close()
    return None


class Runtime(NamedTuple):
    port: int
    token: str
    pid: int
    version: int

    @property
    def origin(self):
        return f"http://{LOOPBACK}:{self.port}"


def active_runtime(directory):
    try:
        state = json.loads((directory / "runtime.json").read_text(encoding="utf-8"))
        port, token, pid = state["port"], state["token"], state["pid"]
    except (FileNotFoundError, KeyError, TypeError, ValueError):
        return None
    if type(port) is not int or not 1 <= port <= 65535:
        return None
    if not isinstance(token, str) or not re.fullmatch(r"[0-9a-f]{64}", token):
        return None
    if type(pid) is not int or pid < 1:
        return None

    challenge = secrets.token_hex(16)
    health = runtime_request(
        port,
        "GET",
        "/_health",
        {
            "X-Learning-Challenge": challenge,
            "X-Learning-Version": "1",
        },
    )
    if isinstance(health, dict) and health.get("proof") == proof(token, "health", challenge):
        return Runtime(port, token, pid, health.get("version", 0))
    return None


def serve(directory):
    with file_lock(directory / "server.lock"):
        store = Store(directory)
        store.initialize()
        token = secrets.token_hex(32)
        try:
            server = Server(DEFAULT_PORT, store, token)
        except OSError as error:
            occupied = error.errno == errno.EADDRINUSE or getattr(error, "winerror", None) in (
                10013,
                10048,
            )
            if not occupied:
                raise
            server = Server(0, store, token)

        state = directory / "runtime.json"
        with server:
            with NamedTemporaryFile(dir=directory, prefix=".runtime-", delete=False) as file:
                temporary_state = Path(file.name)
                file.write(
                    json_bytes({"port": server.server_port, "token": token, "pid": os.getpid()})
                )
            try:
                replace_runtime_state(temporary_state, state)
                server.serve_forever(poll_interval=0.1)
            finally:
                temporary_state.unlink(missing_ok=True)
                state.unlink(missing_ok=True)


def replace_runtime_state(source, destination):
    deadline = time.monotonic() + 1
    while True:
        try:
            source.replace(destination)
            return
        except PermissionError:
            # Windows readers can briefly prevent replacing an open file.
            if os.name != "nt" or time.monotonic() >= deadline:
                raise
            time.sleep(0.05)


def start_runtime(directory):
    if os.name == "nt":
        detach = {
            "creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        }
    else:
        detach = {"start_new_session": True}
    with (directory / "server.log").open("ab") as log:
        process = subprocess.Popen(
            [
                sys.executable,
                "-B",
                str(Path(__file__).resolve()),
                "--data-dir",
                str(directory),
                "_serve",
            ],
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=log,
            **detach,
        )
    deadline = time.monotonic() + 6
    try:
        while time.monotonic() < deadline and process.poll() is None:
            runtime = active_runtime(directory)
            if runtime and runtime.version == RUNTIME_VERSION:
                if runtime.pid != process.pid:
                    terminate_startup(process)
                return runtime
            time.sleep(0.05)
    except BaseException:
        terminate_startup(process)
        raise
    terminate_startup(process)
    raise RuntimeError(f"Server did not start. See {directory / 'server.log'}")


def terminate_startup(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def stop_runtime(directory):
    stopping = False
    deadline = time.monotonic() + 6
    while time.monotonic() < deadline:
        try:
            with file_lock(directory / "server.lock", blocking=False):
                return {"stopped": stopping}
        except BlockingIOError:
            pass
        if not stopping:
            runtime = active_runtime(directory)
            if runtime:
                challenge = secrets.token_hex(16)
                response = runtime_request(
                    runtime.port,
                    "POST",
                    "/_stop",
                    {
                        "X-Learning-Challenge": challenge,
                        "X-Learning-Proof": proof(runtime.token, "stop", challenge),
                    },
                )
                if response != {"stopping": True}:
                    raise RuntimeError("Runtime did not acknowledge the stop request")
                stopping = True
        time.sleep(0.05)
    raise RuntimeError("Could not confirm that the runtime stopped")


class JSONArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps(error_body(InputError("$", message), "invalid_input"), ensure_ascii=False))
        self.exit(2)

    def _parse_optional(self, arg_string):
        # An existing URL-safe session ID can begin with a hyphen.
        if arg_string.startswith("-") and re.fullmatch(SESSION_ID, arg_string):
            return None
        return super()._parse_optional(arg_string)


def parser():
    cli = JSONArgumentParser(description=__doc__)
    cli.add_argument("--data-dir", type=Path)
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("start")
    commands.add_parser("stop")
    commands.add_parser("library", help="Start the server and return a library link")
    commands.add_parser("_serve")
    search = commands.add_parser("search", help="Search materials in SQLite")
    for name in SEARCH_KEYS:
        search.add_argument(f"--{name.replace('_', '-')}")
    attempts = commands.add_parser("attempts", help="List attempts for a material in SQLite")
    attempts.add_argument("material_version_id")
    attempts.add_argument("--last-answered-since")
    register = commands.add_parser("register")
    register.add_argument("material", help="UTF-8 JSON file or - for stdin")
    for command in ("open", "result", "retry"):
        subcommand = commands.add_parser(command)
        subcommand.add_argument("session_id")
        if command == "result":
            subcommand.add_argument("--question")
    return cli


def register_material(source):
    if source == "-":
        raw = sys.stdin.buffer.read(MAX_JSON_BYTES + 1)
    else:
        with Path(source).open("rb") as file:
            raw = file.read(MAX_JSON_BYTES + 1)
    material = decode_json(raw)
    validate_material(material)
    return material


def run(args, directory, store):
    command = args.command
    if command == "register":
        material = register_material(args.material)
    elif command in ("open", "retry", "result"):
        attempt = session_id(args.session_id)
        if command == "result" and args.question is not None:
            identifier(args.question, "$.question")
    elif command == "search":
        filters = search_options(vars(args))
    elif command == "attempts":
        if not re.fullmatch(r"[0-9]{1,19}", args.material_version_id):
            raise InputError("$.material_version_id", "Expected a positive material ID")
        version = material_id(int(args.material_version_id))
        cutoff = answer_filter(args.last_answered_since)

    with file_lock(directory / "command.lock"):
        if command == "stop":
            return stop_runtime(directory)

        runtime = active_runtime(directory)
        if runtime and runtime.version != RUNTIME_VERSION:
            stop_runtime(directory)
            runtime = None
        store.initialize()
        if command == "result":
            return store.result(attempt, args.question)
        if command == "search":
            return {"materials": store.search_materials(**filters)}
        if command == "attempts":
            return {"attempts": store.list_attempts(version, last_answered_since=cutoff)}
        if command in ("open", "retry"):
            store.check_session(attempt)

        runtime = runtime or start_runtime(directory)
        if command == "start":
            return {"origin": runtime.origin}
        if command == "library":
            return {"url": f"{runtime.origin}/library"}
        if command == "register":
            attempt = store.register(material)
        elif command == "retry":
            attempt = store.retry(attempt)
        else:
            store.check_session(attempt, touch=True)
        return {"session_id": attempt, "url": f"{runtime.origin}/sessions/{attempt}"}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    args = parser().parse_args()
    try:
        directory = (args.data_dir or default_directory()).expanduser().resolve()
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        if args.command == "_serve":
            serve(directory)
            return 0
        print(json.dumps(run(args, directory, Store(directory)), ensure_ascii=False))
        return 0
    except (InputError, NotFound, RuntimeError, OSError, sqlite3.Error) as error:
        if args.command == "_serve":
            raise
        if isinstance(error, InputError):
            code = "invalid_input"
        elif isinstance(error, NotFound):
            code = "not_found"
        else:
            code = "runtime_error"
        print(json.dumps(error_body(error, code), ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
