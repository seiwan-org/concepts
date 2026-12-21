# データストアごとの違い

対象: 一覧画面・一覧 API を設計するアプリ開発者
ゴール: RDB・DynamoDB・Elasticsearch でのページングの方法と、それぞれの留意点の違いを説明できるようになる

| データストア | 代表的な方法 | 留意点 |
| --- | --- | --- |
| SQL Server | `OFFSET ... FETCH`、`WHERE` + `TOP` | `ORDER BY` とインデックスを実行計画で確認する |
| PostgreSQL / MySQL | `LIMIT ... OFFSET`、`WHERE` + `LIMIT` | 順序を一意にし、DB ごとのプランを確認する |
| DynamoDB | `LastEvaluatedKey` を次回の `ExclusiveStartKey` に渡す | `Query` は 1 回に最大 1 MB を読み取り、フィルターは読み取り後に適用される。空の結果でも続きがあり得る |
| Elasticsearch | `from` / `size`、`search_after` | 深いページはコストが高い。順序を安定させ、必要なら Point in Time を併用する |

DynamoDB の `LastEvaluatedKey` が存在しても、次に条件に合う項目が必ず存在するわけではありません。キーが返らなくなるまで継続できます。Elasticsearch の `search_after` は同じクエリ・ソートを使い、前回末尾のソート値を渡します。詳細は各製品の公式資料を参照してください。

[目次に戻る](./README.md)
