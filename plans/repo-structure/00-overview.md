---
type: Plan
status: implementing-done
---

## 実装ステータス

- [x] [01-root-rules.md](01-root-rules.md) — ルート・knowledge/・scratch/ のルールと索引を作る
- [x] [02-migrate-content.md](02-migrate-content.md) — maikuma/・sekishiro/ の既存ノートを新構成へ移す
- [x] [03-lint.md](03-lint.md) — 構成ルールの検査スクリプトと justfile
- [x] [04-install-skills.md](04-install-skills.md) — 既製スキルの導入と .agents/skills のシンボリックリンク
- [x] [05-skill-note-and-topic.md](05-skill-note-and-topic.md) — 自作スキル: メモ作成（scratch）・解説トピック作成（knowledge）
- [x] [06-skill-diagram.md](06-skill-diagram.md) — 自作スキル: 図解（writing-mermaid-diagrams を土台に改造）

# リポジトリ構成の統一とエージェント運用の整備 - 概要

## 要件

- このリポジトリには2つの役割がある。両方をフォルダ構造で分ける。
  - **長期の参考書**: 何度も読み返す解説。`knowledge/{分野}/{トピック}/` に置く。
  - **短期の勉強メモ**: 気になったことの書き留め。古くなったら消す。`scratch/{YYYY-MM}/` に置く。
- 人ごとのフォルダ（`maikuma/`・`sekishiro/`）はやめて、トピックごとに1か所へまとめる。誰が書いたかは frontmatter の `authors` に残す。
- エージェントの作業手順とファイルの探し方を AGENTS.md にそろえ、トピックが増えても同じやり方で探せるようにする（参考: `temp/AI/templates/core/learning-template`）。
- このリポジトリ専用のスキルを作る。既製スキルは、そのまま入れるもの（`imagegen-cli`・`interactive-learning`）と、入れてから改造するもの（`writing-mermaid-diagrams` → 図解スキル）に分ける。
- スキルは `.claude/skills/` に置き、`.agents/skills` をそこへのシンボリックリンクにして他のエージェントからも使えるようにする。

## 目標の構成

```text
/
├── README.md            # 人向けの入口（このリポジトリの使い方）
├── AGENTS.md            # 全体ルールの正本（探し方・置き場所の決め方・ガードレール）
├── CLAUDE.md            # `@./AGENTS.md` の1行だけ
├── justfile             # lint・index などのコマンド
├── knowledge/           # 長期の参考書
│   ├── AGENTS.md        # トピックの書き方（README 目次・番号付きファイル・assets/）
│   ├── CLAUDE.md
│   ├── README.md        # 分野の一覧（トピックは書かない）
│   └── {分野}/          # db, network, os ... 必要になったら作る
│       ├── topics.yaml  # この分野のトピック一覧（SSOT）
│       ├── README.md    # トピック一覧は topics.yaml から生成
│       └── {トピック}/
│           ├── README.md        # 目次・対象読者・ゴール（frontmatter に authors など）
│           ├── NN-{slug}.md     # 本文。番号は読む順
│           ├── index.html       # 任意。触って動かせる図解
│           └── assets/          # 任意。画像
├── scratch/             # 短期メモ。月ごとに手で見直して消す
│   ├── AGENTS.md
│   ├── CLAUDE.md
│   └── YYYY-MM/
│       └── {slug}.md    # 長くなったら {slug}/ フォルダにしてよい
├── tools/               # lint などのスクリプト
├── plans/               # 導入済みのプラン運用（変更しない）
├── .claude/skills/      # スキルの実体
└── .agents/skills -> ../.claude/skills
```

## 実装ステップ

