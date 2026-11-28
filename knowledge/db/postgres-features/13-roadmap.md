# 学習ロードマップ

対象: PostgreSQL の機能を設計に活かしたい開発者
ゴール: どの順番で学ぶと設計力につながるかを把握する

| 優先順位 | 学習項目 | 設計力 |
| --- | --- | --- |
| 1 | MVCC・分離レベル | 同時実行制御 |
| 2 | Range・Exclusion Constraint | 整合性 |
| 3 | 行ロック・Advisory Lock | 排他制御 |
| 4 | B-Tree・GIN・GiST・BRIN | 検索性能 |
| 5 | SKIP LOCKED | 並列処理 |
| 6 | WAL・論理レプリケーション・CDC | 分散設計 |
| 7 | JSONB | データモデリング |
| 8 | LISTEN / NOTIFY | イベント駆動 |
| 9 | VACUUM・Autovacuum | DB 内部・運用 |
| 10 | RLS | セキュリティ |

> DB の機能を知るとアーキテクチャの選択肢が増える。Redis、メッセージキュー、検索エンジンなどを最初から追加せず、要件・負荷・障害時の保証を整理し、PostgreSQL 単体で満たせる範囲を検討する。

## 参考資料

- [PostgreSQL公式ドキュメント](https://www.postgresql.org/docs/current/)
- [Range Types](https://www.postgresql.org/docs/current/rangetypes.html)
- [Index Types](https://www.postgresql.org/docs/current/indexes-types.html)
- [Explicit Locking](https://www.postgresql.org/docs/current/explicit-locking.html)
- [Row Security Policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
