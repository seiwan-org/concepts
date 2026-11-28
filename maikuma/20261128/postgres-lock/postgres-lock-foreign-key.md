# エッジケース: 外部キーと暗黙の行ロック

対象: [PostgreSQLのロックの基礎](./postgres-lock-basics.md) を読んだ人
ゴール: 「子テーブルに INSERT しただけなのに親テーブルの更新が詰まった」「書いた覚えのない行でデッドロックした」を、**外部キーが裏で取る行ロック** で説明できるようになる

関連: [オンラインDDL](./postgres-lock-online-ddl.md) / [MVCCの基礎](../postgres-mvcc/postgres-mvcc-basics.md)

---

## 1. 外部キーは裏で SELECT ... FOR KEY SHARE を発行している

外部キー制約は、PostgreSQL 内部では **トリガー** として実装されています。子テーブルに行を入れると、トリガーが親テーブルに対しておおよそ次のクエリを実行します。

```sql
-- orders(customer_id) REFERENCES customers(id) のとき、
-- INSERT INTO orders (customer_id, ...) VALUES (1, ...) で裏で走るもの
SELECT 1 FROM ONLY customers x WHERE id = 1 FOR KEY SHARE OF x;
```

つまり、**子に INSERT したトランザクションは、COMMIT まで親行に `FOR KEY SHARE` ロックを持ち続けます**。
「親行が存在すること」を確認するだけでなく、「確認したあと、自分がコミットするまでに親行が消されたりキーが変えられたりしない」ことを保証するためです。

同様に、親側を消す・キーを変えるときは、子テーブルを検索して参照が無いかを確認します。

| 操作 | 裏で起きること |
|---|---|
| 子に INSERT / 子の FK 列を UPDATE | 親行に `FOR KEY SHARE` |
| 親を DELETE / 親のキー列を UPDATE | 親行に `FOR UPDATE` + 子テーブルを検索（`ON DELETE CASCADE` なら子の行も削除・ロック） |
| 親のキー以外の列を UPDATE | 親行に `FOR NO KEY UPDATE`（子は見に行かない） |

---

## 2. 衝突表をもう一度

基礎編の行ロック衝突表を、外部キーの文脈で読み直します。

| 要求 \ 保持中 | KEY SHARE | SHARE | NO KEY UPDATE | UPDATE |
|---|---|---|---|---|
| FOR KEY SHARE（子のINSERT） | | | | × |
| FOR SHARE | | | × | × |
| FOR NO KEY UPDATE（親の普通のUPDATE） | | × | × | × |
| FOR UPDATE（親のDELETE・キー変更） | × | × | × | × |

### ケースA: 親の普通の UPDATE は止まらない

```sql
-- T1                                       -- T2
BEGIN;
INSERT INTO orders (customer_id) VALUES (1);
  -- customers id=1 に KEY SHARE
                                            UPDATE customers SET name = 'B' WHERE id = 1;
                                              -- NO KEY UPDATE → KEY SHARE と衝突しない → 待たない
```

これは PostgreSQL 9.3 で `FOR KEY SHARE` / `FOR NO KEY UPDATE` が導入されたおかげです。それ以前は外部キーチェックが `FOR SHARE` を使っていたため、**子への INSERT 中は親行の UPDATE が全部待たされる** という問題がありました（古い記事で「外部キーは遅い・詰まる」と言われる一因）。

### ケースB: 親の DELETE・キー変更は止まる

```sql
-- T1                                       -- T2
BEGIN;
INSERT INTO orders (customer_id) VALUES (1);
                                            DELETE FROM customers WHERE id = 1;
                                              -- FOR UPDATE → KEY SHARE と衝突 → T1 の終了待ち
```

当然の挙動です。T1 がコミットすれば T2 は「参照あり」で外部キー違反、T1 がロールバックすれば削除に成功します。

---

## 3. 「キー列」の範囲が思ったより広い

ここが一番の落とし穴です。行ロックでいう「キー列」は、主キーだけではありません。

> **外部キーから参照されうる一意インデックスに含まれる列**（部分インデックス・式インデックスを除く）

