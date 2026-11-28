# UPSERT（INSERT ... ON CONFLICT）― 無ければ作る・あれば更新する

対象: 「存在すれば更新、無ければ挿入」を同時実行でも安全に書きたい開発者
ゴール: ON CONFLICT の構文・競合判定の仕組み・落とし穴を理解し、MERGE との違いを説明できる

## 1. 素朴な実装の問題

「SELECT して無ければ INSERT、あれば UPDATE」は、同時に2つ走ると両方が「無い」と判断して INSERT し、片方が UNIQUE 違反で落ちる。リトライを書けば直るが面倒で、書き漏れやすい。

`INSERT ... ON CONFLICT` は、この判断と書き込みを1文で原子的に行う。

## 2. 構文

```sql
INSERT INTO テーブル (列...) VALUES (...)
ON CONFLICT [競合対象] DO NOTHING
-- または
ON CONFLICT 競合対象 DO UPDATE SET 列 = 値 [WHERE 条件]
```

| 競合対象の書き方 | 意味 |
| --- | --- |
| `(col1, col2)` | その列の組の UNIQUE インデックス／制約で競合を判定する |
| `ON CONSTRAINT 制約名` | 制約名で指定する |
| `(col) WHERE 条件` | 部分 UNIQUE インデックスを指定する |
| 省略 | どの UNIQUE／排他制約での競合でも DO NOTHING する（DO NOTHING のときだけ省略できる） |

## 3. 例

### カウンタを増やす

```sql
CREATE TABLE page_views (
    path  TEXT PRIMARY KEY,
    count BIGINT NOT NULL
);

INSERT INTO page_views (path, count) VALUES ('/top', 1)
ON CONFLICT (path) DO UPDATE
SET count = page_views.count + 1;
```

> `/top` の行が無ければ count = 1 で作り、あれば既存の count を 1 増やす。

### 入力値で上書きする ― EXCLUDED

```sql
INSERT INTO products (sku, name, price, updated_at)
VALUES ('A-001', 'ペン', 120, now())
ON CONFLICT (sku) DO UPDATE
SET name = EXCLUDED.name,
    price = EXCLUDED.price,
    updated_at = EXCLUDED.updated_at
WHERE products.updated_at < EXCLUDED.updated_at;
```

- `EXCLUDED` は「挿入しようとして弾かれた行」を指す。
- `WHERE` を付けると、より新しいデータのときだけ更新する（古いイベントの後着で上書きされるのを防ぐ）。

### 重複を無視して取り込む

```sql
INSERT INTO events (event_id, payload) VALUES (...)
ON CONFLICT (event_id) DO NOTHING;
```

メッセージの重複配信に対する冪等な取り込みに使う。

## 4. 仕組み ― なぜ同時実行で安全か

1. まず UNIQUE インデックスで競合する行を探す。
2. 無ければ挿入を試みる。その間に別のトランザクションが同じキーを挿入していたら、相手の結末を待つ。
3. 相手がコミットしたら、挿入をやめて UPDATE（または何もしない）に切り替える。

READ COMMITTED でも「INSERT か UPDATE のどちらかが必ず成功する」ことが保証される。

## 5. 落とし穴

| 落とし穴 | 内容 |
| --- | --- |
| 1文に同じキーが2回 | `VALUES ('a',1), ('a',2) ... DO UPDATE` は「同じ行を2回更新できない」エラーになる。事前に重複を除く |
| 採番の欠番 | DO UPDATE や DO NOTHING になってもシーケンスは消費される。ID に欠番が生じる |
| RETURNING | DO NOTHING で弾かれた行は RETURNING に出てこない。既存行の ID が欲しいなら別途 SELECT する |
| 競合対象と一致しないインデックス | 競合対象に書いた列と完全に一致する UNIQUE インデックスが無いとエラーになる |
| 排他制約 | DO UPDATE の競合対象に排他制約は使えない（[Exclusion Constraint](./01-exclusion-constraint.md)） |
| 別の UNIQUE 違反 | 競合対象に指定していない別の UNIQUE 制約に違反した場合は、普通にエラーになる |

## 6. INSERT されたか UPDATE されたかを知る

```sql
INSERT INTO page_views (path, count) VALUES ('/top', 1)
ON CONFLICT (path) DO UPDATE SET count = page_views.count + 1
RETURNING path, count, (xmax = 0) AS inserted;
```

新しく挿入された行は `xmax` が 0 になることを利用した書き方。広く使われているが、公式に保証された仕様ではない。

## 7. MERGE との違い

PostgreSQL 15 から SQL 標準の `MERGE` も使える。

| 観点 | INSERT ... ON CONFLICT | MERGE |
| --- | --- | --- |
| 同時実行 | 競合を検知して UPDATE に切り替える | 同時に INSERT が走ると UNIQUE 違反になりうる |
| できること | 挿入 or 更新 or 何もしない | 条件ごとに挿入・更新・削除を書き分けられる |
| 入力 | VALUES や SELECT | 別テーブルやサブクエリと突き合わせる |
| RETURNING | 使える | PostgreSQL 17 から |

1行単位の「無ければ作る」は ON CONFLICT、テーブル同士の同期処理（差分の取り込み）は MERGE が向く。

## 参考

- [INSERT: ON CONFLICT Clause](https://www.postgresql.org/docs/current/sql-insert.html#SQL-ON-CONFLICT)
- [MERGE](https://www.postgresql.org/docs/current/sql-merge.html)
