"""Decode and validate the data shared by the CLI and browser runtime."""

import json
import re

MAX_JSON_BYTES = 2 * 1024 * 1024
ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}")


class InputError(ValueError):
    def __init__(self, field, message):
        self.field = field
        super().__init__(message)


def invalid_constant(value):
    raise InputError("$", f"Invalid JSON constant: {value}")


def decode_json(raw):
    if len(raw) > MAX_JSON_BYTES:
        raise InputError("$", "JSON exceeds 2 MiB")
    try:
        value = json.loads(raw.decode("utf-8"), parse_constant=invalid_constant)
        json.dumps(value, ensure_ascii=False).encode("utf-8")
    except InputError:
        raise
    except (ValueError, RecursionError) as error:
        raise InputError("$", "Expected valid UTF-8 JSON") from error
    return value


def fields(value, path, required, optional=()):
    if not isinstance(value, dict):
        raise InputError(path, "Expected an object")
    for key in required:
        if key not in value:
            raise InputError(f"{path}.{key}", "Required field")
    for key in value:
        if key not in required and key not in optional:
            raise InputError(f"{path}.{key}", "Unknown field")


def items(value, path, minimum=1):
    if not isinstance(value, list) or len(value) < minimum:
        raise InputError(path, f"Expected an array with at least {minimum} item(s)")
    return [(f"{path}[{index}]", item) for index, item in enumerate(value)]


def text(value, path, *, allow_whitespace=False):
    if not isinstance(value, str) or not (value if allow_whitespace else value.strip()):
        raise InputError(path, "Expected non-empty text")


def identifier(value, path):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise InputError(path, "Expected an ID matching [a-zA-Z0-9][a-zA-Z0-9_-]{0,63}")


def unique_id(value, path, seen):
    identifier(value, path)
    if value in seen:
        raise InputError(path, "Duplicate ID")
    seen.add(value)


def validate_quiz(block, path):
    fields(
        block,
        path,
        ("id", "type", "question", "choices", "correct_choice_id", "explanation"),
        ("reading_id",),
    )
    text(block["question"], f"{path}.question")
    text(block["explanation"], f"{path}.explanation")
    choices = set()
    for choice_path, choice in items(block["choices"], f"{path}.choices", minimum=2):
        fields(choice, choice_path, ("id", "text"))
        unique_id(choice["id"], f"{choice_path}.id", choices)
        text(choice["text"], f"{choice_path}.text")
    correct_path = f"{path}.correct_choice_id"
    identifier(block["correct_choice_id"], correct_path)
    if block["correct_choice_id"] not in choices:
        raise InputError(correct_path, "Unknown choice ID")


def validate_reading(block, path):
    fields(block, path, ("id", "type", "heading", "paragraphs"), ("terms",))
    text(block["heading"], f"{path}.heading")
    terms = set()
    for term_path, term in items(block.get("terms", []), f"{path}.terms", minimum=0):
        fields(term, term_path, ("id", "definition"), ("example",))
        unique_id(term["id"], f"{term_path}.id", terms)
        text(term["definition"], f"{term_path}.definition")
        if "example" in term:
            text(term["example"], f"{term_path}.example")
    for paragraph_path, paragraph in items(block["paragraphs"], f"{path}.paragraphs"):
        for span_path, span in items(paragraph, paragraph_path):
            fields(span, span_path, ("text",), ("term_id",))
            text(span["text"], f"{span_path}.text", allow_whitespace="term_id" not in span)
            if "term_id" in span:
                identifier(span["term_id"], f"{span_path}.term_id")
                if span["term_id"] not in terms:
                    raise InputError(f"{span_path}.term_id", "Unknown term ID in this reading")


BLOCK_VALIDATORS = {"quiz": validate_quiz, "reading": validate_reading}


def validate_material(material):
    fields(material, "$", ("schema_version", "title", "blocks"))
    version = material["schema_version"]
    if type(version) is not int or version != 1:
        raise InputError("$.schema_version", "Expected schema version 1")
    text(material["title"], "$.title")

    blocks = items(material["blocks"], "$.blocks")
    block_ids = set()
    reading_ids = set()
    for path, block in blocks:
        if not isinstance(block, dict):
            raise InputError(path, "Expected an object")
        kind = block.get("type")
        if not isinstance(kind, str) or kind not in BLOCK_VALIDATORS:
            raise InputError(f"{path}.type", "Expected quiz or reading")
        BLOCK_VALIDATORS[kind](block, path)
        unique_id(block["id"], f"{path}.id", block_ids)
        if kind == "reading":
            reading_ids.add(block["id"])

    for path, block in blocks:
        if "reading_id" in block:
            identifier(block["reading_id"], f"{path}.reading_id")
            if block["reading_id"] not in reading_ids:
                raise InputError(f"{path}.reading_id", "Expected the ID of a reading block")
