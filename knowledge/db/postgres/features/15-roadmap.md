# 学習ロードマップ ― どの順で学ぶと設計に効くか

対象: PostgreSQL の機能を設計に活かしたい開発者
ゴール: 学ぶ順番と、各テーマの学習先（このトピックの章・関連トピック）を把握する

## 1. 優先順位

| 優先 | 学習項目 | 身につく設計力 | 学習先 |
| --- | --- | --- | --- |
| 1 | MVCC・分離レベル | 同時実行制御 | [postgres-mvcc](../postgres-mvcc/README.md) |
| 2 | Range型・Exclusion Constraint・UPSERT | 整合性を DB で保証する | [01](./01-exclusion-constraint.md)・[02](./02-range-types.md)・[05](./05-upsert.md) |
| 3 | 行ロック・Advisory Lock | 排他制御 | [postgres-lock](../postgres-lock/README.md)・[04](./04-advisory-lock.md) |
| 4 | B-Tree・GIN・GiST・BRIN・部分インデックス | 検索性能 | [index](../index/README.md)・[06](./06-index-types.md)・[07](./07-partial-index.md) |
| 5 | SKIP LOCKED | 並列処理・ジョブキュー | [03](./03-skip-locked.md) |
| 6 | WAL・論理レプリケーション・CDC | 分散設計・移行 | [11](./11-logical-replication.md) |
| 7 | JSONB・全文検索 | データモデリング | [08](./08-jsonb.md)・[09](./09-fulltext-search.md) |
| 8 | LISTEN / NOTIFY | イベント駆動 | [10](./10-listen-notify.md) |
| 9 | VACUUM・Autovacuum | DB 内部・運用 | [postgres-mvcc の 02](../postgres-mvcc/02-vacuum-bloat.md) |
| 10 | RLS・権限 | セキュリティ | [12](./12-row-level-security.md)・[postgres-privileges](../postgres-privileges/README.md) |

MVCC が先頭なのは、ロック・排他制約・SKIP LOCKED・VACUUM の挙動が全て「行の版とスナップショット」の上に成り立っているから。

## 2. 外部サービスを足す前の確認表

| やりたいこと | 足しがちなもの | まず検討する PostgreSQL の機能 |
| --- | --- | --- |
| 重複予約の防止 | Redis の分散ロック | 排他制約 |
| 非同期ジョブ | SQS・RabbitMQ | SKIP LOCKED |
| 多重起動の防止 | ZooKeeper・Redis | Advisory Lock |
| 変更の通知 | Pub/Sub サービス | LISTEN / NOTIFY |
| 変更の連携 | 二重書き込み | 論理レプリケーション・CDC・Outbox |
| 柔軟なスキーマ | ドキュメント DB | JSONB |
| 検索 | Elasticsearch | 全文検索・pg_trgm |
| ベクトル検索 | ベクトル DB | pgvector |
| テナント分離 | アプリの WHERE 句 | RLS |
| 集計の高速化 | キャッシュ | マテリアライズドビュー |
| 定期実行 | 外部の cron | pg_cron |

> DB の機能を知るとアーキテクチャの選択肢が増える。Redis、メッセージキュー、検索エンジンなどを最初から追加せず、要件・負荷・障害時の保証を整理し、PostgreSQL 単体で満たせる範囲を検討する。流量や機能が足りなくなったら、そのときに外部サービスへ切り出す。

## 参考資料

- [PostgreSQL公式ドキュメント](https://www.postgresql.org/docs/current/)
