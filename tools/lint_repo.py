#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml"]
# ///
"""Lint the layout rules of this repository (knowledge/ and scratch/).

Usage:
    uv run tools/lint_repo.py [--strict]

The rules are copied from AGENTS.md, knowledge/AGENTS.md and scratch/AGENTS.md.
Those files are the source of truth: when a rule changes there, change this script too.

Checks:
    - root / knowledge / scratch have AGENTS.md and CLAUDE.md; CLAUDE.md is only `@./AGENTS.md`
    - the first line of the root AGENTS.md links README.md
    - no AGENTS.md / CLAUDE.md below knowledge/ and scratch/
    - 分野 / トピック names are kebab-case; 分野 has only README.md and topics.yaml
    - each トピック has README.md with frontmatter authors / created / updated
    - トピック files are README.md, NN-{slug}.md, QA.md, index.html and assets/ only
    - topics.yaml slugs match the トピック folders; every 分野 is listed in knowledge/README.md
    - the marker section of each 分野 README matches topics.yaml (tools/build_index.py)
    - relative Markdown links resolve (root *.md, knowledge/, scratch/)
    - scratch/ holds only YYYY-MM/ folders; each memo has author / date / status
    - warn: scratch month folders two or more months before the current month
    - warn: images in assets/ that nothing references

`temp/`, `plans/` and `.claude/` are not checked (plans/ has plans/lint_plans.py).
Problems are printed as `path:line: message`.
Exit code 1 if any error. `--strict` also fails on warnings.
"""

import argparse
import datetime as dt
import re
import sys
from pathlib import Path
from urllib.parse import unquote

import yaml

import build_index

ROOT = Path(__file__).resolve().parent.parent
CLAUDE_BODY = "@./AGENTS.md"
RULE_FILES = ("AGENTS.md", "CLAUDE.md")
KEBAB = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
BODY_FILE = re.compile(r"^\d{2}-[a-z0-9]+(-[a-z0-9]+)*\.md$")
MONTH = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
TOPIC_EXTRA = {"README.md", "QA.md", "index.html", "assets"}
DOMAIN_FILES = {"README.md", build_index.TOPICS_FILE}
TOPIC_KEYS = ("authors", "created", "updated")
SCRATCH_STATUSES = {"open", "done"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".avif"}
LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
INLINE_CODE_RE = re.compile(r"`[^`]*`")
FENCE_RE = re.compile(r"^\s*(```|~~~)")