実際にその列を外部キーが参照しているかどうかは関係ありません。つまり、

```sql
CREATE TABLE customers (
  id    bigint PRIMARY KEY,
  email text UNIQUE,      -- ← 一意インデックスがある
  name  text
);
```

この `email` を更新する UPDATE は **「キー列の更新」扱い** になり、`FOR NO KEY UPDATE` ではなく **`FOR UPDATE`** を取ります。その結果、子への INSERT（KEY SHARE）と衝突します。

| UPDATE する列 | 親行に取るロック | 子のINSERTと |
|---|---|---|
| `name` | FOR NO KEY UPDATE | 衝突しない |
| `email`（UNIQUE あり） | **FOR UPDATE** | **衝突する** |
| `id`（主キー） | FOR UPDATE | 衝突する |

> 補足: 値が変わらない更新（`SET email = email`）なら NO KEY UPDATE で済みます。判定は「キー列の値が実際に変わるか」で行われます。

---

## 4. 書いた覚えのないデッドロック

§3 を踏まえると、次のようなデッドロックが起きます。

```sql
-- T1                                          -- T2
BEGIN;                                         BEGIN;
INSERT INTO orders (customer_id) VALUES (1);
  -- customers 1 に KEY SHARE
                                               INSERT INTO orders (customer_id) VALUES (1);
                                                 -- customers 1 に KEY SHARE（共存できる）
UPDATE customers SET email = 'x@ex' WHERE id = 1;
  -- FOR UPDATE が必要 → T2 の KEY SHARE を待つ
                                               UPDATE customers SET email = 'y@ex' WHERE id = 1;
                                                 -- FOR UPDATE が必要 → T1 の KEY SHARE を待つ
                                                 -- → デッドロック
```

アプリのコードには `customers` をロックする記述はどこにもなく、「注文を入れて、顧客の最終購入メールを更新しただけ」に見えます。エラーメッセージも `ShareLock on transaction ...` としか出ないので、原因にたどり着きにくいパターンです。

ちなみに `email` ではなく `last_ordered_at`（一意インデックスなし）を更新するなら、NO KEY UPDATE 同士で T2 が T1 を待つだけになり、デッドロックしません。

### 対策

- **親行の更新を先にやる**（ロック順を揃える: 親 → 子）
- 親行を更新するつもりなら、最初に `SELECT ... FROM customers WHERE id = 1 FOR UPDATE` で明示的にロックしておく
- 頻繁に更新する列に、不要な UNIQUE インデックスを張らない
- それでも起きる前提でリトライ

---

## 5. 子テーブルの FK 列にインデックスが無いと何が起きるか

PostgreSQL は **外部キーの子側（参照する側）の列に自動でインデックスを作りません**（主キー・UNIQUE を持つ親側には必ずある）。

親を DELETE するたびに、外部キーのトリガーは子テーブルに「この親を参照している行はあるか」を問い合わせます。

```sql
-- DELETE FROM customers WHERE id = 1 の裏で
SELECT 1 FROM ONLY orders x WHERE customer_id = 1 FOR KEY SHARE OF x;
```

`orders.customer_id` にインデックスが無ければ、これは **親1行ごとに子テーブルのフルスキャン** です。

- 親を1万行消す → 子テーブルを1万回フルスキャン
- その間、親行の `FOR UPDATE` を握り続けるので、ロック保持時間も長くなる
- `ON DELETE CASCADE` だと、さらに見つけた子行を消して、その子の子も……と連鎖する

```sql
-- インデックスの無い外部キーを探す（簡易版: 先頭列だけ見る）
SELECT c.conrelid::regclass AS child, c.conname, a.attname
FROM pg_constraint c
JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[1]
WHERE c.contype = 'f'
  AND NOT EXISTS (
    SELECT 1 FROM pg_index i
    WHERE i.indrelid = c.conrelid AND i.indkey[0] = c.conkey[1]
  );
```

親を消さない・キーを変えない設計（論理削除など）なら不要なこともありますが、基本は **子の FK 列にもインデックスを張る** と覚えておくのが安全です。

