---
authors: [seiwan]
created: 2026-11-28
updated: 2026-11-28
---

# Postgres の MVCC の仕組み

PostgreSQL で読み取りと書き込みがぶつからない仕組み（MVCC）を基礎から学び、VACUUM・Serializable・InnoDB との比較・HOT 更新の確かめ方まで扱う。

| 順番 | ドキュメント | 内容 |
| --- | --- | --- |
| 01 | [PostgreSQLのMVCCの基礎](./01-basics.md) | 行の版とスナップショット |
| 02 | [エッジケース: VACUUM が追いつかない](./02-vacuum-bloat.md) | 膨張と autovacuum のチューニング |
| 03 | [発展: Serializable と異常現象](./03-serializable.md) | スナップショットだけでは防げないもの |
| 04 | [比較: PostgreSQL と MySQL（InnoDB）の MVCC](./04-vs-innodb.md) | 追記型と undo 型 |
| 05 | [発展: HOT 更新が効いているかを確かめる](./05-hot-update.md) | 統計ビューと効かない理由 |
