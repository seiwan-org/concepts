---
authors: [seiwan]
created: 2026-11-29
updated: 2026-11-29
---

# Redis の基礎

インメモリのキーバリューストア Redis について、データ型・典型的な使い方・永続化と冗長化・マネージドサービスの選び方を押さえる。[nosql/basics](../../nosql/basics/README.md) の 04 章で「キーバリュー（インメモリ）」と位置付けたサービスを掘り下げる続編。

| 順番 | ドキュメント | 内容 |
| --- | --- | --- |
| 01 | [Redis とは何か](./01-what-is-redis.md) | インメモリ・シングルスレッド・RDB との役割分担・ライセンスと Valkey |
| 02 | [データ型とコマンド](./02-data-types.md) | String・Hash・List・Set・Sorted Set・Stream ほか、キーの命名と TTL |
| 03 | [典型的な使い方](./03-use-cases.md) | キャッシュ・セッション・ランキング・レート制限・分散ロック・キュー |
| 04 | [永続化と冗長化](./04-persistence-ha.md) | RDB / AOF・レプリケーション・Sentinel・Cluster とハッシュスロット |
| 05 | [マネージドサービス](./05-managed-services.md) | ElastiCache・MemoryDB・Azure Managed Redis の位置付けと選び方 |
