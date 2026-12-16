---
authors: [Se4ki6]
created: 2026-11-28
updated: 2026-11-28
---

# 一覧画面のページング設計

一覧画面のページングを、要件から方式選定、実装、検証まで学ぶためのガイドです。
[視覚的な解説ページ](./index.html) では方式の動きと更新時の挙動を操作して確認できます。

| 順番 | ドキュメント | 内容 |
| --- | --- | --- |
| 01 | [要件整理](./01-requirements.md) | 画面やデータに求める条件 |
| 02 | [ページング方式の比較](./02-pagination-methods.md) | Client-side・Offset・Keyset・Cursor の選定と実装例 |
| 03 | [インデックスと実行計画](./03-index-and-execution-plan.md) | 複合インデックスと性能の読み方 |
| 04 | [データ整合性](./04-data-consistency.md) | 更新・削除時の重複と欠落 |
| 05 | [API 設計](./05-api-design.md) | ページ番号、Cursor、総件数、認可 |
| 06 | [画面・UX 設計](./06-ux-design.md) | 操作、状態表示、位置復元 |
| 07 | [DB ごとの違い](./07-database-comparison.md) | RDB、DynamoDB、Elasticsearch |
| 08 | [性能検証](./08-performance-benchmark.md) | 比較条件、測定手順、設計チェック |

方式の選択に迷ったら、まず [ページング方式の比較](./02-pagination-methods.md) を参照してください。Cursor は API の取得位置の表現方法であり、内部方式として Keyset などを使えます。
