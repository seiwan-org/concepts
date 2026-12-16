# db

データベースの分野。単元ごとのトピックの一覧（上から順に読む）。

<!-- 一覧は curriculum.yaml（生成コピー）から `just index` で生成する。手で編集しない -->
<!-- topics:start -->
### [共通の基礎](fundamentals/README.md)

| トピック | 内容 |
| --- | --- |
| [fundamentals/index](fundamentals/index/README.md) | インデックスの仕組み（B-Tree・クラスタ化 / 非クラスタ化・カバリング・LSM-Tree・全文検索・ベクトル） |
| [fundamentals/paging](fundamentals/paging/README.md) | 一覧画面のページング設計（方式選定・インデックス・API・UX・性能検証） |

### [PostgreSQL](postgres/README.md)

| トピック | 内容 |
| --- | --- |
| [postgres/overview](postgres/overview/README.md) | PostgreSQL の全体像（プロセス・MVCC・WAL・ロールと権限・RLS・pg_trgm・負荷対策・レプリケーション） |
| [postgres/mvcc](postgres/mvcc/README.md) | PostgreSQL の MVCC の仕組み |
| [postgres/lock](postgres/lock/README.md) | PostgreSQL のロックの仕組み |
| [postgres/privileges](postgres/privileges/README.md) | PostgreSQL の権限管理（ロール・GRANT・ADMIN OPTION・定義済みロール） |
| [postgres/partitioning](postgres/partitioning/README.md) | PostgreSQL のパーティショニング（RANGE / LIST / HASH・プルーニング・制約・ATTACH / DETACH 運用・シャーディングとの違い） |
| [postgres/features](postgres/features/README.md) | PostgreSQL の便利な機能（排他制約・Range型・SKIP LOCKED・Advisory Lock・UPSERT・インデックス方式・JSONB・全文検索・LISTEN/NOTIFY・論理レプリケーション・RLS・Extension など） |

### [NoSQL](nosql/README.md)

| トピック | 内容 |
| --- | --- |
| [nosql/basics](nosql/basics/README.md) | NoSQL の基礎と種類（RDB との違い・CAP・データモデリング・DynamoDB / Cosmos DB への橋渡し） |
| [nosql/dynamodb](nosql/dynamodb/README.md) | DynamoDB の基礎（主キーとパーティション・Query / Scan・条件付き書き込み・GSI / LSI とキー設計・キャパシティ・TTL / Streams） |

### [Redis 系](redis/README.md)

| トピック | 内容 |
| --- | --- |
| [redis/basics](redis/basics/README.md) | Redis の基礎（データ型・キャッシュ / ロック / ランキングなどの使い方・永続化と Cluster・ElastiCache / MemoryDB / Azure Managed Redis） |
| [redis/internals](redis/internals/README.md) | Redis の仕組み（シングルスレッド・永続化・Eviction・Cluster とハッシュスロット・MULTI / Lua / Functions による原子性） |
| [redis/valkey](redis/valkey/README.md) | Valkey（Redis からの分岐の経緯・互換性と違い・バージョンごとの改良・マネージドサービス） |
<!-- topics:end -->
