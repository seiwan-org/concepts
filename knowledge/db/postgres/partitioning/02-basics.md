# 宣言的パーティショニングの基本 ― RANGE・LIST・HASH の書き方

対象: [なぜテーブルを分けるのか](./01-why.md) を読んだ人
ゴール: 3つの分割方式を使い分けて、パーティション化テーブルを作れるようになる。行がどのパーティションに入るか（入らずにエラーになるか）を説明できるようになる

---

## 1. 宣言的パーティショニングとは

PostgreSQL 10 から、`CREATE TABLE ... PARTITION BY` で「このテーブルはこの列で分ける」と **宣言** できるようになりました。これを **宣言的パーティショニング** と呼びます。

それ以前は、テーブル継承（`INHERITS`）とトリガーで手作りしていました（6節）。古い記事でトリガーを書いている例は、この旧方式です。今から作るなら宣言的パーティショニングを使います。

主な機能が揃った時期の目安:

| バージョン | 主な追加 |
| --- | --- |
| 10 | 宣言的パーティショニング（RANGE / LIST） |
| 11 | HASH、デフォルトパーティション、親に作ったインデックスの自動伝播、主キー・ユニーク制約、実行時プルーニング、キー更新による行の移動 |
| 12 | 外部キーでパーティション化テーブルを参照できる、`ATTACH PARTITION` のロックが軽くなる、パーティションが多いときの性能改善 |
| 14 | `DETACH PARTITION ... CONCURRENTLY` |

## 2. 3つの分割方式

| 方式 | 指定のしかた | 向いているもの |
| --- | --- | --- |
| RANGE | 値の範囲（`FROM ... TO ...`） | 日時・連番。古い順に捨てるデータ |
| LIST | 値の列挙（`IN (...)`） | 地域・種別・テナント区分など、値の種類が決まっているもの |
| HASH | ハッシュ値の剰余（`MODULUS n, REMAINDER r`） | 自然な範囲や区分が無いが、均等に N 分割したいもの |

### 2.1 RANGE

```sql
CREATE TABLE orders (
    order_id    bigint      NOT NULL,
    customer_id bigint      NOT NULL,
    order_date  date        NOT NULL,
    amount      numeric
) PARTITION BY RANGE (order_date);

CREATE TABLE orders_2026_10 PARTITION OF orders
    FOR VALUES FROM ('2026-10-01') TO ('2026-11-01');
CREATE TABLE orders_2026_11 PARTITION OF orders
    FOR VALUES FROM ('2026-11-01') TO ('2026-12-01');
```

- **下限は含み、上限は含まない**。`2026-11-01` の行は `orders_2026_11` に入ります。隣り合うパーティションで同じ境界値を書いてよいのはこのためです。
- 範囲が重なるパーティションを作ろうとするとエラーになります。
- 複数列も指定できます（`PARTITION BY RANGE (a, b)`）。ただしパーティション数が増えやすいので控えめに。
- 端は `MINVALUE` / `MAXVALUE` で表せます。

### 2.2 LIST

```sql
CREATE TABLE stores (
    store_id bigint NOT NULL,
    region   text   NOT NULL,
    name     text
) PARTITION BY LIST (region);

CREATE TABLE stores_east PARTITION OF stores FOR VALUES IN ('tokyo', 'chiba', 'saitama');
CREATE TABLE stores_west PARTITION OF stores FOR VALUES IN ('osaka', 'kyoto');
```

`NULL` を受けるパーティションも作れます（`IN (NULL)`）。

### 2.3 HASH

```sql
CREATE TABLE events (
    event_id  bigint NOT NULL,
    tenant_id bigint NOT NULL,
    payload   jsonb
) PARTITION BY HASH (tenant_id);

CREATE TABLE events_p0 PARTITION OF events FOR VALUES WITH (MODULUS 4, REMAINDER 0);
CREATE TABLE events_p1 PARTITION OF events FOR VALUES WITH (MODULUS 4, REMAINDER 1);
CREATE TABLE events_p2 PARTITION OF events FOR VALUES WITH (MODULUS 4, REMAINDER 2);
CREATE TABLE events_p3 PARTITION OF events FOR VALUES WITH (MODULUS 4, REMAINDER 3);
```

- 「`tenant_id` のハッシュ値 ÷ 4 の余り」で振り分けます。
- 使えるプルーニングは **等価条件**（`tenant_id = 42`）だけです。範囲条件では絞れません。
- 古いデータを捨てる用途には使えません（時期がすべてのパーティションに混ざるため）。
- 後から数を変えるのは大変です。4 → 8 にするには、各パーティションを分割し直すことになります。最初に余裕のある数（2 のべき乗が分割し直しやすい）を選びます。

## 3. 行の振り分け（タプルルーティング）

