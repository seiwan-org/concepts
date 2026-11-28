---
type: Plan Step
status: implementing-done
---

# Step3: 構成ルールの検査スクリプトと justfile

## やること

- `tools/lint_repo.py` を作る（Python 標準ライブラリのみ。`uv run tools/lint_repo.py` で動く）。
- ルートに `justfile` を作り、`just lint` で lint と `plans/lint_plans.py` を両方実行する。
- ルート `AGENTS.md` に「作業の最後に `just lint` を実行する」を追記する。
- 分野ごとのトピック一覧を `knowledge/{分野}/topics.yaml` で管理する（SSOT）。`tools/build_index.py` がこれを読んで分野 `README.md` のマーカー区間（`<!-- topics:start -->` 〜 `<!-- topics:end -->`）を生成し、`just index` で実行する。lint は生成結果との差分を検査する。
- 既存の `knowledge/db/README.md` の一覧を `knowledge/db/topics.yaml` に移し、README はマーカー区間に置き換える。

### 検査項目

| 項目 | エラー / 警告 |
| --- | --- |
| ルート・`knowledge/`・`scratch/` に `AGENTS.md`・`CLAUDE.md` があり、`CLAUDE.md` が `@./AGENTS.md` の1行だけ | エラー |
| 分野・トピックの階層に `AGENTS.md`・`CLAUDE.md` が無い | エラー |
| 各トピックに `README.md` があり、frontmatter に `authors`・`created`・`updated` がある | エラー |
| トピック内の本文ファイル名が `NN-{slug}.md`（README・index.html・assets/ を除く） | エラー |
| 分野のトピックフォルダと `topics.yaml` の `topics[].slug` が過不足なく一致する。全分野が `knowledge/README.md` に載っている | エラー |
| 分野 `README.md` のマーカー区間が `topics.yaml` からの生成結果と一致する（ずれていたら `just index` を促す） | エラー |
| Markdown の相対リンクの先が存在する（`knowledge/`・`scratch/`・ルートの md） | エラー |
| `scratch/` 直下が `YYYY-MM/` だけで、メモに `author`・`date`・`status` がある | エラー |
| `scratch/` の月フォルダのうち、今月から2か月以上前のもの | 警告（見直しの合図。消すのは人の判断） |
| `assets/` の画像がどこからも参照されていない | 警告 |

## 読むべきファイル

### 手本のスクリプト

- `temp/AI/templates/core/learning-template/lint_learning_repo.py` — 必須ファイル表（`LAYOUT`）・リンク検査・`CLAUDE.md` 形式の検査の書き方。構造をほぼそのまま借りる
- `plans/lint_plans.py` — frontmatter の読み方と `path:line: メッセージ` の出力形式（形式をそろえる）

### ルール

- `knowledge/AGENTS.md`・`scratch/AGENTS.md`（ステップ1で作成）— 検査する規約の正本

## 触るファイル

- `tools/lint_repo.py`（新規）
- `tools/build_index.py`（新規）
- `knowledge/db/topics.yaml`（新規）・`knowledge/db/README.md`（変更。マーカー区間に置き換え）
- `justfile`（新規）
- `AGENTS.md`（変更。`just lint` の追記）
- `knowledge/AGENTS.md`（変更。「規約を変えたら `tools/lint_repo.py` も直す」を追記。「分野フォルダ」「書いた後」を「`topics.yaml` を編集して `just index`。README の一覧は手で直さない」に書き換え）

## 決定事項

- 出力は `path:line: メッセージ` の形式、エラーがあれば終了コード1。`--strict` で警告もエラーにする（`lint_plans.py` と同じ）。
- `temp/`・`plans/`・`.claude/` は検査しない（`plans/` は専用の lint がある）。
- トピック一覧の正本は分野ごとの `topics.yaml`（ユーザー回答）。全トピックを1ファイルに集めない（Step1 の決定と同じ理由）。
- `topics.yaml` の形は次のとおり。並び順は書いた順をそのまま README に出す。

  ```yaml
  topics:
    - slug: index            # トピックフォルダ名
      summary: インデックスの仕組み（B-Tree・カバリング・LSM-Tree・全文検索・ベクトル）
  ```

- YAML は PyYAML で読む。スクリプト先頭に PEP 723 のインライン依存（`# /// script` / `dependencies = ["pyyaml"]`）を書き、`uv run` で動かす。README の frontmatter も同じパーサで読む（簡易パーサは作らない）。

### 注意点／落とし穴

- 規約の正本は AGENTS.md、スクリプトはそれを写したもの。片方だけ変えるとずれるので、AGENTS.md 側に「変えたらスクリプトも」と書く（learning-template と同じ運用）。
- 移したノートで誤検知が出たら、ノートを直すかルールを直すかをユーザーに確認する。

### 着手前にユーザーに確認すること

- （確認済み）索引は `topics.yaml` を SSOT にして生成する。

## ルール更新ポイント

- `AGENTS.md`（このステップ）: 「作業の最後に `just lint`」。
- `knowledge/AGENTS.md`・`scratch/AGENTS.md`（このステップ）: 規約とスクリプトを対で更新する旨。

## 進め方

- **実行主体**: メインエージェント。
- **TODO化**: 「lint 本体」「索引生成（topics.yaml・build_index.py）」「justfile と AGENTS.md 追記」の2〜3項目。最後に移行済みのノートに対して `just lint` がエラー0で終わることを確認する。

## 実行中に判明した変更

- Step1 実行中（2026-11-28）: `knowledge/README.md` にトピック一覧を持たないことになった。索引の検査・生成の対象を分野 `README.md` に変えた（「やること」「決定事項」の表）。
- Step2 実行後（2026-11-28）: 既存ノートを `NN-{slug}.md` にそろえたので、ファイル名の検査はエラーに確定した。
- Step3 着手前（2026-11-28）: トピック一覧は分野ごとの `topics.yaml` を SSOT にして生成することに決定（ユーザー回答）。「やること」「検査項目」「触るファイル」「決定事項」を更新。YAML を読むため「依存を増やさない簡易パーサ」の方針を PyYAML（PEP 723）に変えた。
- Step3 実行（2026-11-28）: 表の項目に加え、分野・トピック・メモ名のケバブケース、分野フォルダに置けるファイル（README.md・topics.yaml）、scratch の `status` が open/done かも検査することにした。`scratch/AGENTS.md` の昇格手順も `topics.yaml` + `just index` に書き換えた。移行済みノートは `just lint` でエラー0・警告0。
