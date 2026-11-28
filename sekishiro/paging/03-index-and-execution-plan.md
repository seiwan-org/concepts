# インデックスと実行計画

Keyset の境界に到達しやすく、かつ結果をソート順に読みやすいインデックスを検討します。上記の SQL Server の例では、候補の一つは次です。

```sql
CREATE INDEX IX_Users_Role_CreatedAt_Id
ON dbo.Users (Role, CreatedAt DESC, Id DESC)
INCLUDE (Name);
```

`Role` を等価条件で絞り、その範囲を `CreatedAt, Id` の順に読むことを狙っています。`INCLUDE` は選択列の取得をインデックス内で完結させ、追加の参照を減らすための候補です。インデックスは容量や書き込みコストを増やすため、実データ、選択率、他のクエリ、更新頻度を考慮して決めます。複数の検索条件やソートを一つのインデックスで常に最適化できるわけではありません。

実行計画では Index Seek / Scan、明示的な Sort、Key Lookup、推定行数と実際の行数の差を確認します。Seek があっても残余条件による読み飛ばしや Lookup が多ければ高コストになり得ます。逆に Scan が常に悪いわけではありません。B+Tree、複合インデックスの列順、カバリング、論理読み取りを関連付けて理解し、実測で判断します。

[目次に戻る](./README.md)