親テーブルに `INSERT` すると、PostgreSQL がキーの値を見て、該当するパーティションに入れます。これを **タプルルーティング** と呼びます。

```sql
INSERT INTO orders VALUES (1, 10, '2026-11-15', 1000);  -- orders_2026_11 に入る
INSERT INTO orders VALUES (2, 10, '2026-12-01', 1000);  -- 該当するパーティションが無い
-- ERROR:  no partition of relation "orders" found for row
```

**該当するパーティションが無い行はエラーになります**。自動では作られません。月が変わる前に翌月のパーティションを作っておく仕組みが要ります（[05章](./05-operations.md)）。

`UPDATE` でキーの値を変えると、行は別のパーティションへ **移動** します（PG11〜）。内部的には「元のパーティションから DELETE して、新しいパーティションに INSERT」です。

パーティションに直接 `INSERT` することもできます。そのパーティションの範囲外の値ならエラーになります。

## 4. デフォルトパーティション

どのパーティションにも当てはまらない行を受け止める「その他」の箱です（PG11〜）。

```sql
CREATE TABLE orders_default PARTITION OF orders DEFAULT;
```

エラーを避けられて便利に見えますが、注意点があります。

- 後から `orders_2026_12` を足すとき、PostgreSQL は **デフォルトパーティションに12月の行が入っていないか全件確かめます**。その間、デフォルトパーティションは `ACCESS EXCLUSIVE` でロックされます（[05章](./05-operations.md)）。
- 12月の行が既に入っていると、パーティションを足せません。先に移す必要があります。
- `DETACH PARTITION ... CONCURRENTLY` は、デフォルトパーティションがあると使えません。

時系列の RANGE では、デフォルトパーティションは置かず、**先回りでパーティションを作る** ほうが扱いやすいことが多いです。置く場合は「空であること」を監視し、行が入ったら気づけるようにします。

## 5. サブパーティション

パーティション自身をさらにパーティション化できます。

```sql
CREATE TABLE orders_2026_11 PARTITION OF orders
    FOR VALUES FROM ('2026-11-01') TO ('2026-12-01')
    PARTITION BY HASH (customer_id);

CREATE TABLE orders_2026_11_p0 PARTITION OF orders_2026_11
    FOR VALUES WITH (MODULUS 4, REMAINDER 0);
-- ...
```

月 × 4 分割なら、3年で 36 × 4 = 144 個です。サブパーティションはすぐ数が増えるので、「特定のパーティションだけ大きくなりすぎる」など理由があるときだけ使います。

## 6. 旧方式: テーブル継承

宣言的パーティショニングの前は、次のように作っていました。

1. 親テーブルを普通に作る
2. 子テーブルを `INHERITS (親)` で作り、範囲を `CHECK` 制約で書く
3. 親への INSERT を子へ回す **トリガー** を書く
4. `constraint_exclusion` で、CHECK 制約を見て不要な子を計画から外す

宣言的パーティショニングとの主な違い:

| 項目 | 宣言的 | 継承 |
| --- | --- | --- |
| 行の振り分け | 組み込み（速い） | トリガーかルールを自分で書く（遅い） |
| 範囲の重なりの検査 | される | されない |
| 子だけの列 | 持てない | 持てる |
| 不要な子の除外 | パーティションプルーニング（計画時＋実行時） | constraint exclusion（計画時のみ。子が数百を超えると遅い） |

今は継承を選ぶ理由はほぼありません。古いシステムで見かけたら「これは旧方式だ」と分かれば十分です。

## 7. 普通のテーブルとの関係

- パーティションは **普通のテーブル** です。直接 `SELECT` でき、テーブルスペースや `fillfactor` などの設定もパーティションごとに変えられます。
- 親とパーティションの列は **完全に同じ** でなければいけません。パーティションだけに列を足すことはできません。
- 普通のテーブルを、その場でパーティション化テーブルに変えることはできません。その逆もできません。ただし既存のテーブルを **パーティションとして取り込む**（`ATTACH`）ことと、パーティションを **切り離して普通のテーブルに戻す**（`DETACH`）ことはできます（[05章](./05-operations.md)）。

## 8. まとめ

- `PARTITION BY RANGE / LIST / HASH` で宣言し、`PARTITION OF ... FOR VALUES` で子を作る
- RANGE は下限を含み上限を含まない
- 該当するパーティションが無い行はエラー。自動では作られない
- デフォルトパーティションは便利だが、後でパーティションを足すときのスキャンとロックに注意
- 旧方式（継承＋トリガー）は、古い記事やシステムを読むための知識

## 参考

- PostgreSQL 文書 5.13 Table Partitioning: https://www.postgresql.org/docs/current/ddl-partitioning.html
- CREATE TABLE（`PARTITION BY` / `PARTITION OF`）: https://www.postgresql.org/docs/current/sql-createtable.html
