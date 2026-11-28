# 制約とインデックス ― グローバルインデックスが無いことの影響

対象: [宣言的パーティショニングの基本](./02-basics.md) を読んだ人
ゴール: 「主キーにパーティションキーを含めなければならない」理由を説明でき、一意性・外部キー・インデックス作成をパーティション化テーブルでどう設計するか判断できるようになる

関連: [インデックスの基礎](../index/01-basics.md) / [オンラインDDL](../postgres-lock/02-online-ddl.md)

---

## 1. インデックスはパーティションごとにある

親テーブルにインデックスを作ると、**各パーティションに同じ定義のインデックスが作られます**（PG11〜）。後から作ったパーティションや ATTACH したパーティションにも自動で作られます。

```sql
CREATE INDEX ON orders (customer_id);
-- orders_2026_10_customer_id_idx, orders_2026_11_customer_id_idx ... が作られる
```

親のインデックスは「器」で、実体は各パーティションのインデックスです。テーブルと同じ関係です。

```mermaid
flowchart TB
    pidx["orders_customer_id_idx<br>（親のインデックス。実体なし）"]
    i1["orders_2026_10 の B-Tree"]
    i2["orders_2026_11 の B-Tree"]
    i3["orders_2026_12 の B-Tree"]

    pidx -->|"各パーティションに作られる"| i1
    pidx -->|"各パーティションに作られる"| i2
    pidx -->|"各パーティションに作られる"| i3
```

PostgreSQL には **全パーティションをまたぐ1本のインデックス（グローバルインデックス）がありません**。ここから、この章の制限がすべて出てきます。

### 1.1 キーを使わない検索はパーティションの数だけ引く

`WHERE customer_id = 10` は、パーティションキー（`order_date`）を含まないのでプルーニングできません。36 個のパーティションがあれば、36 本の B-Tree をそれぞれ引きます。1本なら3〜4ページ読めば済む検索が、数十倍になります。

キーを含まない検索が主要なアクセスなら、そもそもそのキーで分けるべきか考え直します（[06章](./06-design-and-beyond.md)）。

## 2. 主キー・ユニーク制約にはパーティションキーが必要

```sql
ALTER TABLE orders ADD PRIMARY KEY (order_id);
-- ERROR:  unique constraint on partitioned table must include all partitioning columns

ALTER TABLE orders ADD PRIMARY KEY (order_id, order_date);  -- OK
```

### なぜか

各パーティションのユニークインデックスは、**自分のパーティションの中** の重複しか検査できません。

- `order_id` だけの一意性: 10月パーティションと11月パーティションに同じ `order_id` が入っても、どちらのインデックスも気づけない
- `(order_id, order_date)` の一意性: 同じ組は必ず同じパーティションに入る（キーで振り分けているから）。だからパーティション内の検査だけで全体の一意性が保証できる

制約の条件（公式ドキュメント）:

- 制約の列に **パーティションキーの列をすべて含める**
- パーティションキーが式や関数呼び出しのときは、主キー・ユニーク制約を作れない
- 排他制約（`EXCLUDE`）も同様で、キー列は等価比較でなければいけない

### 「ID だけで一意」をどう守るか

| 方法 | 内容 | 注意 |
| --- | --- | --- |
| ID を生成側で一意にする | `bigint GENERATED ALWAYS AS IDENTITY` や UUID で採番する。主キーは `(order_id, order_date)` | 生成が一意なので実務上は重複しない。ただし DB は **検査していない**（手で同じ値を入れれば入る） |
| ID 用の別テーブル | パーティションしない `order_ids (order_id PRIMARY KEY, order_date)` を持ち、同じトランザクションで書く | 書き込みが2倍になる。一意性は DB が保証する |
| キーを ID 側に寄せる | `order_id` で RANGE / HASH に分ける | 日付で古いものを捨てる運用はできなくなる（連番 ID なら範囲が時期とほぼ対応するので、ID の RANGE で代用することもある） |

## 3. 外部キー

| 向き | 対応 | 注意 |
| --- | --- | --- |
| パーティション化テーブル → 普通のテーブル（`orders.customer_id → customers`） | PG11〜 | 普通に使える |
| 普通のテーブル → パーティション化テーブル（`refunds → orders`） | PG12〜 | 参照先の列にユニーク制約が要る。つまり **参照する側もパーティションキーを持つ** 必要がある（`refunds (order_id, order_date) → orders (order_id, order_date)`） |