---

## 6. 人気のある親行と MultiXact

1つの行に複数のトランザクションが同時に共有ロックをかけると、`xmax` には1つのトランザクションIDしか書けません。そこで PostgreSQL は **MultiXact**（「XID 101, 105, 109 が KEY SHARE 中」というグループ）を作り、そのIDを `xmax` に書きます。

```
customers id=1 の xmax → MultiXact 5000 → { 101: KEY SHARE, 105: KEY SHARE, 109: NO KEY UPDATE }
                                            （実体は pg_multixact/ に保存）
```

「全注文が同じ `tenant` や `status_master` の1行を参照している」ような設計だと、その親行に対して秒間何千もの KEY SHARE が重なり、

- MultiXact が大量に作られる（`pg_multixact` の肥大化）
- MultiXact の読み書きで LWLock 競合（`wait_event` に `MultiXactMemberSLRU` / `MultiXactOffsetSLRU` などが出る）
- MultiXact ID も32bitなので **周回対策（凍結）が必要**（→ [VACUUMと膨張](../postgres-mvcc/postgres-mvcc-vacuum-bloat.md)）

といった問題が出ます。マスタ系の小さなテーブルへの外部キーは、トラフィックが極端に多いなら外部キーを外してアプリ側で整合性を保つ判断もあり得ます。

---

## 7. DDL 側の注意（おさらい）

[オンラインDDL](./postgres-lock-online-ddl.md) で扱ったとおり、外部キーの追加は **親テーブルにもロックがかかります**。

| 操作 | 子テーブル | 親テーブル |
|---|---|---|
| `ADD FOREIGN KEY`（普通） | SHARE ROW EXCLUSIVE + 全件検証 | **SHARE ROW EXCLUSIVE**（親への書き込みが止まる） |
| `ADD FOREIGN KEY ... NOT VALID` | SHARE ROW EXCLUSIVE（一瞬） | SHARE ROW EXCLUSIVE（一瞬） |
| `VALIDATE CONSTRAINT` | SHARE UPDATE EXCLUSIVE | ROW SHARE |
| `TRUNCATE` 親 | — | 参照されていると `CASCADE` 指定が必要。ACCESS EXCLUSIVE |

---

## 8. 調べ方

行ロックは `pg_locks` に個別には出ないので、行単位で見たいときは `pgrowlocks` 拡張が便利です。

```sql
CREATE EXTENSION IF NOT EXISTS pgrowlocks;
SELECT * FROM pgrowlocks('customers');
--  locked_row | locker | multi | xids        | modes
-- ------------+--------+-------+-------------+--------------------------
--  (0,1)      |   5000 | t     | {101,105}   | {"Key Share","Key Share"}
```

`multi = t` なら MultiXact で複数のトランザクションが同じ行をロックしています。

---

## 9. まとめ

- 外部キーは裏で **子の INSERT → 親行に `FOR KEY SHARE`**、**親の DELETE → 子を検索** を行う
- `FOR KEY SHARE` は親の **キー以外の UPDATE とは衝突しない**（9.3以降）が、**DELETE・キー変更とは衝突する**
- 「キー列」は **一意インデックスに含まれる列すべて**。UNIQUE な列の UPDATE は `FOR UPDATE` 扱い → 意外なデッドロックの原因
- **子の FK 列にはインデックスを張る**。無いと親の DELETE のたびに子をフルスキャン
- 人気のある親行は **MultiXact** の大量発生を招く

---

## 参考

- PostgreSQL公式ドキュメント「13.3.2. Row-Level Locks」 https://www.postgresql.org/docs/current/explicit-locking.html#LOCKING-ROWS
- PostgreSQL公式ドキュメント「pgrowlocks」 https://www.postgresql.org/docs/current/pgrowlocks.html
- PostgreSQL公式ドキュメント「24.1.5.1. Multixacts and Wraparound」 https://www.postgresql.org/docs/current/routine-vacuuming.html#VACUUM-FOR-MULTIXACT-WRAPAROUND
