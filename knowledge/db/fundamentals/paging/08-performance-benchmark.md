# 性能検証の進め方

対象: 一覧画面・一覧 API を設計するアプリ開発者
ゴール: Offset と Keyset の性能を条件をそろえて比べる手順を組み立て、チェックリストで設計をレビューできるようになる

1. 実際に近い分布のデータを 1 万・10 万・100 万件用意し、DB のバージョン、ハードウェア、データ分布、インデックスを記録する。
2. 同じフィルター・ソート・ページサイズで Offset と Keyset を比較する。ページ 1・100・1,000・10,000 を候補にし、存在しないページは除外する。
3. インデックスの有無、検索条件、単一列と複数列のソート、総件数取得の有無を変える。Keyset の境界値は対象ページの直前の実データから事前に用意し、その取得コストは別に記録する。
4. SQL Server では `SET STATISTICS IO ON;` と `SET STATISTICS TIME ON;` を有効にし、実際の実行計画、論理読み取り、CPU 時間、経過時間、返却件数を記録する。総件数のクエリも別に測る。
5. ウォーム／コールドキャッシュの条件や同時負荷を明記し、複数回の結果とばらつきを比較する。運用環境のキャッシュを不用意に消さず、必要な実験は専用環境で行う。

概念的には、1 ページ 50 件の 10,000 ページ目を Offset で取得すると、49 万 9,950 件を飛ばして 50 件を返します。Keyset は直前の境界を既知とし、適切なインデックスで必要な範囲を探せる場合、深さに比例する読み飛ばしを避けられます。これは行数の概念図であり、実際の I/O、フィルタリング、探索、ソートや境界値取得のコストではありません。

## 設計レビューのチェックリスト

- [ ] 表示の操作とデータ量に応じて方式を選んだか。任意ページへの移動が本当に必要か。
- [ ] `ORDER BY` は一意か。複数列の境界値、ソート方向、NULL、時刻の精度を扱っているか。
- [ ] 更新・削除・追加時の重複や欠落の許容範囲と、必要なスナップショットの範囲を決めたか。
- [ ] 件数が必要か。集計コストと一覧との時点差を確認したか。
- [ ] ページサイズ、Cursor の検証・改ざん対策、各リクエストの認可を定義したか。
- [ ] 実データに近い条件で実行計画、論理読み取り、応答時間を測定したか。
- [ ] 検索条件変更、空結果、失敗時の再試行、戻る操作とアクセシビリティを考慮したか。

## 参考資料

- [Microsoft: Pagination](https://learn.microsoft.com/ja-jp/ef/core/querying/pagination)
- [Microsoft: Efficient querying](https://learn.microsoft.com/en-us/ef/core/performance/efficient-querying)
- [PostgreSQL: LIMIT and OFFSET](https://www.postgresql.org/docs/current/queries-limit.html)
- [AWS: Paginating table query results in DynamoDB](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Query.Pagination.html)
- [Elastic: Paginate search results](https://www.elastic.co/docs/reference/elasticsearch/rest-apis/paginate-search-results)

[目次に戻る](./README.md)
