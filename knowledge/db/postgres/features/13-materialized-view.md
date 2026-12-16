# Materialized View（マテリアライズドビュー）― 集計結果を保存しておく

対象: ダッシュボードやランキングなど、重い集計を何度も実行している開発者
ゴール: 普通のビュー・集計テーブルとの違いを理解し、REFRESH の方法（CONCURRENTLY を含む）と更新のスケジュールを設計できる

## 1. 普通のビューとの違い

| 観点 | ビュー | マテリアライズドビュー |
| --- | --- | --- |
| 中身 | クエリの定義だけ | クエリの結果を保存したテーブル |
| 参照するたび | 元のクエリを実行する | 保存済みの結果を読む |
| 鮮度 | 常に最新 | 最後に REFRESH した時点 |
| インデックス | 作れない | 作れる |

## 2. 基本形

```sql
CREATE MATERIALIZED VIEW daily_sales AS
SELECT order_date, shop_id, SUM(amount) AS total, COUNT(*) AS orders
FROM orders
GROUP BY order_date, shop_id;

CREATE INDEX ON daily_sales (shop_id, order_date);

-- 再計算
REFRESH MATERIALIZED VIEW daily_sales;
```

- 作成時にクエリを1回実行し、結果を保存する。`WITH NO DATA` を付けると空で作り、最初の REFRESH まで参照できない。
- 元の `orders` が変わっても、REFRESH するまで結果は変わらない。

## 3. REFRESH の2つの方法

| 方法 | 動き | 参照への影響 | 条件 |
| --- | --- | --- | --- |
| `REFRESH MATERIALIZED VIEW` | 全件を作り直して入れ替える | 完了まで SELECT も待たされる（ACCESS EXCLUSIVE ロック） | なし |
| `REFRESH MATERIALIZED VIEW CONCURRENTLY` | 新しい結果を作り、差分だけを反映する | SELECT を止めない | 全行を対象にした列だけの UNIQUE インデックスが必要。既に中身があること |

```sql
CREATE UNIQUE INDEX ON daily_sales (order_date, shop_id);
REFRESH MATERIALIZED VIEW CONCURRENTLY daily_sales;
```

- CONCURRENTLY は差分を計算する分、遅く、一時領域も使う。変化する行が多いと普通の REFRESH より大幅に遅いこともある。
- どちらも元のクエリを全件実行し直す。PostgreSQL 標準では、変わった部分だけを差分で更新すること（増分更新）はできない。

## 4. 更新のスケジュール

```sql
-- pg_cron で毎時0分に更新する
SELECT cron.schedule('refresh-daily-sales', '0 * * * *',
    $$REFRESH MATERIALIZED VIEW CONCURRENTLY daily_sales$$);
```

| 方法 | 向いている場面 |
| --- | --- |
| pg_cron（[拡張機能](./14-extensions.md)） | DB の中で完結させたい |
| アプリや外部のスケジューラ | 更新の成否を既存の監視に載せたい |
| 書き込み後にアプリが REFRESH | 更新頻度が低いマスタの集計 |

REFRESH が終わる前に次の REFRESH が始まらないよう、間隔は所要時間より十分長くする。

## 5. 代わりの手段

| 手段 | 鮮度 | コスト | 向いている場面 |
| --- | --- | --- | --- |
| 普通のビュー | 最新 | 参照のたびに集計 | 集計が軽い |
| マテリアライズドビュー | REFRESH の間隔ぶん遅れる | 定期的な全件再計算 | 数分〜1日の遅れを許容できる重い集計 |
| 集計テーブル + トリガー | ほぼ最新 | 書き込みのたびに更新。ロック競合に注意 | 単純な合計・件数を常に最新にしたい |
| 増分更新の拡張（pg_ivm など） | ほぼ最新 | 書き込み時に差分を反映 | 拡張を導入できる環境 |
| DWH・分析用 DB | バッチ・CDC 次第 | 別インフラ | 大規模な分析 |

## 6. 注意点

- 鮮度の要件（何分遅れてよいか）を先に決める。
- 元テーブルの定義を変えると、マテリアライズドビューの作り直しが必要になることがある。
- REFRESH 中は元テーブルを全件読むため、業務時間帯の負荷に注意する。
- マテリアライズドビューは RLS の対象にならない。テナント分離が必要なら、参照用のビューで絞るか権限で守る（[RLS](./12-row-level-security.md)）。

## 参考

- [Materialized Views](https://www.postgresql.org/docs/current/rules-materializedviews.html)
- [REFRESH MATERIALIZED VIEW](https://www.postgresql.org/docs/current/sql-refreshmaterializedview.html)