1. [01-root-rules.md](01-root-rules.md) — ルールと索引の骨組みを作る。ほかのステップはすべてこれに従う。
2. [02-migrate-content.md](02-migrate-content.md) — 既存ノートを `git mv` で移し、リンクを直す。ステップ1のルールが実際のノートで回るか試すことも兼ねる。
3. [03-lint.md](03-lint.md) — ステップ1のルールを機械的に検査する。移したノートで誤検知がないか確かめる。
4. [04-install-skills.md](04-install-skills.md) — skill-tools で既製スキルを入れる。ステップ6の土台もここで入れる。
5. [05-skill-note-and-topic.md](05-skill-note-and-topic.md) — ステップ1のルールとステップ3の lint を呼ぶ形で書く。
6. [06-skill-diagram.md](06-skill-diagram.md) — ステップ4で入れた `writing-mermaid-diagrams` を書き換える。

## 主要な決定事項

| 決定 | 理由 |
| --- | --- |
| 長期は `knowledge/`、短期は `scratch/` とトップフォルダで分ける | フォルダ名を見るだけで、残すものか消すものかがわかる。frontmatter で分けると見た目で区別できない（ユーザー回答） |
| 人別フォルダをやめ、トピック中心にする。書いた人は `authors` に入れる | 同じトピックが2か所にできるのを防ぎ、探す場所を1つにする（ユーザー回答） |
| `knowledge/` は 分野/トピック の2段 | トピックが数十件になっても索引を分けて持てる（ユーザー回答） |
| トピックの一覧は分野の `README.md` だけに置く。`knowledge/README.md` は分野の一覧だけ | 全トピックの表を1か所に持つとすぐ破綻する（Step1 実行中のユーザー指摘） |
| `scratch/` は `YYYY-MM/` の月フォルダで、手で消す | 仕組みは最小限にする。見直しは月単位で足りる（ユーザー回答） |
| 画像は各トピックの `assets/`、HTML 図解はトピック直下の `index.html` | トピックごと移動・削除してもリンクが切れない（ユーザー回答） |
| AGENTS.md は ルート・`knowledge/`・`scratch/` の3か所だけ。分野・トピックには置かない | ルールが散らばると、どれが優先か曖昧になる（learning-template の方針）。分野・トピックには人向けの README だけ置く |
| `CLAUDE.md` はどの階層でも `@./AGENTS.md` の1行だけ | 正本を1つにする（learning-template の方針） |
| スキルの実体は `.claude/skills/`、`.agents/skills` はそこへのシンボリックリンク | 管理箇所を1つにしたまま、Codex など他のエージェントからも使えるようにする（ユーザー回答） |
| 既製スキルは skill-tools で入れ、`.skill-tools/manifest.json` は gitignore する | manifest にローカルの絶対パスが入るため（skill-tools の注意事項） |
| `plans/` の中身は変更しない。ルートの AGENTS.md からは参照しない | ルート AGENTS.md は knowledge/scratch の運用ルールに絞る。プランやスキルの話を混ぜない（Step1 実行中のユーザー指摘） |
| ルート AGENTS.md にスキル一覧を置かない | 同上。スキルは `.claude/skills/` から自動で見つかる |
| 昇格（scratch → knowledge）用のスキルは作らない。手順は `scratch/AGENTS.md` に書く | ユーザーが自作スキルの対象に選ばなかった。必要になったら足す |
| `paging` は分野 `db` に置く。maikuma 側のファイル名は `NN-{slug}.md` にそろえる。`authors` は git の author 名 | 分野を増やさずに済む。読む順がファイル名でわかる（Step2 着手前のユーザー回答） |
| `imagegen-cli` はコミットし、CLI と API キーは使う人だけ用意する（README に明記） | 使えない人はそのスキルが使えないだけで、ほかに影響しない（Step4 着手前のユーザー回答） |
| 分野 README のトピック一覧は `knowledge/{分野}/topics.yaml` を SSOT にし、README へは生成する | 手で書く一覧は古くなりやすい。lint で README とのずれを検出できる（Step3 着手前のユーザー回答） |

## 未確定事項（実行前・実行中に確認する）

- なし（[04] の imagegen の扱いは決定済み。「主要な決定事項」参照）

## 変更/新規ファイル一覧

