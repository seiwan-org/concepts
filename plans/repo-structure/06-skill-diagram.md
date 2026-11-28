---
type: Plan Step
status: implementing-done
---

# Step6: 自作スキル — 図解（writing-mermaid-diagrams を土台に改造）

## やること

- ステップ4で入れた `writing-mermaid-diagrams` を、このリポジトリ用の図解スキル（名前案: `diagram`）に作り替える。
- Mermaid の書き方（元のスキルの中身）は残し、次を足す。
  - **使い分けの判断基準**: Mermaid（構造・流れ・状態遷移など、テキストで保守したい図）／画像（概念のイメージ・比喩。`imagegen-cli` に任せる）／HTML（`index.html`。操作して挙動を確かめたいもの。例: `paging/index.html`）。
  - **置き場所**: 画像は `knowledge/{分野}/{トピック}/assets/`、HTML はトピック直下の `index.html`、Mermaid は本文に直接書く。scratch では画像・HTML を作らない（消す前提のため）かどうかは着手前にユーザーに確認する。
  - **このリポジトリの表示先**: GitHub と VS Code のプレビューで崩れないこと（元のスキルの環境差分の節から、この2つに関係する部分だけ残す）。
- 不要な部分（Claude Artifacts など、このリポジトリで使わない表示先の説明）を削る。
- `knowledge/AGENTS.md` の図解の記述をこのスキルへのリンクに差し替える。`plans/AGENTS.md`「導入先固有の運用」にスキル一覧を書き足す。

## 読むべきファイル

### 土台

- `.claude/skills/writing-mermaid-diagrams/SKILL.md` と同梱ファイル（ステップ4で導入）— 残す部分と削る部分を決める
- `.claude/skills/imagegen-cli/SKILL.md` — 画像を作るときに渡す前提（サイズ・スタイル・費用）。図解スキルからはこのスキルを呼ぶだけにし、中身は写さない

### 手本

- `knowledge/{分野}/paging/index.html`（ステップ2で移動）— HTML 図解の実例

## 触るファイル

- `.claude/skills/writing-mermaid-diagrams/` → `.claude/skills/diagram/`（改名・変更）
- `AGENTS.md`・`knowledge/AGENTS.md`（変更。図解の記述をリンクに）
- `plans/AGENTS.md`（変更。「導入先固有の運用」節にスキル一覧）
- `tools/lint_repo.py`（必要なら変更。`assets/` の検査を図解スキルの規約に合わせる）

## 決定事項

- 改名した時点で skill-tools の管理から外す（`skill-tools remove-skills` ではなく、manifest からの扱いを `--dry-run` で確かめてから決める。フォルダを消されないよう注意）。
- 元スキルの `requires_skills: tav-lit, tav-cli` は、このリポジトリに無いので記述を外すか、`web-lookup` に読み替える。
- SKILL.md の frontmatter に「writing-mermaid-diagrams v1.1.0 を元に改造」と残す（元の更新を後で取り込むときの目印）。

### 注意点／落とし穴

- `remove-skills` はフォルダごと消す。改名前に実行すると改造途中の内容が消えるので、順序に注意する。
- 図解スキルが画像生成を勝手に呼ぶと課金が発生する。「画像は依頼があるか、提案してユーザーが了承したときだけ」と明記する。

### 着手前にユーザーに確認すること

- スキル名（`diagram` でよいか）
- scratch で画像・HTML を作ってよいか

## ルール更新ポイント

- `knowledge/AGENTS.md`（このステップ）: 図解の使い分けはスキルを正本にし、AGENTS.md からはリンクだけにする。
- `plans/AGENTS.md`「導入先固有の運用」（このステップ）: 使えるスキル（`scratch-note`・`knowledge-topic`・`diagram`・`imagegen-cli`・`interactive-learning`）を一覧にする。

## 進め方

- **実行主体**: メインエージェント。削る部分・足す部分の案をユーザーに見せてから書き換える。
- **TODO化**: 「改名と管理外し」「内容の改造」「AGENTS.md の差し替え」の3項目。最後に1つのトピックで Mermaid 図を1つ描いて試す。

## 実行中に判明した変更

- Step1 実行中（2026-11-28）: ルート `AGENTS.md` にスキル一覧を置かないことになった。「やること」「ルール更新ポイント」からルート `AGENTS.md` を外した。
- Step6 実行（2026-11-28）: スキル名は `diagram`、scratch は Mermaid だけ（画像・HTML は作らない）とユーザー回答で確定。`scratch/AGENTS.md` にも1行足した。`remove-skills` はフォルダの無いエントリを扱えない（`--force` でも exit 4）ため、gitignore 済みの `.skill-tools/manifest.json` からエントリを直接外した。`lint_repo.py` は変更不要。README.md のスキル一覧と `knowledge-topic`・`scratch-note` の図解スキルへの参照も更新。
- 試用（2026-11-28）: `knowledge/db/postgres-mvcc/05-hot-update.md` §4 に非 HOT 更新の振り分けフローを1つ描き、mermaid-cli で描画を確認。試用で見つけた点をスキルに反映（ラベル内改行 `<br>` は可、エージェントは mermaid-cli＋手元の Chrome で PNG にして確認する）。
