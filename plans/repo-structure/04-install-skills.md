---
type: Plan Step
status: implementing-done
---

# Step4: 既製スキルの導入と .agents/skills のシンボリックリンク

## やること

- skill-tools で次の3つを `.claude/skills/` へ入れる。
  - `imagegen-cli` — そのまま使う
  - `interactive-learning` — そのまま使う
  - `writing-mermaid-diagrams` — ステップ6で図解スキルに改造する土台
- `.agents/skills` を `../.claude/skills` へのシンボリックリンクとして作り、コミットする。
- `.gitignore` に `.skill-tools/` を足す。
- `README.md` に、入れたスキルと前提条件（imagegen の CLI と API キー）を書く。ルート `AGENTS.md` にはスキル一覧を置かない（Step1 で決定）。

## 読むべきファイル

### 導入の手順

- skill-tools-cli スキル — `install-skills` の `--dry-run`・配置先・manifest の扱い
- 各スキルの `SKILL.md` frontmatter の `meta.requires_*` — 前提となる CLI・環境変数
  - `imagegen-cli`: `imagegen` CLI（`uv tool install --editable tools/llm/imagegen`、AI リポジトリ側で実行）と `OPENAI_API_KEY` か `GEMINI_API_KEY`
  - `interactive-learning`: Python 3.11 以上のみ
  - `writing-mermaid-diagrams`: `tav-lit`・`tav-cli` に任意で依存（無くても大半は使える）

### 実行推奨コマンド

- `skill-tools install-skills imagegen-cli interactive-learning writing-mermaid-diagrams --dry-run`
- `skill-tools config show` — source が `/Users/seiwan/C/AI` の local になっていること

## 触るファイル

- `.claude/skills/imagegen-cli/`・`.claude/skills/interactive-learning/`・`.claude/skills/writing-mermaid-diagrams/`（新規。skill-tools がコピー）
- `.agents/skills`（新規。シンボリックリンク）
- `.gitignore`（変更）
- `README.md`（変更。スキルと前提条件）

## 決定事項

- `.skill-tools/manifest.json` はコミットしない（ローカルの絶対パスが入る）。そのため Se4ki6 さん側では `update-skills` が使えず、スキルの更新は seiwan 側で行ってコミットする運用になる。
- シンボリックリンクは相対パスで張る（`ln -s ../.claude/skills .agents/skills`）。clone 先の場所に依存しないようにする。

### 注意点／落とし穴

- `writing-mermaid-diagrams` はステップ6で書き換えるため、以後 `update-skills` で上書きしない。ステップ6で名前を変え、skill-tools の管理から外す。
- `imagegen-cli` は課金が発生する。ルート `AGENTS.md` のガードレール（依頼があるときだけ）とそろえる。
- Windows で clone するとシンボリックリンクがただのテキストファイルになることがある。2人とも Mac なら問題ないが、README に一言書く。

- imagegen を使えない人がいる場合は、スキルはコミットしたまま README に「使う人だけ CLI と API キーを用意する」と書く（着手前のユーザー回答）。

## ルール更新ポイント

- なし（ルート `AGENTS.md` にはスキル一覧を置かない。使えるスキルの一覧はステップ6で `plans/AGENTS.md`「導入先固有の運用」にまとめる）。

## 進め方

- **実行主体**: メインエージェント。
- **TODO化**: 「dry-run 確認 → install」「シンボリックリンクと .gitignore」「README 追記」の3項目、1コミット。

## 実行中に判明した変更

- Step1 実行中（2026-11-28）: ルート `AGENTS.md` にスキル一覧を置かないことになった。「やること」「触るファイル」「ルール更新ポイント」から AGENTS.md への追記を外した。
- Step4（2026-11-28）: 計画どおり3スキルを導入。`interactive-learning` は学習記録を `~/.interactive-learning/` に保存しリポジトリを汚さないことを確認し、README の表に書き添えた。