（各ファイルの役割・読むべきファイルは各ステップを参照）

### 新規

- `AGENTS.md` / `CLAUDE.md` / `justfile`
- `knowledge/AGENTS.md` / `knowledge/CLAUDE.md` / `knowledge/README.md` / `knowledge/{分野}/README.md`
- `scratch/AGENTS.md` / `scratch/CLAUDE.md`
- `tools/lint_repo.py` / `tools/build_index.py`
- `knowledge/{分野}/topics.yaml`
- `.claude/skills/imagegen-cli/` / `.claude/skills/interactive-learning/` / `.claude/skills/writing-mermaid-diagrams/`（ステップ6で改名・改造）
- `.claude/skills/scratch-note/` / `.claude/skills/knowledge-topic/`
- `.agents/skills`（シンボリックリンク）

### 変更

- `README.md`（入口に書き換え）
- `.gitignore`（`.skill-tools/` を追加）

### 移動（中身はリンク修正のみ）

- `maikuma/20261128/*` → `knowledge/db/*`
- `sekishiro/Postgres/*`・`sekishiro/paging/*` → `knowledge/db/*`

## ルール更新ポイント

- `AGENTS.md`（ステップ1, 新規）: 全体ルール。役割・置き場所の決め方・探し方・書いた後に更新するもの・ガードレール。
- `knowledge/AGENTS.md`・`scratch/AGENTS.md`（ステップ1, 新規）: それぞれの書き方。ステップ2で実際のノートを移したときに合わない点があれば、その場で直す。
- `AGENTS.md`（ステップ3）: 「作業の最後に `just lint` を実行する」を追記。
- `plans/AGENTS.md`「導入先固有の運用」節（ステップ6の後）: このリポジトリで使えるスキルを書き足す。

## 進め方

- **TODO化**: 実装ステップの各項目を1つの TODO にする。1ステップ＝1コミットを目安にする。
- **確認**: 未確定事項は該当ステップに着手する前にユーザーに聞く。ステップの途中で好みが分かれる判断（文面・命名・粒度）が出たら、その都度聞いてから進める。

## 実行中に判明した変更

- Step1（2026-11-28）: `knowledge/README.md` は分野一覧だけにし、ルート `AGENTS.md` にプラン・スキルの話を置かないことにした。「目標の構成」「主要な決定事項」「ルール更新ポイント」と Step3〜6 を更新。
- Step2（2026-11-28）: 未確定事項のうち Step2 の3件を決定し、「主要な決定事項」に追記。`todo.md` は削除。Step3 のファイル名検査はエラー扱いに確定。
- Step3 着手前（2026-11-28）: 分野 README のトピック一覧は `knowledge/{分野}/topics.yaml` を SSOT にして `just index` で生成することに決定。「目標の構成」「主要な決定事項」「変更/新規ファイル一覧」を更新。
- Step3（2026-11-28）: `tools/lint_repo.py`・`tools/build_index.py`・`justfile` を作成。検査項目を少し足した（詳細は 03-lint.md「実行中に判明した変更」）。Step5 のスキルは `just index`・`just lint` を呼ぶ。
- Step4（2026-11-28）: 未確定事項（imagegen の扱い）を決定し、「主要な決定事項」に追記。3スキル・`.agents/skills` シンボリックリンク・`.gitignore`・README を計画どおり作成。
- Step5（2026-11-28）: `scratch-note`・`knowledge-topic` を作成し、1件ずつ試用して直した。試用の成果（`scratch/2026-11/postgres-hot-update.md`・`knowledge/db/postgres-mvcc/05-hot-update.md`）は残す。詳細は 05-skill-note-and-topic.md「実行中に判明した変更」。
- Step6（2026-11-28）: `writing-mermaid-diagrams` を `diagram` に改名・改造し、skill-tools の管理から外した。scratch では Mermaid だけを使うことに決定。完了記録は [progress/99-completion.md](progress/99-completion.md)。