class Linter:
    def __init__(self, root, today):
        self.root, self.today = root, today
        self.errors, self.warnings = [], []

    def _fmt(self, path, line, msg):
        rel = path.relative_to(self.root).as_posix() if path != self.root else "."
        return f"{rel}:{line}: {msg}" if line else f"{rel}: {msg}"

    def err(self, path, line, msg):
        self.errors.append(self._fmt(path, line, msg))

    def warn(self, path, line, msg):
        self.warnings.append(self._fmt(path, line, msg))

    # --- helpers -----------------------------------------------------------

    def frontmatter(self, path):
        """Return the frontmatter dict, or None after reporting an error."""
        text = path.read_text(encoding="utf-8")
        match = re.match(r"^---\r?\n(.*?)\r?\n---", text, re.DOTALL)
        if not match:
            self.err(path, 1, "frontmatter が無い")
            return None
        try:
            data = yaml.safe_load(match.group(1))
        except yaml.YAMLError as e:
            self.err(path, 1, f"frontmatter が YAML として読めない: {e}")
            return None
        if not isinstance(data, dict):
            self.err(path, 1, "frontmatter が key: value の形になっていない")
            return None
        return data

    def check_date(self, path, data, key):
        if not isinstance(data.get(key), dt.date):
            self.err(path, 1, f"frontmatter の {key} は YYYY-MM-DD にする")

    @staticmethod
    def children(folder):
        return [p for p in sorted(folder.iterdir()) if not p.name.startswith(".")]

    # --- checks ------------------------------------------------------------

    def check_rule_files(self):
        if not (self.root / "README.md").exists():
            self.err(self.root, 0, "必須ファイル README.md が無い")
        for folder in (self.root, self.root / "knowledge", self.root / "scratch"):
            for name in RULE_FILES:
                if not (folder / name).exists():
                    self.err(folder, 0, f"必須ファイル {name} が無い")
            claude = folder / "CLAUDE.md"
            if claude.exists() and claude.read_text(encoding="utf-8").strip() != CLAUDE_BODY:
                self.err(claude, 1, f"CLAUDE.md の中身は `{CLAUDE_BODY}` の1行だけにする")
        agents = self.root / "AGENTS.md"
        if agents.exists():
            lines = [l for l in agents.read_text(encoding="utf-8").splitlines() if l.strip()]
            if not lines or "](README.md)" not in lines[0]:
                self.err(agents, 1, "AGENTS.md の冒頭の行で README.md を指す（共通ベースライン 1）")
        for top in ("knowledge", "scratch"):
            for name in RULE_FILES:
                for path in sorted((self.root / top).glob(f"*/**/{name}")):
                    self.err(path, 0, f"{name} はルート・knowledge/・scratch/ にだけ置く")

    def check_knowledge(self):
        knowledge = self.root / "knowledge"
        index_text = (knowledge / "README.md").read_text(encoding="utf-8") if (knowledge / "README.md").exists() else ""
        for domain in build_index.domain_dirs(knowledge):
            if not KEBAB.match(domain.name):
                self.err(domain, 0, "分野フォルダ名は英小文字のケバブケースにする")
            if f"]({domain.name}/README.md)" not in index_text:
                self.err(knowledge / "README.md", 0, f"分野 {domain.name} が分野の一覧に無い")
            for path in self.children(domain):
                if path.is_file() and path.name not in DOMAIN_FILES:
                    self.err(path, 0, "分野フォルダには README.md と topics.yaml だけを置く")
            topic_dirs = [p for p in self.children(domain) if p.is_dir()]
            for topic in topic_dirs:
                self.check_topic(topic)
            self.check_topic_index(domain, [p.name for p in topic_dirs])

    def check_topic(self, topic):
        if not KEBAB.match(topic.name):
            self.err(topic, 0, "トピックフォルダ名は英小文字のケバブケースにする")
        readme = topic / "README.md"
        if not readme.exists():
            self.err(topic, 0, "必須ファイル README.md が無い")
        elif (data := self.frontmatter(readme)) is not None:
            for key in TOPIC_KEYS:
                if key not in data:
                    self.err(readme, 1, f"frontmatter に {key} が無い")
            if "authors" in data and not (isinstance(data["authors"], list) and data["authors"]):
                self.err(readme, 1, "frontmatter の authors は1人以上の配列にする")
            for key in ("created", "updated"):
                if key in data:
                    self.check_date(readme, data, key)
        for path in self.children(topic):
            if path.name in TOPIC_EXTRA:
                if path.name == "assets" and not path.is_dir():
                    self.err(path, 0, "assets はフォルダにする")
                continue
            if path.is_file() and BODY_FILE.match(path.name):
                continue
            self.err(path, 0, "トピックに置けるのは README.md・NN-{slug}.md・QA.md・index.html・assets/ だけ")
        self.check_assets(topic)

    def check_assets(self, topic):
        assets = topic / "assets"
        if not assets.is_dir():
            return
        texts = "\n".join(
            p.read_text(encoding="utf-8")
            for p in topic.rglob("*")
            if p.is_file() and p.suffix in {".md", ".html"}
        )
        for image in sorted(assets.rglob("*")):
            if image.is_file() and image.suffix.lower() in IMAGE_EXT:
                if image.relative_to(topic).as_posix() not in unquote(texts):
                    self.warn(image, 0, "どこからも参照されていない画像")

    def check_topic_index(self, domain, folders):
        topics_file = domain / build_index.TOPICS_FILE
        if not topics_file.exists():
            self.err(domain, 0, f"必須ファイル {build_index.TOPICS_FILE} が無い")
            return
        try:
            topics = build_index.load_topics(domain)
        except (ValueError, yaml.YAMLError) as e:
            self.err(topics_file, 0, str(e))
            return
        slugs = [t["slug"] for t in topics]
        for slug in sorted({s for s in slugs if slugs.count(s) > 1}):
            self.err(topics_file, 0, f"slug {slug} が重複している")
        for slug in sorted(set(slugs) - set(folders)):
            self.err(topics_file, 0, f"slug {slug} のトピックフォルダが無い")
        for name in sorted(set(folders) - set(slugs)):
            self.err(topics_file, 0, f"トピック {name} が topics.yaml に無い")

        readme = domain / "README.md"
        if not readme.exists():
            self.err(domain, 0, "必須ファイル README.md が無い")
            return
        text = readme.read_text(encoding="utf-8")
        new = build_index.apply(text, topics)
        if new is None:
            self.err(readme, 0, f"マーカー {build_index.START} / {build_index.END} が無い")
        elif new != text:
            self.err(readme, 0, "トピック一覧が topics.yaml とずれている（`just index` で再生成する）")

    def check_scratch(self):
        scratch = self.root / "scratch"
        oldest_ok = (self.today.year * 12 + self.today.month - 1) - 1  # 前月まではOK
        for path in self.children(scratch):
            if path.name in RULE_FILES:
                continue
            m = MONTH.match(path.name)
            if not (path.is_dir() and m):
                self.err(path, 0, "scratch/ 直下には YYYY-MM/ フォルダだけを置く")
                continue
            if int(m.group(1)) * 12 + int(m.group(2)) - 1 < oldest_ok:
                self.warn(path, 0, "2か月以上前の月フォルダ。メモごとに昇格か削除かを見直す")
            for memo in self.children(path):
                if memo.is_dir():
                    name, target = memo.name, memo / "README.md"
                else:
                    name, target = memo.stem, memo
                    if memo.suffix != ".md":
                        self.err(memo, 0, "メモは {slug}.md か {slug}/README.md にする")
                        continue
                if not KEBAB.match(name):
                    self.err(memo, 0, "メモの名前は英小文字のケバブケースにする")
                if not target.exists():
                    self.err(memo, 0, "フォルダにしたメモには README.md を置く")
                    continue
                data = self.frontmatter(target)
                if data is None:
                    continue
                for key in ("author", "date", "status"):
                    if key not in data:
                        self.err(target, 1, f"frontmatter に {key} が無い")
                if "date" in data:
                    self.check_date(target, data, "date")
                if "status" in data and data["status"] not in SCRATCH_STATUSES:
                    self.err(target, 1, "frontmatter の status は open か done にする")

    def check_links(self):
        files = sorted(self.root.glob("*.md"))
        for top in ("knowledge", "scratch"):
            files += sorted((self.root / top).rglob("*.md"))
        for path in files:
            in_fence = False
            for no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if FENCE_RE.match(line):
                    in_fence = not in_fence
                    continue
                if in_fence:
                    continue
                for target in LINK_RE.findall(INLINE_CODE_RE.sub("", line)):
                    if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith("#"):
                        continue
                    resolved = (path.parent / unquote(target.split("#", 1)[0])).resolve()
                    if not resolved.exists():
                        self.err(path, no, f"リンク切れ: {target}")

    def run(self):
        self.check_rule_files()
        if (self.root / "knowledge").is_dir():
            self.check_knowledge()
        if (self.root / "scratch").is_dir():
            self.check_scratch()
        self.check_links()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--strict", action="store_true", help="警告でも失敗扱いにする")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    linter = Linter(ROOT, dt.date.today())
    linter.run()
    for line in linter.warnings:
        print(f"warn : {line}")
    for line in linter.errors:
        print(f"error: {line}")
    print(f"lint_repo: {len(linter.errors)} error(s), {len(linter.warnings)} warning(s)")
    return 1 if linter.errors or (args.strict and linter.warnings) else 0


if __name__ == "__main__":
    sys.exit(main())
