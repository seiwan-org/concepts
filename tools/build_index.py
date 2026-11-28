#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml"]
# ///
"""Generate the topic list in each knowledge/{分野}/README.md from topics.yaml.

Usage:
    uv run tools/build_index.py          # rewrite the marker section of every 分野 README
    uv run tools/build_index.py --check  # only report README files that are out of date

`knowledge/{分野}/topics.yaml` is the source of truth (rule: knowledge/AGENTS.md):

    topics:
      - slug: index
        summary: インデックスの仕組み

The table is written between `<!-- topics:start -->` and `<!-- topics:end -->`.
Topics appear in the order written in topics.yaml.
tools/lint_repo.py imports this module to check that README and topics.yaml agree.
"""

import argparse
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
START = "<!-- topics:start -->"
END = "<!-- topics:end -->"
TOPICS_FILE = "topics.yaml"


def domain_dirs(knowledge):
    return [p for p in sorted(knowledge.iterdir()) if p.is_dir() and not p.name.startswith(".")]


def load_topics(domain):
    """Return the topics list of a 分野. Raises ValueError when the file is malformed."""
    data = yaml.safe_load((domain / TOPICS_FILE).read_text(encoding="utf-8"))
    topics = data.get("topics") if isinstance(data, dict) else None
    if not isinstance(topics, list):
        raise ValueError("`topics:` のリストが無い")
    for i, t in enumerate(topics):
        if not isinstance(t, dict) or not t.get("slug") or not t.get("summary"):
            raise ValueError(f"topics[{i}] に slug と summary の両方が要る")
    return topics


def render(topics):
    lines = ["| トピック | 内容 |", "| --- | --- |"]
    lines += [f"| [{t['slug']}]({t['slug']}/README.md) | {t['summary']} |" for t in topics]
    return "\n".join(lines)


def apply(readme_text, topics):
    """Return README text with the marker section regenerated, or None if markers are missing."""
    start, end = readme_text.find(START), readme_text.find(END)
    if start < 0 or end < start:
        return None
    return readme_text[: start + len(START)] + "\n" + render(topics) + "\n" + readme_text[end:]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="書き換えずに、ずれている README を報告する")
    args = parser.parse_args()

    failed = False
    for domain in domain_dirs(ROOT / "knowledge"):
        readme = domain / "README.md"
        rel = readme.relative_to(ROOT).as_posix()
        try:
            topics = load_topics(domain)
        except (OSError, ValueError, yaml.YAMLError) as e:
            print(f"error: {domain.relative_to(ROOT).as_posix()}/{TOPICS_FILE}: {e}")
            failed = True
            continue
        text = readme.read_text(encoding="utf-8")
        new = apply(text, topics)
        if new is None:
            print(f"error: {rel}: マーカー {START} / {END} が無い")
            failed = True
        elif new != text:
            if args.check:
                print(f"error: {rel}: topics.yaml とずれている（`just index` で再生成する）")
                failed = True
            else:
                readme.write_text(new, encoding="utf-8")
                print(f"updated: {rel}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
