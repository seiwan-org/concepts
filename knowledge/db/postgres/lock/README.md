---
authors: [seiwan]
created: 2026-11-28
updated: 2026-11-28
---

# Postgres のロックの仕組み

PostgreSQL のテーブルロック・行ロックの基礎から、オンラインDDL・外部キーのエッジケース、ジョブキューやロックの内部実装まで扱う。

| 順番 | ドキュメント | 内容 |
| --- | --- | --- |
| 01 | [PostgreSQLのロックの基礎](./01-basics.md) | ロックの種類と待ち行列 |
| 02 | [エッジケース: 止めずにスキーマを変える ― オンラインDDL](./02-online-ddl.md) | サービスを止めないマイグレーション |
| 03 | [エッジケース: 外部キーと暗黙の行ロック](./03-foreign-key.md) | 外部キーが取るロックと MultiXact |
| 04 | [発展: PostgreSQL でジョブキューを作る](./04-job-queue.md) | SKIP LOCKED とその周辺 |
| 05 | [発展: ロックの内部](./05-internals.md) | ロックテーブル、fast-path、LWLock |
