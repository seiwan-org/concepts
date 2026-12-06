分野の一覧は [README.md](README.md) を参照。全体ルールはルートの [AGENTS.md](../AGENTS.md)。

# knowledge の書き方

長期の参考書を置く。構成は `knowledge/{分野}/{トピック}/` の2段。

## 分野フォルダ

- 名前は英小文字のケバブケース（例: `db`・`network`・`os`）。
- 既存の分野に入らないときだけ新設する。新設したら [README.md](README.md) の分野一覧に1行足す。
- 分野フォルダには `topics.yaml`（トピック一覧の正本）と `README.md` だけを置く。AGENTS.md・CLAUDE.md は置かない。
- `README.md` のトピック一覧は `<!-- topics:start -->` 〜 `<!-- topics:end -->` の間に `just index` で生成する。手で直さない。

`topics.yaml` の形（並び順がそのまま README の一覧の順になる）:

```yaml
topics:
  - slug: index            # トピックフォルダ名
    summary: インデックスの仕組み（B-Tree・カバリング・LSM-Tree・全文検索・ベクトル）
```

## トピックフォルダ

名前は英小文字のケバブケース。中身は次のとおり。

```text
{トピック}/
├── README.md        # 必須。frontmatter・目次
├── NN-{slug}.md     # 本文。NN は読む順の2桁番号（01, 02, ...）
├── QA.md            # 任意。読んだ人の質問と回答のログ
├── index.html       # 任意。触って動かせる図解
└── assets/          # 任意。画像
```

- 1ファイルで足りるトピックは `README.md` だけでよい。
- `QA.md` は、読んだ人の質問と AI の回答を残す場所。新しい質問は末尾に追記し、回答から関係する本文の節へリンクする。本文の誤り・不足が分かったら本文も直す。理由: 質問から分かった理解の穴を、本文と別に履歴として残す。
- AGENTS.md・CLAUDE.md は置かない。

### `README.md` の frontmatter

```yaml
---
authors: [maikuma, sekishiro]   # 書いた人。GitHub ユーザー名などの配列
created: 2026-11-28             # 作った日（YYYY-MM-DD）
updated: 2026-11-28             # 最後に中身を更新した日（YYYY-MM-DD）
---
```

項目はこの3つだけにする。tags は付けない（分野フォルダで足りる）。

### `README.md` の本文

1. 見出し（トピック名）と、何を学ぶトピックかの1〜2文
2. 目次の表（順番・ドキュメントへのリンク・内容）
3. `index.html` があれば、その紹介を1行

## 本文（`NN-{slug}.md`）の書き方

- 冒頭に「対象」と「ゴール」を書く。

  ```markdown
  # PostgreSQLのMVCCの基礎 ― 読み取りと書き込みがぶつからない仕組み

  対象: DB初心者〜中級者
  ゴール: 「SELECT が UPDATE を待たない」理由を説明できるようになる
  ```

- 関連トピックへは相対リンクで張る（例: `../postgres-lock/README.md`）。
- 図（Mermaid・画像・`index.html`）の選び方と描き方は [diagram スキル](../.claude/skills/diagram/SKILL.md) に従う。画像は `assets/` に置き、相対パスで参照する。

## 追記か新規トピックか

- 既存トピックの目次に自然に並ぶ（同じ「対象」「ゴール」の延長）なら、そのトピックに番号を足して追記する。
- 「対象」「ゴール」が別になるなら、新しいトピックにする。

## 書いた後

- トピックの `README.md` の目次と `updated` を更新する。
- トピックを足した・名前を変えた・消したら、分野の `topics.yaml` を直して `just index` を実行する。README の一覧は手で直さない。`knowledge/README.md` にはトピックを書かない。
- `just lint` でエラーが0になることを確かめる。

## 規約を変えるとき

このファイルの規約は `tools/lint_repo.py`（一覧の生成は `tools/build_index.py`）が検査している。規約を変えたら、スクリプトも同じコミットで直す。
