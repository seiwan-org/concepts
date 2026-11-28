---
type: Plan Step
status: implementing-done
---

# Step5: 自作スキル — メモ作成（scratch）と解説トピック作成（knowledge）

## やること

2つのスキルを `.claude/skills/` に作る。どちらも、ルールの本文は `knowledge/AGENTS.md`・`scratch/AGENTS.md` を正本とし、スキルには手順と判断だけを書く（ルールを二重に持たない）。

### `scratch-note` — 気になったことをすぐメモする

- 起動の例: 「〜についてメモして」「〜が気になったので書いておいて」
- 手順:
  1. 分野の `README.md` と `rg` で、同じ話題のトピックがすでにないか確かめる。あれば「knowledge の既存トピックに追記するか、scratch に書くか」をユーザーに聞く。
  2. `scratch/{今月}/` に `{slug}.md` を作る（frontmatter: `author`・`date`・`status: open`）。
  3. 調べた内容を書く。出典 URL を残す。
  4. `just lint` を実行する。

### `knowledge-topic` — 長期の解説トピックを作る・書き足す

- 起動の例: 「〜の解説をまとめて」「〜を knowledge に追加して」「この scratch を knowledge にまとめて」
- 手順:
  1. 置き場所を決める: 既存の分野・トピックを `knowledge/README.md`（分野一覧）→ 分野 `README.md` の順に探し、新規か追記かを決める（判断基準は `knowledge/AGENTS.md`）。迷ったらユーザーに聞く。
  2. 対象読者とゴールをユーザーと決める。
  3. `README.md`（frontmatter・目次）と `NN-{slug}.md` を書く。図が要る箇所は図解スキル（ステップ6）を使う。
  4. 分野の `topics.yaml` にトピックを足して `just index` で README を生成し、`just lint` を実行する。
  5. scratch から作った場合は、元の scratch ファイルを消してよいかユーザーに聞く。

## 読むべきファイル

### スキルの書き方

- `/Users/seiwan/C/AI/skills/plugins/cc-knowledge/skills/writing-skill/SKILL.md` — SKILL.md の frontmatter・description の書き方・長さの目安（入れずに読むだけ）
- `temp/AI/templates/.claude/skills/template-create/SKILL.md` — 「要件をユーザーと合意してから作る」手順の書き方の例

### このリポジトリのルール

- `AGENTS.md`・`knowledge/AGENTS.md`・`scratch/AGENTS.md`（ステップ1）
- 移行済みのトピック1つ（例: `knowledge/db/postgres-mvcc/`）— スキルの例として示す書き方の手本

## 触るファイル

- `.claude/skills/scratch-note/SKILL.md`（新規）
- `.claude/skills/knowledge-topic/SKILL.md`（新規。必要なら `references/` に README の雛形）

## 決定事項

- スキル名は `scratch-note`・`knowledge-topic`（フォルダ名と同じ語にして、どこに書くスキルかがわかるようにする）。名前は着手前にユーザーに確認する。
- スキルにはルールの本文を写さず、AGENTS.md の該当節へのリンクにする。
- 雛形ファイル（README の frontmatter など）は、lint が検査する項目と同じものだけにする。

### 注意点／落とし穴

- description が曖昧だと、2つのスキルがどちらも起動したり、どちらも起動しなかったりする。「短期・書き留め」と「長期・体系的な解説」の違いを description に明記する。
- 作った後、実際に1件ずつメモとトピックを作って試し、合わない点があればスキルを直す。試した scratch メモは残すか消すかをユーザーに聞く。

## ルール更新ポイント

- なし（ルート `AGENTS.md` にはスキル一覧を置かない）。

## 進め方

- **実行主体**: メインエージェント。SKILL.md の下書きができたらユーザーに見せ、試用してから確定する。
- **TODO化**: 「scratch-note 作成と試用」「knowledge-topic 作成と試用」の2項目、それぞれ1コミット。

## 実行中に判明した変更

- Step1 実行中（2026-11-28）: ルート `AGENTS.md` にスキル一覧を置かないことになった。「触るファイル」「ルール更新ポイント」から AGENTS.md を外し、索引の参照先を分野 `README.md` に変えた（`knowledge/README.md` はトピックを持たない）。
- Step3 着手前（2026-11-28）: トピック一覧が `topics.yaml` の SSOT になったので、手順4を `topics.yaml` の編集＋`just index` に変えた。
- Step5 実行（2026-11-28）: スキル名はプランどおりで確定。`references/` の雛形は作らず、手本として `knowledge/db/postgres-mvcc/` を指す形にした（規約は knowledge/AGENTS.md にあり、雛形を置くと二重になるため）。起動時に今日の日付・git の user.name・分野一覧を動的コンテキスト注入で渡す。
- 試用（2026-11-28）: scratch-note で `scratch/2026-11/postgres-hot-update.md` を作り、knowledge-topic でその内容を `knowledge/db/postgres-mvcc/05-hot-update.md` に昇格させた。試用で見つけた点をスキルに反映（scratch-note: 既存トピックと重なる部分はリンクにする。knowledge-topic: 既存の節を掘り下げる章ならその節から1行リンクを張る、分野一覧の取得を `ls -d knowledge/*/` に修正）。メモ・章ともにユーザー回答で残す。メモは「まだわからないこと」だけにした。
