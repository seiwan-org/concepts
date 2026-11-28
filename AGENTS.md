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

- 何度も読み返す・体系立てて書く → `knowledge/{分野}/{トピック}/`
- 気になったことの書き留め・調べかけ → `scratch/{YYYY-MM}/`
- 迷ったら scratch に置き、まとまったら knowledge へ昇格する（手順は [scratch/AGENTS.md](scratch/AGENTS.md)）。

書く前に、対応するフォルダの AGENTS.md を読む（サブフォルダの AGENTS.md は自動では読まれない）。

- knowledge に書く → [knowledge/AGENTS.md](knowledge/AGENTS.md)
- scratch に書く → [scratch/AGENTS.md](scratch/AGENTS.md)

## 探し方

1. [knowledge/README.md](knowledge/README.md)（分野の一覧）を読む。
2. 該当する分野の `README.md`（トピックの一覧）→ トピックの `README.md` の順に辿る。
3. 今回の作業に関係するトピックだけを開く。無関係なトピックは開かない。開くとしても README で概要をつかむ程度にとどめる。
4. README を辿って見つからないときだけ全文検索する。`rg` は `knowledge/` と `scratch/` に絞って使う。

## 書いた後に更新するもの

- トピックを足した・名前を変えた・消した → 分野の `topics.yaml` を直して `just index`（分野 `README.md` の一覧は手で直さない）
- 分野を足した・消した → [knowledge/README.md](knowledge/README.md)
- 作業の最後に `just lint` を実行し、エラーを0にする。

## ガードレール

- 依頼者以外が書いたトピック（`authors` に依頼者がいないもの）を大きく書き換えるときは、先に確認する。
- `temp/` は参照専用。編集しない。
- 外部サービスへの課金を伴う操作（画像生成など）は、依頼があるときだけ行う。
- scratch のメモは、依頼がない限り消さない。
