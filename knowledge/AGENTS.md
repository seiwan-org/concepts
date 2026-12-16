分野の一覧は [README.md](README.md) を参照。全体ルールはルートの [AGENTS.md](../AGENTS.md)。

# knowledge の書き方

長期の参考書を置く。構成は `knowledge/{分野}/{単元}/{トピック}/` の3段。

## 階層の正本

- 分野・単元・トピックの名前（slug）・表示名・一覧の説明（summary）・並び順・前提（`requires`）の正本は、ルート（engineer-learn）の `learning/curriculum.yaml`。並び順がそのまま推奨の学ぶ順になる。
- [curriculum.yaml](curriculum.yaml)（このフォルダ）はルートの `just sync` が書き出す生成コピー。手で直さない。
- トピック・単元・分野の追加・名前変更・移動・削除は、ルートで正本を直して `just sync` → ここで `git mv` と `just index` → concepts でコミット → ルートで参照を更新してコミット、の順に行う（ルートの AGENTS.md「階層の正本」）。
- 正本に未登録の新しいトピックは `inbox/{トピック}/` に置いて書き始めてよい（concepts だけを開いているときなど）。`just lint` は警告を出す。正本に登録したら所定の場所へ移す（[inbox/README.md](inbox/README.md)）。理由: 正本を1つに保ちつつ、書き始めるのを止めない。

## 分野フォルダ・単元フォルダ

- 名前は英小文字のケバブケース（例: 分野 `db`、単元 `postgres`）。トピック名は単元名と重なる接頭辞を落とす（例: `postgres-mvcc` ではなく `postgres/mvcc`）。
- 既存の分野・単元に入らないときだけ新設する。単元は1トピックだけでもよい。
- 分野フォルダ・単元フォルダには `README.md` だけを置く。AGENTS.md・CLAUDE.md は置かない。
- 一覧（[README.md](README.md) の分野一覧・分野 `README.md` の単元ごとの表・単元 `README.md` の順と前提つきの表）は `<!-- topics:start -->` 〜 `<!-- topics:end -->` の間に `just index` で生成する。手で直さない。単元 `README.md` が無ければ `just index` が作る。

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

項目はこの3つだけにする。tags は付けない（分野・単元のフォルダで足りる）。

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

- 関連トピックへは相対リンクで張る（例: 同じ単元なら `../lock/README.md`、別の単元なら `../../redis/basics/README.md`）。
- 図（Mermaid・画像・`index.html`）の選び方と描き方は [diagram スキル](../.claude/skills/diagram/SKILL.md) に従う。画像は `assets/` に置き、相対パスで参照する。

## 追記か新規トピックか

- 既存トピックの目次に自然に並ぶ（同じ「対象」「ゴール」の延長）なら、そのトピックに番号を足して追記する。
- 「対象」「ゴール」が別になるなら、新しいトピックにする。

## 書いた後

- トピックの `README.md` の目次と `updated` を更新する。
- トピックを足した・名前を変えた・動かした・消したら、「階層の正本」の手順で正本を直して `just index` を実行する。README の一覧は手で直さない。
- `just lint` でエラーが0になることを確かめる。

## 規約を変えるとき

このファイルの規約は `tools/lint_repo.py`（一覧の生成は `tools/build_index.py`）が検査している。規約を変えたら、スクリプトも同じコミットで直す。
