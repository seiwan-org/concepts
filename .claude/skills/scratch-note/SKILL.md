---
name: scratch-note
# 規約の正本: scratch/AGENTS.md（置き方・frontmatter）。このファイルには手順と判断だけを書く
# 対になるスキル: knowledge-topic（長期の体系的な解説）
description: Writes a short-lived study memo under scratch/YYYY-MM/ in this repository — jotting down something the user got curious about, or half-finished research to revisit or delete later. Use when asked to "メモして", "書き留めて", "気になったので書いておいて", or to note a question or finding quickly. Not for systematic, long-lived explanations meant to be reread; those go to knowledge/ via the knowledge-topic skill.
---

# scratch-note

短期の勉強メモを `scratch/` に書く。置き方と frontmatter の規約は [scratch/AGENTS.md](../../../scratch/AGENTS.md) が正本。書く前に必ず読む。

## 起動時の情報

- 今月: !`date +%Y-%m`
- 今日: !`date +%Y-%m-%d`
- 書いた人（git の user.name）: !`git config user.name`

## 手順

1. **knowledge に同じ話題がないか確かめる。** [knowledge/README.md](../../../knowledge/README.md) → 該当分野の `README.md`（単元ごとのトピック一覧）を辿り、見つからなければ `rg -il '<キーワード>' knowledge/` で探す。
   - 同じ話題のトピックがあれば、「knowledge の既存トピックに追記するか、scratch にメモするか」をユーザーに聞く。追記なら knowledge-topic スキルに切り替える。
   - `scratch/` に同じ話題のメモがあれば、新しく作らずそのメモに書き足す。
2. **ファイルを作る。** `scratch/{今月}/{slug}.md`。`{slug}` は話題を表す英小文字のケバブケース（例: `postgres-hot-update`）。frontmatter は `author`（上の git user.name）・`date`（今日）・`status: open`。
3. **中身を書く。** 形式は自由。次だけ守る。
   - 先頭の見出しは話題そのもの。直後に「何が気になったか」を1〜2行。
   - 手順1で knowledge に重なる箇所が見つかっていたら、そこへ相対リンクを張り、重ならない部分だけを書く。
   - 調べてわかったことと、まだわからないこと（調べかけの点）を分けて書く。
   - 調べた出典は URL を残す。
   - 図が要るときは Mermaid だけを使う（diagram スキル）。scratch には画像・HTML を作らない。
   - 一段落ついたら `status: done` にする（ユーザーに確認してからでよい）。
4. **`just lint` を実行し、エラーを0にする。**
5. 作ったファイルのパスをユーザーに伝える。

## 判断に迷うとき

- 「何度も読み返す」「体系立てて書く」と言われた、または対象読者・ゴールが決まっている → scratch ではなく knowledge-topic スキルを使う。
- どちらか迷ったら scratch に書く（ルートの AGENTS.md「置き場所の決め方」）。
