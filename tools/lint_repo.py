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
    - knowledge/{分野}/{単元}/{トピック}/ matches knowledge/curriculum.yaml (generated copy of the
      root learning/curriculum.yaml); 分野 and 単元 folders have only README.md
    - each トピック has README.md with frontmatter authors / created / updated
    - トピック files are README.md, NN-{slug}.md, QA.md, index.html and assets/ only
    - chapters (NN-{slug}.md): no frontmatter, line 1 is the only H1 outside code fences, then
      `対象: ` and `ゴール: ` lines; slugs are unique in the topic; an optional `## 用語` section is
      the last `## ` section and holds only `- **{語}**: {定義}` lines
    - トピック README has one `| 順番 | ドキュメント | 内容 |` table; its links match the
      NN-*.md files in file order; rows without a link start with （未執筆）(a topic with no
      chapter is unwritten)
    - the generated lists in knowledge/README.md, 分野 and 単元 READMEs match curriculum.yaml (tools/build_index.py)
    - warn: topics in knowledge/inbox/ (not yet registered in the root SSOT)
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
KNOWLEDGE_FILES = {"README.md", "AGENTS.md", "CLAUDE.md", build_index.CURRICULUM_FILE}
UNREGISTERED = "curriculum.yaml に無いフォルダ。新しいトピックは knowledge/inbox/ に置き、ルートの learning/curriculum.yaml に登録してから移す"
TOPIC_KEYS = ("authors", "created", "updated")
SCRATCH_STATUSES = {"open", "done"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".avif"}
LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
INLINE_CODE_RE = re.compile(r"`[^`]*`")
FENCE_RE = re.compile(r"^\s*(```|~~~)")
TOC_HEADER = "| 順番 | ドキュメント | 内容 |"
TOC_LINK_RE = re.compile(r"^\[[^\]]+\]\((?:\./)?(\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*\.md)\)$")
UNWRITTEN = "（未執筆）"
GLOSSARY = "## 用語"
GLOSSARY_ITEM_RE = re.compile(r"^- \*\*[^*]+\*\*: \S")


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
        try:
            domains = build_index.load_curriculum(knowledge)
        except (OSError, ValueError, yaml.YAMLError) as e:
            self.err(knowledge / build_index.CURRICULUM_FILE, 0, f"生成コピーが読めない（ルートで `just sync`）: {e}")
            return
        for path in self.children(knowledge):
            if path.is_file() and path.name not in KNOWLEDGE_FILES:
                self.err(path, 0, "knowledge/ 直下のファイルは README.md・AGENTS.md・CLAUDE.md・curriculum.yaml だけ")
        expected = {d["slug"]: d for d in domains}
        folders = [p for p in self.children(knowledge) if p.is_dir() and p.name != build_index.INBOX]
        for slug in [s for s in expected if not (knowledge / s).is_dir()]:
            self.err(knowledge / build_index.CURRICULUM_FILE, 0, f"分野 {slug} のフォルダが無い")
        for domain in folders:
            if domain.name not in expected:
                self.err(domain, 0, UNREGISTERED)
                continue
            self.check_level(domain, expected[domain.name]["units"], "単元")
            for unit in [p for p in self.children(domain) if p.is_dir()]:
                u = next((u for u in expected[domain.name]["units"] if u["slug"] == unit.name), None)
                if u is None:
                    continue
                self.check_level(unit, u["topics"], "トピック")
                for topic in [p for p in self.children(unit) if p.is_dir()]:
                    self.check_topic(topic)
        self.check_inbox(knowledge / build_index.INBOX)
        self.check_generated(domains, knowledge)

    def check_level(self, folder, entries, label):
        """分野 / 単元 folder: only README.md as a file, and sub-folders == curriculum entries."""
        for path in self.children(folder):
            if path.is_file() and path.name != "README.md":
                self.err(path, 0, f"{label}の親フォルダには README.md だけを置く")
        names = {p.name for p in self.children(folder) if p.is_dir()}
        slugs = [e["slug"] for e in entries]
        for slug in [s for s in slugs if s not in names]:
            self.err(folder, 0, f"{label} {slug} のフォルダが無い（curriculum.yaml にはある）")
        for name in sorted(names - set(slugs)):
            self.err(folder / name, 0, UNREGISTERED)

    def check_inbox(self, inbox):
        if not inbox.is_dir():
            return
        for path in self.children(inbox):
            if path.is_file():
                if path.name != "README.md":
                    self.err(path, 0, "inbox/ 直下には README.md とトピックフォルダだけを置く")
                continue
            self.warn(path, 0, "正本に未登録のトピック。ルートの learning/curriculum.yaml に登録して移す")
            self.check_topic(path)

    def check_generated(self, domains, knowledge):
        for readme, body, _ in build_index.targets(domains, knowledge):
            if not readme.exists():
                if readme.parent.is_dir():
                    self.err(readme, 0, "必須ファイル README.md が無い（`just index` で生成する）")
                continue
            text = readme.read_text(encoding="utf-8")
            new = build_index.apply(text, body)
            if new is None:
                self.err(readme, 0, f"マーカー {build_index.START} / {build_index.END} が無い")
            elif new != text:
                self.err(readme, 0, "一覧が curriculum.yaml とずれている（`just index` で再生成する）")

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
        chapters = sorted(p for p in self.children(topic) if p.is_file() and BODY_FILE.match(p.name))
        slugs = {}
        for chapter in chapters:
            self.check_chapter(chapter)
            slug = chapter.stem[3:]
            if slug in slugs:
                self.err(chapter, 0, f"章の slug が {slugs[slug]} と重なる（章 ID はトピック内で一意にする）")
            slugs.setdefault(slug, chapter.name)
        if readme.exists():
            self.check_toc(readme, [c.name for c in chapters])
        self.check_assets(topic)

    @staticmethod
    def outside_fences(lines):
        """Yield (line_no, line) for lines outside code fences."""
        in_fence = False
        for no, line in enumerate(lines, 1):
            if FENCE_RE.match(line):
                in_fence = not in_fence
                continue
            if not in_fence:
                yield no, line

    def check_chapter(self, path):
        lines = path.read_text(encoding="utf-8").splitlines()
        if not lines or not lines[0].startswith("# "):
            msg = "章に frontmatter は付けない。1行目を H1 にする" if lines and lines[0] == "---" else "1行目を H1（`# 章の表示名`）にする"
            self.err(path, 1, msg)
        for no, line in self.outside_fences(lines):
            if no > 1 and line.startswith("# "):
                self.err(path, no, "H1 は1行目の1つだけにする（節は `## `）")
        head = [(no, l) for no, l in enumerate(lines[1:], 2) if l.strip()][:2]
        for i, (prefix, label) in enumerate((("対象: ", "対象"), ("ゴール: ", "ゴール"))):
            if len(head) <= i or not head[i][1].startswith(prefix) or not head[i][1][len(prefix):].strip():
                self.err(path, head[i][0] if len(head) > i else 1,
                         f"「{label}: …」の行が無い。H1 の直後に「対象: …」「ゴール: …」をこの順で置く（knowledge/AGENTS.md「本文の書き方」）")
                break
        sections = [(no, l) for no, l in self.outside_fences(lines) if l.startswith("## ")]
        for k, (no, line) in enumerate(sections):
            if line.strip() != GLOSSARY:
                continue
            if k != len(sections) - 1:
                self.err(path, no, "`## 用語` は章の最後の `## ` 節にする")
                continue
            for item_no, item in enumerate(lines[no:], no + 1):
                if item.strip() and not GLOSSARY_ITEM_RE.match(item):
                    self.err(path, item_no, "`## 用語` の中身は `- **{語}**: {定義}` の行だけにする")

    def check_toc(self, readme, chapters):
        lines = readme.read_text(encoding="utf-8").splitlines()
        headers = [no for no, l in self.outside_fences(lines) if l.strip() == TOC_HEADER]
        if len(headers) != 1:
            self.err(readme, headers[1] if headers else 0,
                     f"目次の表（`{TOC_HEADER}`）を1つだけ置く（knowledge/AGENTS.md「README.md の本文」）")
            return
        linked = []
        for no, line in enumerate(lines[headers[0] + 1:], headers[0] + 2):
            if not line.startswith("|"):
                break
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) != 3:
                self.err(readme, no, "目次の行は「順番・ドキュメント・内容」の3列にする")
                continue
            if not cells[0].isdigit():
                self.err(readme, no, "目次の順番は数字にする")
            if m := TOC_LINK_RE.match(cells[1]):
                linked.append((no, m.group(1)))
            elif not cells[1].startswith(UNWRITTEN):
                self.err(readme, no, f"目次のドキュメント欄は章ファイルへのリンク1つか、{UNWRITTEN} で始まる予定にする")
        names = [name for _, name in linked]
        for name in sorted(set(chapters) - set(names)):
            self.err(readme, headers[0], f"目次の表に {name} の行が無い")
        for no, name in linked:
            if name not in chapters:
                self.err(readme, no, f"目次のリンク先 {name} が無い")
        if [n for n in names if n in chapters] != [c for c in chapters if c in names]:
            self.err(readme, headers[0], "目次の章はファイル名の順に並べる")
        if len(set(names)) != len(names):
            self.err(readme, headers[0], "目次の表に同じ章が2回ある")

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
