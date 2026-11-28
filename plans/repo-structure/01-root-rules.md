---
type: Plan Step
status: implementing-done
---

# Step1: ルート・knowledge/・scratch/ のルールと索引を作る

## やること

- ルートに `AGENTS.md`（正本）・`CLAUDE.md`（`@./AGENTS.md` の1行）を作り、`README.md` を人向けの入口に書き換える。
- `knowledge/` と `scratch/` に、それぞれ `AGENTS.md`・`CLAUDE.md` を置く。`knowledge/README.md`（分野の一覧。トピックは書かない）も作る。
- この時点では中身の移動はしない（ステップ2）。分野一覧にはステップ2で作る予定の `db` だけを書く。

### ルート `AGENTS.md` に書く節

| 節 | 内容 |
| --- | --- |
| このリポジトリの役割 | 長期の参考書（`knowledge/`）と短期メモ（`scratch/`）の2つ。どちらに置くかの判断基準 |
| 置き場所の決め方 | 「何度も読み返す・体系立てて書く → knowledge」「気になったことの書き留め・調べかけ → scratch」。迷ったら scratch に置き、後で昇格する |
| 探し方 | まず `knowledge/README.md`（分野の一覧）→ 該当分野の `README.md` → トピックの `README.md` の順に辿る。無関係なトピックは開かない。全文検索は `rg` を `knowledge/` と `scratch/` に絞って使う |
| 書いた後に更新するもの | トピックの増減は分野 `README.md`、分野の増減は `knowledge/README.md`。ステップ3で `just lint` を追記 |
| ガードレール | 他の人が書いたトピックを大きく書き換えるときは先に確認する。`temp/` は参照専用で編集しない。外部サービスへの課金を伴う操作（画像生成など）は依頼があるときだけ |

### `knowledge/AGENTS.md` に書く節

- 分野フォルダの作り方（名前は英小文字のケバブケース。既存の分野に入らないときだけ新設し、`knowledge/README.md` に追加）。
- トピックの必須ファイル: `README.md`（frontmatter と目次）。本文は `NN-{slug}.md`（読む順の番号）。1ファイルで足りるトピックは `README.md` だけでよい。
- トピック `README.md` の frontmatter: `authors`（GitHub ユーザー名などの配列）・`created`・`updated`。値の形式はステップ3の lint と合わせる。
- 本文の書き方: 冒頭に「対象」「ゴール」を書く（既存の maikuma 側ノートの形式を採用）。関連トピックへは相対リンクで張る。
- 図解: 画像は `assets/`、触って動かせる図解は `index.html`。使い分けはステップ6の図解スキルを参照。
- 既存トピックへの追記と新規トピックの境目: 同じ README の目次に自然に並ぶなら追記、別の「対象」「ゴール」になるなら新規。

### `scratch/AGENTS.md` に書く節

- 置き方: `scratch/YYYY-MM/{slug}.md`。月は書いた月。長くなったら `{slug}/` フォルダにしてよい。
- frontmatter: `author`・`date`・`status`（`open` = 調べかけ / `done` = 一段落）。形式は lint と合わせる。
- 見直し: 月が変わったら、前々月以前のフォルダを見て「昇格（knowledge へ移す）／削除」を決める。削除しても git の履歴には残る。見直しは人が判断し、エージェントは勝手に消さない。
- 昇格の手順: knowledge の既存トピックへ追記するか、新規トピックにするかを決め、scratch 側のファイルは消す。

## 読むべきファイル

### ルールの書き方の手本

- `temp/AI/templates/core/learning-template/guides/03-agent-instructions.md` — 階層ごとに AGENTS.md に何を書くか、探索範囲を絞る指示の書き方
- `temp/AI/templates/core/learning-template/references/AGENTS.md`・`references/reading/AGENTS.md` — 実際の文面の粒度
- `temp/AI/templates/core/knowledge-vault/guides/04-lifecycle.md` — 終わったものを消す・圧縮する考え方（scratch の見直し手順に使う）

### 既存ノートの形式（knowledge の書き方を決めるため）

- `maikuma/20261128/postgres-mvcc/README.md`・`postgres-mvcc-basics.md` 冒頭 — 「対象」「ゴール」の書き方
- `sekishiro/paging/README.md` — 目次の表と `index.html` の紹介の書き方

### 導入済みのプラン運用


## 触るファイル

- `AGENTS.md`（新規）
- `CLAUDE.md`（新規）
- `README.md`（変更）— 「概念勉強」1行から、役割の説明と `knowledge/`・`scratch/` への入口に
- `knowledge/AGENTS.md`・`knowledge/CLAUDE.md`・`knowledge/README.md`（新規）
- `scratch/AGENTS.md`・`scratch/CLAUDE.md`（新規）

## 決定事項

- AGENTS.md には `@` import を書かない（Claude Code 以外は読めない）。他のファイルは通常のリンクで指す。
- ルート `AGENTS.md` は短く保つ（目安 80 行以内）。細かい書き方は `knowledge/AGENTS.md`・`scratch/AGENTS.md` に分ける。サブフォルダの AGENTS.md はルートで作業するエージェントに自動では読まれないので、ルートに「knowledge で書くときは `knowledge/AGENTS.md` を読む」と明記する。
- frontmatter の項目は最小限にする（増やすと書かれなくなる）。tags は入れない（分野フォルダで足りる）。

### 注意点／落とし穴

- 文面は好みが出るので、3ファイルの下書きができた時点で一度ユーザーに見せる。
- 分野 README のトピック一覧とフォルダ名がずれやすい。ステップ3の lint で検査する前提にする。

## ルール更新ポイント

- このステップ自体がルールファイルの新規作成。ステップ2で合わない点が見つかったら、このステップで作ったファイルを直す。

## 進め方

- **実行主体**: メインエージェント。文面はユーザーとやり取りしながら決める。
- **TODO化**: 「ルート3ファイル」「knowledge/ 3ファイル」「scratch/ 2ファイル」の3項目。

## 実行中に判明した変更

- ユーザー指摘（2026-11-28）: `knowledge/README.md` は分野一覧だけにし、トピック一覧は分野 `README.md` に置く（全トピックの表はすぐ破綻する）。ルート `AGENTS.md` から「プラン」「スキル」の節を外した。「やること」「ルート AGENTS.md に書く節」「読むべきファイル」「注意点」を更新。ルート `README.md` の分野表も同じ理由で外した。
