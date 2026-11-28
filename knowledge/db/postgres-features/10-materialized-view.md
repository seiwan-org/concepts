# Materialized View（マテリアライズドビュー）― 集計結果を保存する

対象: 重い集計クエリを何度も実行している開発者
ゴール: マテリアライズドビューの効果と、鮮度・更新コストのトレードオフを説明できる

## できること

```sql
CREATE MATERIALIZED VIEW daily_sales AS
SELECT order_date, SUM(amount) AS total
FROM orders
GROUP BY order_date;

REFRESH MATERIALIZED VIEW daily_sales;
```

> `orders` を注文日ごとに集計し、売上合計を保存するマテリアライズドビュー `daily_sales` を作成する。`REFRESH` は集計を再実行して保存内容を更新する。

集計結果を物理保存し、参照時の集計負荷を削減する。

## 注意

- 元データの更新は自動的に反映されない。`REFRESH` が必要。
- 鮮度・更新コスト・ロックを考慮する。
