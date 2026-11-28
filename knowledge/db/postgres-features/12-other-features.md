# その他の重要機能

対象: PostgreSQL の機能を一通り把握したい開発者
ゴール: ここまでで扱わなかった基盤的な機能の役割を一言で説明できる

| 機能 | 役割 |
| --- | --- |
| MVCC | 行のバージョンとスナップショットで読み書きの競合を抑える。更新同士の競合は残る。詳しくは [postgres-mvcc](../postgres-mvcc/README.md) |
| UPSERT | `INSERT ... ON CONFLICT ... DO UPDATE` で、一意キー競合時の更新を原子的に実行する |
| WAL / 論理レプリケーション | 変更ログを利用した復旧・レプリケーション・CDC |
| 全文検索 | `tsvector` / `tsquery` で検索・ランキング。日本語の分かち書きは別途検討。仕組みは [index の 06](../index/06-fulltext.md) |
| VACUUM / Autovacuum | 不要な行バージョンの領域再利用やトランザクションID管理。詳しくは [postgres-mvcc の 02](../postgres-mvcc/02-vacuum-bloat.md) |
