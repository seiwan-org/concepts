#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml"]
# ///
"""Generate the lists in knowledge/ READMEs from knowledge/curriculum.yaml.

Usage:
    uv run tools/build_index.py          # rewrite the generated sections (and create missing 単元 READMEs)
    uv run tools/build_index.py --check  # only report README files that are out of date

`knowledge/curriculum.yaml` is a generated copy of the root `learning/curriculum.yaml`
(rule: knowledge/AGENTS.md). Never edit it by hand; fix the root SSOT and run `just sync` there.

    repo: concepts
    domains:
      - slug: db
        title: データベース
        summary: ...                   # optional（分野の説明文。knowledge/README.md の一覧に出す）
        units:
          - slug: postgres
            title: PostgreSQL
            topics:
              - slug: mvcc
                title: PostgreSQL の MVCC の仕組み
                summary: ...
                requires: [concepts/...]   # optional

Generated sections (between `<!-- topics:start -->` and `<!-- topics:end -->`):
    knowledge/README.md                 -> 分野の一覧
    knowledge/{分野}/README.md          -> 単元ごとの見出しとトピックの表
    knowledge/{分野}/{単元}/README.md   -> トピックの表（ファイルごと生成。無ければ作る）
Everything appears in the order written in curriculum.yaml (= the recommended learning order).
tools/lint_repo.py imports this module to check that the READMEs and curriculum.yaml agree.
"""

import argparse
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
KNOWLEDGE = ROOT / "knowledge"
CURRICULUM_FILE = "curriculum.yaml"
INBOX = "inbox"
START = "<!-- topics:start -->"
END = "<!-- topics:end -->"
NOTE = "<!-- 一覧は curriculum.yaml（生成コピー）から `just index` で生成する。手で編集しない -->"


def load_curriculum(knowledge=KNOWLEDGE):
    """Return the list of domains. Raises ValueError when the file is malformed."""
    data = yaml.safe_load((knowledge / CURRICULUM_FILE).read_text(encoding="utf-8"))
    domains = data.get("domains") if isinstance(data, dict) else None
    if not isinstance(domains, list):
        raise ValueError("`domains:` のリストが無い")
    for d in domains:
        if not isinstance(d, dict) or not d.get("slug") or not isinstance(d.get("units"), list):
            raise ValueError("分野には slug と units が要る")
        for u in d["units"]:
            if not isinstance(u, dict) or not u.get("slug") or not isinstance(u.get("topics"), list):
                raise ValueError(f"{d['slug']} の単元には slug と topics が要る")
            for t in u["topics"]:
                if not isinstance(t, dict) or not t.get("slug") or not t.get("summary"):
                    raise ValueError(f"{d['slug']}/{u['slug']} のトピックには slug と summary が要る")
    return domains


def _requires(t):
    return "・".join(f"`{r}`" for r in t.get("requires", [])) or "—"


def render_root(domains):
    def line(d):
        text = f"- [{d['slug']}]({d['slug']}/README.md) — {d.get('title', '')}"
        return f"{text}: {d['summary']}" if d.get("summary") else text

    return "\n".join(line(d) for d in domains)


def render_domain(d):
    blocks = []
    for u in d["units"]:
        lines = [f"### [{u.get('title', u['slug'])}]({u['slug']}/README.md)", "", "| トピック | 内容 |", "| --- | --- |"]
        lines += [f"| [{u['slug']}/{t['slug']}]({u['slug']}/{t['slug']}/README.md) | {t['summary']} |" for t in u["topics"]]
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def render_unit(u):
    lines = ["| 順 | トピック | 内容 | 前提 |", "| --- | --- | --- | --- |"]
    lines += [
        f"| {i} | [{t['slug']}]({t['slug']}/README.md) | {t['summary']} | {_requires(t)} |"
        for i, t in enumerate(u["topics"], 1)
    ]
    return "\n".join(lines)


def unit_template(d, u):
    return (
        f"# {d['slug']}/{u['slug']}\n\n"
        f"[{d.get('title', d['slug'])}](../README.md)の単元「{u.get('title', u['slug'])}」。上から順に読む。\n\n"
        f"{NOTE}\n{START}\n{END}\n"
    )


def apply(readme_text, body):
    """Return README text with the marker section regenerated, or None if markers are missing."""
    start, end = readme_text.find(START), readme_text.find(END)
    if start < 0 or end < start:
        return None
    return readme_text[: start + len(START)] + "\n" + body + "\n" + readme_text[end:]


def targets(domains, knowledge=KNOWLEDGE):
    """Yield (readme path, rendered body, template or None) for every generated README."""
    yield knowledge / "README.md", render_root(domains), None
    for d in domains:
        yield knowledge / d["slug"] / "README.md", render_domain(d), None
        for u in d["units"]:
            yield knowledge / d["slug"] / u["slug"] / "README.md", render_unit(u), unit_template(d, u)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="書き換えずに、ずれている README を報告する")
    args = parser.parse_args()

    try:
        domains = load_curriculum()
    except (OSError, ValueError, yaml.YAMLError) as e:
        print(f"error: knowledge/{CURRICULUM_FILE}: {e}")
        return 1

    failed = False
    for readme, body, template in targets(domains):
        rel = readme.relative_to(ROOT).as_posix()
        if readme.exists():
            text = readme.read_text(encoding="utf-8")
        elif template is not None and readme.parent.is_dir():
            text = "" if args.check else template
        else:
            print(f"error: {rel}: 無い（分野・単元のフォルダが curriculum.yaml とずれている）")
            failed = True
            continue
        new = apply(text, body)
        if new is None:
            print(f"error: {rel}: マーカー {START} / {END} が無い")
            failed = True
        elif new != text:
            if args.check:
                print(f"error: {rel}: curriculum.yaml とずれている（`just index` で再生成する）")
                failed = True
            else:
                readme.write_text(new, encoding="utf-8")
                print(f"updated: {rel}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
