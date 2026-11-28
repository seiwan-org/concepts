# プルーニングと実行計画 ― 不要なパーティションを読まない仕組み

対象: [宣言的パーティショニングの基本](./02-basics.md) を読んだ人
ゴール: EXPLAIN を見て、プルーニングが効いているか・いつ（計画時か実行時か）効いたかを判断できる。効かない書き方を避けられるようになる

---

## 1. プルーニングとは

**パーティションプルーニング** は、WHERE 句の条件とパーティションの範囲を突き合わせ、「このパーティションには該当行が無い」と証明できたものを読まない最適化です。既定で有効です（`enable_partition_pruning = on`）。

公式ドキュメントの例を `orders`（月ごとの RANGE）に置き換えると次のようになります。

```sql
EXPLAIN SELECT count(*) FROM orders WHERE order_date >= DATE '2026-11-01';
```

プルーニングが無いと、全パーティションを読みます。

```text
Aggregate
  ->  Append
        ->  Seq Scan on orders_2026_09
              Filter: (order_date >= '2026-11-01'::date)
        ->  Seq Scan on orders_2026_10
              Filter: (order_date >= '2026-11-01'::date)
        ->  Seq Scan on orders_2026_11
              Filter: (order_date >= '2026-11-01'::date)
```

プルーニングが効くと、11月だけになります。

```text
Aggregate
  ->  Seq Scan on orders_2026_11
        Filter: (order_date >= '2026-11-01'::date)
```

ポイント:

- プルーニングは **パーティションの境界定義だけ** を使います。インデックスの有無とは関係ありません。
- パーティションごとの結果をつなぐノードが `Append`（並び順を保つなら `Merge Append`）です。EXPLAIN でこの下に並ぶパーティションの数を見ます。

## 2. いつ絞り込むか: 3つのタイミング

```mermaid
flowchart LR
    plan["計画時<br>定数で絞る"]
    init["実行の初期化時<br>パラメータで絞る"]
    exec["実行中<br>サブクエリ・結合の値で絞る"]

    plan -->|"値が分かっていれば"| init
    init -->|"まだ分からなければ"| exec
```

| タイミング | 絞れる条件の例 | EXPLAIN での見え方 |
| --- | --- | --- |
| 計画時 | `order_date >= '2026-11-01'`（定数） | 外されたパーティションは計画に出てこない |
| 実行の初期化時 | `PREPARE` 文のパラメータ（`$1`）、汎用プランの値 | `Subplans Removed: N` と表示される |
| 実行中 | サブクエリの結果、ネステッドループ結合の内側に渡る値 | `EXPLAIN ANALYZE` で `(never executed)`、または `loops` の数が少ない |

計画時と実行の初期化時をまとめて「計画時と実行時」と言うことも多いです。実行時プルーニングは PG11 からです。

注意: 実行の初期化時に外されたパーティションも、**実行開始時にロックは取られます**（公式ドキュメント）。パーティションが非常に多いと、使わないパーティションのロックだけでも負荷になります。

## 3. 効かない書き方

プルーニングは「キーと定数（またはパラメータ）を比べる単純な条件」で効きます。次のような書き方では効かないか、弱くなります。

| 書き方 | 理由 | 直し方 |
| --- | --- | --- |
| WHERE にパーティションキーが無い（`WHERE order_id = 123`） | 境界と突き合わせる材料が無い | キーも条件に足す（`AND order_date = ...`）。足せないならキーの選び方を見直す |
| キーに関数をかける（`WHERE date_trunc('month', order_date) = '2026-11-01'`） | 式の結果と境界の関係を証明できない | 範囲条件に書き換える（`order_date >= '2026-11-01' AND order_date < '2026-12-01'`） |
| 型が違う比較（`timestamptz` の列を `date` の境界で切って、別の型で比べる等） | 暗黙の型変換で比較が単純でなくなる | キー列と同じ型の値で比べる |
| `OR` で別の列と混ぜる（`order_date >= ... OR customer_id = 1`） | どちらかが成り立てば全パーティションが候補 | クエリを分けて `UNION ALL` にする |
| HASH パーティションで範囲条件（`tenant_id BETWEEN 1 AND 10`） | ハッシュ値は範囲と関係しない | 等価条件か `IN (...)` にする |

`now()` や `CURRENT_DATE` との比較は、計画時には値が決まらないため **実行時プルーニング** で絞られます。宣言的パーティショニングでは効きますが、旧方式の constraint exclusion では効きません。

## 4. EXPLAIN で確かめる手順

1. `EXPLAIN (ANALYZE, BUFFERS)` を実行する
2. `Append` / `Merge Append` の下にあるパーティション数を数える。想定より多ければ計画時に絞れていない
3. `Subplans Removed` があれば、実行の初期化時に絞れている
4. `(never executed)` のパーティションは実行中に外れている
5. 実際に読まれたパーティションの `Buffers` を見て、読んだ量が想定どおりか確かめる

アプリが ORM やドライバ経由で **プリペアドステートメント** を使う場合、5回目以降は汎用プラン（パラメータの値を見ないプラン）に切り替わることがあります。そのときは計画時プルーニングが効かず、実行時プルーニングに頼ることになります。手元の `psql` で定数を書いて試すと効いているのに、本番では遅い、という食い違いはこれが原因のことがあります。

## 5. partitionwise join / aggregate

同じキーで同じように分けた2つのテーブルを結合するとき、「パーティション同士を対にして結合し、結果をつなぐ」計画を作れます。集計も、パーティションごとに集計してから合わせられます。

```mermaid
flowchart TB
    subgraph pw["partitionwise join"]
        a2["orders_2026_10"] -->|"10月同士"| j2["Join"]
        b2["order_items_2026_10"] -->|"10月同士"| j2
        a3["orders_2026_11"] -->|"11月同士"| j3["Join"]
        b3["order_items_2026_11"] -->|"11月同士"| j3
    end
    subgraph normal["通常の結合"]
        a1["orders 全体"] -->|"まとめて結合"| j1["Hash Join"]
        b1["order_items 全体"] -->|"まとめて結合"| j1
    end
```

| 設定 | 既定値 | 効果 |
| --- | --- | --- |
| `enable_partitionwise_join` | off | パーティション単位で結合する |
| `enable_partitionwise_aggregate` | off | パーティション単位で集計する（`GROUP BY` にキーが含まれると特に効く） |

既定で off なのは、計画を立てる時間とメモリが増えるためです。分析系のクエリで、両テーブルが同じキー・同じ境界で分かれているときに試す価値があります。

## 6. まとめ

- プルーニングは境界定義だけで判断する。インデックスとは無関係
- 計画時・実行の初期化時・実行中の3段階で絞る。EXPLAIN での見え方が違う
- キーに関数をかける・キーを WHERE に書かない・HASH に範囲条件、では絞れない
- プリペアドステートメントの汎用プランでは計画時プルーニングが効かない
- partitionwise join / aggregate は既定で off。分析系で試す

## 参考

- PostgreSQL 文書 5.13.4 Partition Pruning: https://www.postgresql.org/docs/current/ddl-partitioning.html
- `enable_partitionwise_join` などの設定: https://www.postgresql.org/docs/current/runtime-config-query.html
