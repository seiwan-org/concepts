---
type: Plan Step
status: implementing-done
---

# Step2: 既存ノートを新しい構成へ移す

## やること

- `maikuma/` と `sekishiro/` の中身を `git mv` で `knowledge/` へ移し、相対リンクを直す。
- 各トピックの `README.md` に frontmatter（`authors` など）を付け、索引（`knowledge/README.md`・分野 `README.md`）に載せる。
- 空になった `maikuma/`・`sekishiro/` を消す。
- 移した結果、ステップ1のルールが合わない点があれば `knowledge/AGENTS.md` を直す。

### 移動先

| 移動元 | 移動先 | authors |
| --- | --- | --- |
| `maikuma/20261128/db-index/` | `knowledge/db/index/`（`db-index-basics.md` → `01-basics.md` のように番号付きへ改名） | seiwan |
| `maikuma/20261128/postgres-lock/` | `knowledge/db/postgres-lock/` | seiwan |
| `maikuma/20261128/postgres-mvcc/` | `knowledge/db/postgres-mvcc/` | seiwan |
| `sekishiro/Postgres/PostgreSQLのすごい機能.md` | `knowledge/db/postgres-features/README.md` | Se4ki6 |
| `sekishiro/paging/` | `knowledge/db/paging/` | Se4ki6 |
| `sekishiro/paging/todo.md` | 削除（paging トピック自体がその内容をまとめた結果のため） | Se4ki6 |

`authors` は git の author 名（`seiwan`・`Se4ki6`）で書く（ユーザー回答）。

## 読むべきファイル

### 移動元の目次とリンク

- 各トピックの `README.md` — 目次の形式
- `rg -n '\]\((?!http)' maikuma sekishiro` 相当で相対リンクを洗い出す。トピックをまたぐリンク（例: `postgres-mvcc-vs-innodb.md` → `../db-index/db-index-covering.md`）がある

### ルール

- `knowledge/AGENTS.md`（ステップ1で作成）— ファイル名・frontmatter の規約

## 触るファイル

- `maikuma/**`・`sekishiro/**`（移動。中身はリンクと frontmatter のみ変更）
- `knowledge/db/README.md`（新規。ほかの分野を作るならその README も）
- `knowledge/README.md`（変更。索引に追加）
- `knowledge/AGENTS.md`（必要なら変更）

## 決定事項

- 移動は `git mv` で行い、移動だけのコミットとリンク修正のコミットを分ける（git が rename として追えるようにする）。
- 本文の内容は書き換えない。直すのはリンク・frontmatter・（そろえる場合は）ファイル名だけ。
- `db-index` は分野 `db` の下なので `index` に短くする。

### 注意点／落とし穴

- Se4ki6 さんがブランチ `sekishiro` で同じファイルを編集中だと、マージ時に衝突する。作業後に移動先を伝える（ユーザー回答: 両方移動してよい、伝えるのは作業後）。
- maikuma 側のファイル名を `NN-{slug}.md` に変える場合、README の目次とトピックをまたぐリンクの両方を直す。番号の順は README の目次の順（基礎 → エッジケース → 発展 → 比較）に合わせる。
- `index.html` 内に相対パスの参照があれば一緒に直す。

### 着手前にユーザーに確認すること

- `paging` の分野（`db` / `system-design` / その他）
- maikuma 側のファイル名を番号付きにそろえるか
- `todo.md` の扱い
- `authors` の表記

## ルール更新ポイント

- `knowledge/AGENTS.md`: 実際に移して合わなかった規約があれば、このステップの中で直す。

## 進め方

- **実行主体**: メインエージェント。移動先の確認をユーザーと済ませてから実行する。
- **TODO化**: 「移動（git mv）」「リンク・frontmatter 修正」「索引更新」の3項目。それぞれ1コミット。

## 実行中に判明した変更

- 2026-11-28: 着手前の確認で、paging は `db`、maikuma 側は `NN-{slug}.md`（トピック名の接頭辞を外す）、`todo.md` は削除、`authors` は git の author 名に決定。「移動先」の表に反映。
- 2026-11-28: `db-index/README.md` は見出しだけで目次がなかったため、`knowledge/AGENTS.md` の形（説明＋目次の表）で目次を作った。maikuma 側の他の README も同じ形にそろえた。`knowledge/AGENTS.md` の規約は変更不要だった。
