---
authors: [seiwan]
created: 2026-11-28
updated: 2026-11-28
---

# Postgres のパーティショニング

PostgreSQL の宣言的パーティショニングを、使うべきかの判断から、基本の書き方・プルーニング・制約とインデックス・運用（ATTACH/DETACH とロック）・設計の落とし穴まで学ぶ。最後にシャーディングや NoSQL のパーティションとの違いを整理する。

| 順番 | ドキュメント | 内容 |
| --- | --- | --- |
| 01 | [なぜテーブルを分けるのか](./01-why.md) | 得られるもの・向いている場面と向いていない場面 |
| 02 | [宣言的パーティショニングの基本](./02-basics.md) | RANGE / LIST / HASH・デフォルト・サブパーティション |
| 03 | [プルーニングと実行計画](./03-pruning.md) | 計画時と実行時のプルーニング・EXPLAIN の読み方・partitionwise |
| 04 | [制約とインデックス](./04-constraints-indexes.md) | 主キーの制限・グローバルインデックスが無いこと・外部キー |
| 05 | [運用: パーティションの追加・切り離しとロック](./05-operations.md) | ATTACH / DETACH・古いデータの削除・pg_partman・既存テーブルの移行 |
| 06 | [設計の落とし穴と、シャーディング・NoSQL との違い](./06-design-and-beyond.md) | キーと数の決め方・アンチパターン・Citus / postgres_fdw・NoSQL |
