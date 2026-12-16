全体ルールはルートの [AGENTS.md](../AGENTS.md) を参照。

# scratch の書き方

短期の勉強メモを置く。気になったことの書き留めや調べかけ。古くなったら消す前提で書く。

## 置き方

- `scratch/YYYY-MM/{slug}.md`。`YYYY-MM` は書いた月、`{slug}` は英小文字のケバブケース。
- 長くなったら `scratch/YYYY-MM/{slug}/` フォルダにして、中に `README.md` を置いてよい。
- 月フォルダの索引は作らない。
- 図は Mermaid だけを本文に書く。画像・HTML は作らない（消す前提のため。必要なら knowledge へ昇格してから作る）。描き方は [diagram スキル](../.claude/skills/diagram/SKILL.md)。

## frontmatter

```yaml
---
author: maikuma      # 書いた人
date: 2026-11-28     # 書いた日（YYYY-MM-DD）
status: open         # open = 調べかけ / done = 一段落
---
```

## 見直し

- 月が変わったら、前々月以前のフォルダを見て、メモごとに「昇格（knowledge へ移す）」か「削除」かを決める。
- 削除しても git の履歴には残るので、迷ったら消してよい。
- 見直しは人が判断する。エージェントは依頼がない限り消さない。候補を挙げるのはよい。

## 昇格の手順

1. knowledge の既存トピックへ追記するか、新規トピックにするかを決める（基準は [knowledge/AGENTS.md](../knowledge/AGENTS.md)「追記か新規トピックか」）。
2. knowledge の書き方に合わせて書き直す（「対象」「ゴール」・番号付きファイル・frontmatter）。
3. scratch 側のファイルは消す。
4. 新規トピックにしたなら、ルートの正本 `learning/curriculum.yaml` に登録して `just sync` → `just index` を実行する（[knowledge/AGENTS.md](../knowledge/AGENTS.md)「階層の正本」）。concepts だけを開いているときは `knowledge/inbox/` に置く。

## 規約を変えるとき

このファイルの規約（置き方・frontmatter・見直しの時期）は `tools/lint_repo.py` が検査している。規約を変えたら、スクリプトも同じコミットで直す。
