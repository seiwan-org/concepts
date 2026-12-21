---
name: knowledge-topic
# 規約の正本: knowledge/AGENTS.md（フォルダ構成・frontmatter・本文の書き方・追記か新規か）。このファイルには手順と判断だけを書く
# 対になるスキル: scratch-note（短期の書き留め）。図が要るときは diagram スキル
description: Creates or extends a long-lived, systematic explanation topic under knowledge/{分野}/{単元}/{トピック}/ in this repository — a reference meant to be reread, with a target reader and goal, a README table of contents and numbered chapter files. Use when asked to "解説をまとめて", "knowledge に追加して", "トピックを作って", "この scratch を knowledge にまとめて/昇格して", or to add a chapter to an existing topic. Not for quick jottings or half-finished research; those go to scratch/ via the scratch-note skill.
---

# knowledge-topic

長期の解説トピックを `knowledge/` に作る・書き足す。フォルダ構成・frontmatter・本文の書き方は [knowledge/AGENTS.md](../../../knowledge/AGENTS.md) が正本。書く前に必ず読む。

書き方の手本: [knowledge/db/postgres/mvcc/](../../../knowledge/db/postgres/mvcc/README.md)（README の目次と `01-basics.md` の冒頭だけ見ればよい）。

## 起動時の情報

- 今日: !`date +%Y-%m-%d`
- 書いた人（git の user.name）: !`git config user.name`
- 分野と単元の一覧: !`ls -d knowledge/*/*/`

## 手順

### 1. 置き場所を決める

1. [knowledge/README.md](../../../knowledge/README.md)（分野一覧）→ 該当分野の `README.md`（単元ごとのトピック一覧）の順に探す。無関係な分野・トピックは開かない。
2. 近いトピックがあれば、その `README.md` の目次と本文冒頭の「対象」「ゴール」を読み、knowledge/AGENTS.md「追記か新規トピックか」で決める。
3. 新規トピックなら、どの単元のどの位置（学ぶ順）に入れるか、前提（`requires`）は何かも決める。分野・単元を新設する、または追記か新規か迷うときは、案を示してユーザーに聞く。

### 2. 対象読者とゴールを決める

ユーザーと合意してから書き始める。scratch から昇格する場合はメモの中身から案を出す。追記なら既存トピックの「対象」に合わせる。

- 対象: 誰が読むか（例: DB初心者〜中級者）
- ゴール: 読み終えて何ができるようになるか（例: 「SELECT が UPDATE を待たない」理由を説明できる）
- 章立て: `NN-{slug}.md` の一覧（読む順）

### 3. 書く

- 新規トピック: `knowledge/{分野}/{単元}/{トピック}/README.md`（frontmatter は `authors`・`created`・`updated` の3つだけ。本文は H1・1〜2文の説明・`| 順番 | ドキュメント | 内容 |` の目次表）と `NN-{slug}.md` を作る。1章だけでも本文は `01-{slug}.md` に書き、README には書かない。章をまだ書かないときは、目次表に `（未執筆）` の行で予定を書く（未執筆トピック）。
- 章ファイル: 1行目に H1、その直後に `対象: `・`ゴール: ` の行、節は `## ` 見出し。用語を引けるようにしたいときは章末に `## 用語`（`- **{語}**: {定義}`）を置く。使ってよい Markdown 要素と書式の細部は knowledge/AGENTS.md「本文の書き方」。
- 追記: 次の番号で `NN-{slug}.md` を足し、README の目次表に行を足して `updated` を更新する。既存の章の slug（`NN-` の後ろ）は変えない（学習記録が切れる）。自分が `authors` にいなければ追加する。新しい章が既存の章の節を掘り下げるものなら、その節の末尾から新しい章へ1行リンクを張る。
- 依頼者が `authors` にいないトピックを大きく書き換えるときは、先に確認する（ルート AGENTS.md「ガードレール」）。
- 図が要る箇所は diagram スキルを使う（形式の選び方・置き場所もそちら）。
- 調べた事実の出典は本文中に URL で残す。

### 4. 索引と lint

1. 新規トピック・改名・移動・削除のときは、階層の正本（ルート engineer-learn の `learning/curriculum.yaml`）を直す。トピックの `slug`・`title`・`summary`・必要なら `requires` を、決めた単元の決めた位置に書く。ルートで `just lint`（正本の検査）→ `just sync`（`knowledge/curriculum.yaml` の書き出し）を実行し、concepts で `just index` を実行する。一覧と生成コピーは手で直さない。
2. concepts だけを開いていて正本に触れないときは、トピックを `knowledge/inbox/{トピック}/` に作り、ルートでの登録が残っていることをユーザーに伝える（[knowledge/inbox/README.md](../../../knowledge/inbox/README.md)）。
3. `just lint` を実行し、エラーを0にする。
4. 正本を直したときは、concepts でコミットしたあと、ルートで正本とサブモジュールの参照をコミットする（ルートの AGENTS.md「階層の正本」）。

### 5. scratch から作った場合

元の scratch ファイルを消してよいかユーザーに聞く。消すのは了承を得てから。
