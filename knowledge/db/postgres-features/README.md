---
authors: [Se4ki6, seiwan]
created: 2026-11-28
updated: 2026-11-28
---

# PostgreSQLのすごい機能

PostgreSQL は、アプリ側で作りがちな整合性制御・検索・非同期処理などを DB 側でも実現できる。外部サービスを足す前に、DB 単体で要件を満たせるかを検討するための機能カタログ。

| 順番 | ドキュメント | 内容 |
| --- | --- | --- |
| 01 | [Exclusion Constraint（排他制約）](./01-exclusion-constraint.md) | 時間帯などの重複を禁止 |
| 02 | [Range型（範囲型）](./02-range-types.md) | 数値・日時の範囲を保持 |
| 03 | [FOR UPDATE SKIP LOCKED](./03-skip-locked.md) | 並列ジョブ取得 |
| 04 | [Advisory Lock](./04-advisory-lock.md) | 任意の論理キーの排他制御 |
| 05 | [インデックス方式](./05-index-types.md) | B-Tree / GIN / GiST / BRIN などの使い分け |
| 06 | [Partial Index（部分インデックス）](./06-partial-index.md) | 条件付きインデックス |
| 07 | [JSONB](./07-jsonb.md) | JSON の格納・検索 |
| 08 | [LISTEN / NOTIFY](./08-listen-notify.md) | DB 経由のイベント通知 |
| 09 | [Row Level Security（RLS）](./09-row-level-security.md) | 行単位のアクセス制御 |
| 10 | [Materialized View](./10-materialized-view.md) | 集計結果の物理保存 |
| 11 | [拡張機能（Extension）](./11-extensions.md) | ベクトル検索・地理空間検索など |
| 12 | [その他の重要機能](./12-other-features.md) | MVCC・UPSERT・WAL・全文検索・VACUUM |
| 13 | [学習ロードマップ](./13-roadmap.md) | 学ぶ順番と参考資料 |
