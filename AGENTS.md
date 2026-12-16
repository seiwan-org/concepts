リポジトリの概要は [README.md](README.md) を参照。

# ルール

## このリポジトリの役割

技術の概念を勉強した記録を置く。役割は2つあり、トップフォルダで分ける。

| フォルダ | 役割 | 寿命 |
| --- | --- | --- |
| [knowledge/](knowledge/) | 長期の参考書。何度も読み返す解説 | 残す |
| [scratch/](scratch/) | 短期の勉強メモ。気になったことの書き留め | 古くなったら消す |

人ごとのフォルダは作らない。誰が書いたかは frontmatter の `authors`（scratch は `author`）に残す。

## 置き場所の決め方

- 何度も読み返す・体系立てて書く → `knowledge/{分野}/{単元}/{トピック}/`（正本に未登録の新しいトピックは `knowledge/inbox/{トピック}/`）
- 気になったことの書き留め・調べかけ → `scratch/{YYYY-MM}/`
- 迷ったら scratch に置き、まとまったら knowledge へ昇格する（手順は [scratch/AGENTS.md](scratch/AGENTS.md)）。

書く前に、対応するフォルダの AGENTS.md を読む（サブフォルダの AGENTS.md は自動では読まれない）。

- knowledge に書く → [knowledge/AGENTS.md](knowledge/AGENTS.md)
- scratch に書く → [scratch/AGENTS.md](scratch/AGENTS.md)

## 探し方

1. [knowledge/README.md](knowledge/README.md)（分野の一覧）を読む。
2. 該当する分野の `README.md`（単元ごとのトピックの一覧）→ 必要なら単元の `README.md`（学ぶ順と前提）→ トピックの `README.md` の順に辿る。
3. 今回の作業に関係するトピックだけを開く。無関係なトピックは開かない。開くとしても README で概要をつかむ程度にとどめる。
4. README を辿って見つからないときだけ全文検索する。`rg` は `knowledge/` と `scratch/` に絞って使う。

## 書いた後に更新するもの

- トピック・単元・分野を足した・名前を変えた・動かした・消した → 階層の正本はルート（engineer-learn）の `learning/curriculum.yaml`。ルートで正本を直して `just sync` し、ここで `just index`（`knowledge/curriculum.yaml` と各 README の一覧は生成物なので手で直さない）。concepts だけを開いているときは `knowledge/inbox/` に置いておき、登録はルートで行う（[knowledge/AGENTS.md](knowledge/AGENTS.md)「階層の正本」）
- 作業の最後に `just lint`（共通ベースライン 7）。

## ガードレール

- 依頼者以外が書いたものの扱いは共通ベースライン 3。
- `temp/` は参照専用。編集しない。
- 外部サービスへの課金を伴う操作（画像生成など）は、依頼があるときだけ行う。
- scratch のメモは、依頼がない限り消さない。

## 共通ベースライン

concepts・design・leet・zenn の4リポジトリで同じ文面を置く。変えるときは4つを揃える（文面の正本は concepts）。このリポジトリでの具体的な場所は次の「このリポジトリでの当てはめ」に書く。

1. **入口ファイル**: `README.md`（人向け: 何があり、どう使うか）・`AGENTS.md`（エージェント向けルール。冒頭で README を指す）・`CLAUDE.md`（`@./AGENTS.md` の1行だけ）。下位フォルダに AGENTS.md を置くのは、書き方が違うフォルダだけ。理由: 人とエージェントで読むものを分け、どのエージェントからも同じルールが読めるようにする。
2. **置き場所の3分類**: トップフォルダで「Git 管理の共有物（長く残す）」「Git 外の個人の作業場」「`temp/`（Git 外。生成物・一時ファイル）」を分ける。理由: 共有物と個人の作業が混ざると、何を残すべきか分からなくなる。
3. **作成者**: Git 管理の共有物には frontmatter `authors: [...]`・`created`・`updated`（YYYY-MM-DD）を付ける。値は `git config user.name`。人ごとのフォルダは作らない。依頼者が `authors` にいない共有物を大きく書き換えるときは、先に確認する。理由: フォルダで分けると共有物が人ごとに散らばるので、誰が書いたかはファイル側に残す。
4. **昇格**: 個人の作業から共有物へは「昇格」で移す。昇格はコピーではなく書き直しで、共有物の書式に合わせる。理由: 作業中のメモは本人向けの書き方のままでは、ほかの人が読めない。
5. **AI フィードバックの書き方**: 学習者の文面・コードは書き換えない。講評は対象ファイル末尾の欄へ日付見出しで追記する（Markdown は `### YYYY-MM-DD`、コードは `# --- YYYY-MM-DD ---` のコメント行）。答えをいきなり出さず、ヒントから書く（求められたときは除く）。関連する共有ノート・解説があればリンクする。理由: 学習者が考えた跡と講評の履歴を残す。
6. **図と調査**: 図は Mermaid を基本にし、`diagram` スキルに従う。調べ物は `web-lookup` スキルを使う。仕様・数値には出典 URL と前提を添える。理由: Mermaid は差分が読め、出典があれば後から確かめ直せる。
7. **検査**: `just lint` で `tools/lint_repo.py`（PEP 723・`uv run`）を実行し、作業の最後にエラーを0にする。規約を変えたら、スクリプトも同じコミットで直す。理由: 規約と検査がずれると、どちらが正しいか分からなくなる。
8. **スキルの置き場所**: 実体は `.claude/skills/`、`.agents/skills` はそこへの相対シンボリックリンク（`../.claude/skills`）。既製スキルは `skill-tools` で入れてコミットし、`.skill-tools/` はコミットしない。理由: Claude Code 以外のエージェントも同じスキルを使えるようにし、`.skill-tools/` に入るローカルの絶対パスを共有しない。

### このリポジトリでの当てはめ

| 項目 | concepts での扱い |
| --- | --- |
| 2. 共有物 | `knowledge/`・`scratch/` |
| 2. 個人の作業場 | 置かない。`scratch/` は例外として Git 管理にする。理由: 作成者・日付付きで共有し、git の履歴に残してから消す設計のため |
| 2. `temp/` | 参照用の持ち込み置き場。編集しない |
| 3. 作成者 | knowledge は `authors`・`created`・`updated`（[knowledge/AGENTS.md](knowledge/AGENTS.md)）、scratch は `author`・`date`・`status`（[scratch/AGENTS.md](scratch/AGENTS.md)） |
| 4. 昇格 | scratch → knowledge（[scratch/AGENTS.md](scratch/AGENTS.md)「昇格の手順」） |
| 5. AI フィードバック | 講評欄は既定では置かない。講評を頼まれたら、対象ファイル末尾に `## AI 講評` 欄を作って追記する |
