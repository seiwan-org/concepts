---
authors: [Se4ki6, seiwan]
created: 2026-11-28
updated: 2026-11-28
---

# PostgreSQLのすごい機能

PostgreSQL は、アプリ側で作りがちな整合性制御・検索・非同期処理などを DB 側でも実現できる。外部サービスを足す前に DB 単体で要件を満たせるかを判断できるよう、機能ごとに仕組み・使い方・落とし穴・代替手段との比較をまとめる。

| 順番 | ドキュメント | 内容 |
| --- | --- | --- |
| 01 | [Exclusion Constraint（排他制約）](./01-exclusion-constraint.md) | 期間の重複を DB が拒否する。UNIQUE の一般化・WHERE 付き・遅延チェック |
| 02 | [Range型（範囲型）](./02-range-types.md) | 境界の書き方・演算子・関数・multirange・GiST |
| 03 | [FOR UPDATE SKIP LOCKED](./03-skip-locked.md) | テーブルをジョブキューにする。リース・再試行・回収 |
| 04 | [Advisory Lock](./04-advisory-lock.md) | 論理キーのロック。セッション / トランザクション単位・接続プールの罠 |
| 05 | [UPSERT（INSERT ... ON CONFLICT）](./05-upsert.md) | 無ければ作る・あれば更新する。仕組み・落とし穴・MERGE との違い |
| 06 | [インデックス方式](./06-index-types.md) | B-Tree / Hash / GiST / SP-GiST / GIN / BRIN の構造と使い分け |
| 07 | [Partial Index（部分インデックス）](./07-partial-index.md) | 条件付きインデックス・条件付き一意制約・使われない条件 |
| 08 | [JSONB](./08-jsonb.md) | 演算子・GIN の演算子クラス・制約・通常カラムとの使い分け |
| 09 | [全文検索](./09-fulltext-search.md) | tsvector / tsquery・ランキング・日本語の選択肢 |
| 10 | [LISTEN / NOTIFY](./10-listen-notify.md) | DB 経由の通知。配送の保証と取りこぼし対策 |
| 11 | [WAL と論理レプリケーション](./11-logical-replication.md) | 物理と論理の違い・スロットの罠・CDC・移行 |
| 12 | [Row Level Security（RLS）](./12-row-level-security.md) | テナント分離。USING / WITH CHECK・バイパス経路・接続プール |
| 13 | [Materialized View](./13-materialized-view.md) | 集計結果の保存。REFRESH CONCURRENTLY・更新スケジュール |
| 14 | [拡張機能（Extension）](./14-extensions.md) | 導入・管理と pgvector / PostGIS / pg_stat_statements / pg_cron など |
| 15 | [学習ロードマップ](./15-roadmap.md) | 学ぶ順番と、外部サービスを足す前の確認表 |