外部キーと運用の関係:

- パーティションを `DETACH` するとき、そのテーブルを参照している外部キーの検査が走り、参照元に `SHARE` ロックがかかります。
- パーティションを `DROP` するときも、参照されている行があれば失敗します。古いデータを捨てる運用をするテーブルは、**他から外部キーで参照させない** 設計のほうが楽です。

外部キーそのものの仕組みとロックは [外部キーと暗黙の行ロック](../postgres-lock/03-foreign-key.md) を参照。

## 4. `INSERT ... ON CONFLICT`

パーティション化テーブルでも使えます（PG11〜）。ただし衝突を判定するユニーク制約は上の条件を満たすもの、つまり **パーティションキーを含むもの** だけです。

```sql
INSERT INTO orders (order_id, order_date, customer_id, amount)
VALUES (1, '2026-11-15', 10, 1000)
ON CONFLICT (order_id, order_date) DO UPDATE SET amount = EXCLUDED.amount;
```

`ON CONFLICT (order_id)` とは書けません（そのユニーク制約が作れないため）。

## 5. インデックスを本番で足す

`CREATE INDEX CONCURRENTLY` は **パーティション化テーブル（親）には使えません**。親に普通の `CREATE INDEX` を流すと、全パーティションに書き込みを止めるロックがかかったまま作ることになります。

公式ドキュメントの手順で、パーティションごとに CONCURRENTLY で作ってから親に束ねます。

```sql
-- 1. 親に「器」だけ作る（ONLY を付けると子には作られず、INVALID の状態で作られる）
CREATE INDEX orders_amount_idx ON ONLY orders (amount);

-- 2. 各パーティションに CONCURRENTLY で作る
CREATE INDEX CONCURRENTLY orders_2026_10_amount_idx ON orders_2026_10 (amount);
CREATE INDEX CONCURRENTLY orders_2026_11_amount_idx ON orders_2026_11 (amount);

-- 3. 親のインデックスに取り付ける
ALTER INDEX orders_amount_idx ATTACH PARTITION orders_2026_10_amount_idx;
ALTER INDEX orders_amount_idx ATTACH PARTITION orders_2026_11_amount_idx;
-- すべて取り付けると、親のインデックスが自動で VALID になる
```

主キー・ユニーク制約も同じ流れで作れます（`ALTER TABLE ONLY orders ADD UNIQUE ...` → 各パーティションに作る → `ALTER INDEX ... ATTACH PARTITION`）。`CREATE INDEX CONCURRENTLY` 自体の落とし穴は [オンラインDDL 4節](../postgres-lock/02-online-ddl.md) を参照。

## 6. パーティションごとに違うインデックス

パーティションは普通のテーブルなので、**特定のパーティションにだけインデックスを足す** こともできます。

- 直近のパーティション: 更新が多いので、インデックスは最小限にする
- 古いパーティション: 読むだけなので、分析用のインデックスを足す
- 時系列で挿入順に並んでいるパーティション: B-Tree の代わりに小さな **BRIN** インデックスで足りることがある

## 7. まとめ

- インデックスはパーティションごとに作られる。グローバルインデックスは無い
- だから主キー・ユニーク制約にはパーティションキーを含める必要がある
- 「ID だけで一意」は、採番で担保するか、別テーブルで担保する
- パーティション化テーブルを参照する外部キーは PG12〜。古いデータを DROP するテーブルは参照させないほうが楽
- 親に `CREATE INDEX CONCURRENTLY` はできない。`ON ONLY` → 子に CONCURRENTLY → `ATTACH` の手順を使う

## 参考

- PostgreSQL 文書 5.13.2 Declarative Partitioning（インデックスと制限）: https://www.postgresql.org/docs/current/ddl-partitioning.html
- CREATE INDEX（`ON ONLY`）: https://www.postgresql.org/docs/current/sql-createindex.html
- ALTER INDEX（`ATTACH PARTITION`）: https://www.postgresql.org/docs/current/sql-alterindex.html
