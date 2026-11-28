# 完了記録

## 完了した範囲

Step1〜6 をすべて完了（2026-11-28）。

- knowledge/・scratch/ の2役割構成とルール（AGENTS.md 3か所）
- 既存ノートの移行（`maikuma/`・`sekishiro/` → `knowledge/db/`）
- `tools/lint_repo.py`・`tools/build_index.py`・`justfile`（`just lint`・`just index`）
- 既製スキル `imagegen-cli`・`interactive-learning` の導入と `.agents/skills` シンボリックリンク
- 自作スキル `scratch-note`・`knowledge-topic`・`diagram`
- `plans/AGENTS.md`「導入先固有の運用」にスキル一覧

## 検証結果

- `just lint`: lint_repo 0 error / 0 warning、lint_plans 0 error / 0 warning
- 自作スキルはそれぞれ1件ずつ試用し、見つけた点を反映済み（Step5・Step6 の「実行中に判明した変更」）
- `diagram` の試用図（`knowledge/db/postgres-mvcc/05-hot-update.md` §4）は mermaid-cli 11.4.2 で描画し、交差・崩れが無いことを確認

## 計画との差分

各ステップの「実行中に判明した変更」節と、概要の同名の節に記録済み。主なもの:

- ルート `AGENTS.md` にスキル一覧・プランの話を置かない（Step1）
- 分野 README のトピック一覧を `topics.yaml` から生成（Step3 着手前）
- skill-tools の管理外しは manifest の直接編集で行った（Step6。CLI がフォルダの無いエントリを扱えないため）
