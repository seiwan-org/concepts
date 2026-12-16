# db/postgres

[データベース](../README.md)の単元「PostgreSQL」。上から順に読む。

<!-- 一覧は curriculum.yaml（生成コピー）から `just index` で生成する。手で編集しない -->
<!-- topics:start -->
| 順 | トピック | 内容 | 前提 |
| --- | --- | --- | --- |
| 1 | [overview](overview/README.md) | PostgreSQL の全体像（プロセス・MVCC・WAL・ロールと権限・RLS・pg_trgm・負荷対策・レプリケーション） | — |
| 2 | [mvcc](mvcc/README.md) | PostgreSQL の MVCC の仕組み | — |
| 3 | [lock](lock/README.md) | PostgreSQL のロックの仕組み | — |
| 4 | [privileges](privileges/README.md) | PostgreSQL の権限管理（ロール・GRANT・ADMIN OPTION・定義済みロール） | — |
| 5 | [partitioning](partitioning/README.md) | PostgreSQL のパーティショニング（RANGE / LIST / HASH・プルーニング・制約・ATTACH / DETACH 運用・シャーディングとの違い） | — |
| 6 | [features](features/README.md) | PostgreSQL の便利な機能（排他制約・Range型・SKIP LOCKED・Advisory Lock・UPSERT・インデックス方式・JSONB・全文検索・LISTEN/NOTIFY・論理レプリケーション・RLS・Extension など） | — |
<!-- topics:end -->
