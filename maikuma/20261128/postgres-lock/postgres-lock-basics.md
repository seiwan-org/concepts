# PostgreSQLのロックの基礎 ― 何が何を待たせるのか

対象: DB初心者〜中級者
ゴール: 「クエリが詰まった」「ALTER TABLEで本番が止まった」を、**どのロックが何と衝突したのか** で説明できるようになる

---

## 1. なぜロックが必要なのか

複数のトランザクションが同時に同じデータを触ると、次のような問題が起きます。

- 2人が同時に在庫を `10 → 9` に更新し、本当は `8` になるべきところが `9` になる（更新の消失）
- あるトランザクションがテーブルを読んでいる最中に、別のトランザクションがそのテーブルを `DROP` する

ロックは「**今このデータ（テーブル）は自分が使っているので、ぶつかる操作は待ってね**」という目印です。

### PostgreSQLの前提: MVCC

PostgreSQLは **MVCC（多版型同時実行制御）** を採用しています。行を更新すると、古い行を上書きせず **新しいバージョンの行を追加** します。

```
UPDATE users SET name = 'B' WHERE id = 1;

  [id=1, name='A']  ← 古い版（更新前から実行中のトランザクションにはこちらが見える）
  [id=1, name='B']  ← 新しい版
```

このおかげで、PostgreSQLでは

> **読み取り（SELECT）は書き込みをブロックしないし、書き込みも読み取りをブロックしない**

という性質があります。ロックで衝突するのは主に **「書き込み同士」** と **「DDL（スキーマ変更）とそれ以外」** です。

---

## 2. ロックの種類（全体像）

PostgreSQLのロックは大きく次の3つに分けられます。

| 種類 | 対象 | 主な取得タイミング |
|---|---|---|
| **テーブルレベルロック** | テーブル・インデックスなど | すべてのSQL（SELECTも含む）が自動で取得 |
| **行レベルロック** | 個々の行 | UPDATE / DELETE / SELECT ... FOR UPDATE など |
| **アドバイザリロック** | アプリが決めた任意の数値 | アプリが明示的に取得 |

どのロックも基本的に **トランザクションの終了（COMMIT / ROLLBACK）まで保持** されます。途中で手放すことはできません（アドバイザリロックの一部を除く）。

---

## 3. テーブルレベルロック

### 8つのロックモード

名前に「ROW」と付いていても、**すべてテーブルに対するロック** です（歴史的な命名なので混乱しやすいポイント）。下に行くほど強いロックです。

| # | モード | 主に取得するコマンド |
|---|---|---|
| 1 | `ACCESS SHARE` | `SELECT` |
| 2 | `ROW SHARE` | `SELECT ... FOR UPDATE / FOR SHARE` |
| 3 | `ROW EXCLUSIVE` | `INSERT` / `UPDATE` / `DELETE` / `MERGE` |
| 4 | `SHARE UPDATE EXCLUSIVE` | `VACUUM`（FULLでない）, `ANALYZE`, `CREATE INDEX CONCURRENTLY`, 一部の `ALTER TABLE` |
| 5 | `SHARE` | `CREATE INDEX`（CONCURRENTLYでない） |
| 6 | `SHARE ROW EXCLUSIVE` | `CREATE TRIGGER`, `ALTER TABLE ... ADD FOREIGN KEY` |
| 7 | `EXCLUSIVE` | `REFRESH MATERIALIZED VIEW CONCURRENTLY` |
| 8 | `ACCESS EXCLUSIVE` | `DROP TABLE`, `TRUNCATE`, `VACUUM FULL`, `CLUSTER`, `REINDEX`, 多くの `ALTER TABLE`, `LOCK TABLE`（デフォルト） |

### 衝突表

`×` が「同時に持てない（後から来た方が待つ）」組み合わせです。

| 要求 \ 保持中 | AS | RS | RX | SUX | S | SRX | X | AX |
|---|---|---|---|---|---|---|---|---|
| ACCESS SHARE (AS) | | | | | | | | × |
| ROW SHARE (RS) | | | | | | | × | × |
| ROW EXCLUSIVE (RX) | | | | | × | × | × | × |
| SHARE UPDATE EXCLUSIVE (SUX) | | | | × | × | × | × | × |
| SHARE (S) | | | × | × | | × | × | × |
| SHARE ROW EXCLUSIVE (SRX) | | | × | × | × | × | × | × |
| EXCLUSIVE (X) | | × | × | × | × | × | × | × |
| ACCESS EXCLUSIVE (AX) | × | × | × | × | × | × | × | × |

### 表から読み取れる重要な事実

1. **`ACCESS EXCLUSIVE` はすべてと衝突する**
   `SELECT` すら待たされます。多くの `ALTER TABLE` がこれを取るので、本番でのスキーマ変更が危険と言われる理由です。

2. **`SELECT` / `INSERT` / `UPDATE` / `DELETE` 同士はテーブルレベルでは衝突しない**
   AS・RS・RX はお互い `×` がありません。同じ行を更新しようとしたときの衝突は、次章の **行レベルロック** で扱われます。

3. **普通の `CREATE INDEX` は書き込みを止める**
   `SHARE` は `ROW EXCLUSIVE` と衝突するため、インデックス作成中は `INSERT/UPDATE/DELETE` が待たされます（読み取りはOK）。
   → 本番では `CREATE INDEX CONCURRENTLY`（`SHARE UPDATE EXCLUSIVE`）を使うと、書き込みを止めずに作れます。

4. **`SHARE` は自分自身と衝突しない**
   同じテーブルに対する `CREATE INDEX` は並行して実行できます。

---

## 4. 行レベルロック

### 4つのロックモード

| モード | 取得するコマンド | 意味 |
|---|---|---|
| `FOR KEY SHARE` | 外部キー制約のチェック（子テーブルへのINSERT時に親行へ） | 「キー列を変えないで・行を消さないで」 |
| `FOR SHARE` | `SELECT ... FOR SHARE` | 「行を一切変えないで」 |
| `FOR NO KEY UPDATE` | キー列以外を変える `UPDATE` | 「これから更新する（キーは変えない）」 |
| `FOR UPDATE` | `DELETE`, キー列を変える `UPDATE`, `SELECT ... FOR UPDATE` | 「これから更新・削除する」 |

※ ここでの「キー列」は、外部キーから参照されうる一意インデックスの列（主キーなど）のことです。

### 衝突表

| 要求 \ 保持中 | KEY SHARE | SHARE | NO KEY UPDATE | UPDATE |
|---|---|---|---|---|
| FOR KEY SHARE | | | | × |
| FOR SHARE | | | × | × |
| FOR NO KEY UPDATE | | × | × | × |
| FOR UPDATE | × | × | × | × |

ポイントは **`FOR KEY SHARE` と `FOR NO KEY UPDATE` が衝突しない** ことです。
これにより、「子テーブルに INSERT している間（親行に KEY SHARE）でも、親行の `name` などキー以外の列は UPDATE できる」という並行性が実現されています。

### 典型例: 同じ行の同時更新

```sql
-- セッションA
BEGIN;
UPDATE accounts SET balance = balance - 100 WHERE id = 1;  -- id=1 に行ロック
-- （まだCOMMITしない）

-- セッションB
BEGIN;
UPDATE accounts SET balance = balance + 50 WHERE id = 1;   -- ここで待たされる

-- セッションA
COMMIT;  -- ここでBが動き出す（Aの更新結果に対して +50 する）
```

`id = 2` の行を更新するなら、Bは待たされません。**ロックは行単位** だからです。

### 行ロックはどこに記録されるのか

テーブルロックは共有メモリ上のロックテーブルで管理されますが、**行ロックは行そのもの（タプルヘッダの `xmax`）に書き込まれます**。

- メリット: 何百万行ロックしてもメモリを食わない（ロックエスカレーションが起きない）
- 注意点: `pg_locks` に行ロック自体は個別に現れない。待っている側は「ロックを持つ **トランザクションID** の終了待ち」として現れる

```
pg_locks の見え方（Bが待っているとき）
  locktype = transactionid, granted = false  ← Aのトランザクション終了を待っている
```

---

## 5. 待ち行列の罠: ALTER TABLE が全部を止める

ロックは **先着順の待ち行列** になっており、待っている強いロックの後ろには、本来なら衝突しない弱いロックも並んでしまいます。

```
時刻1  T1: SELECT（長時間実行中）         … ACCESS SHARE を保持
時刻2  T2: ALTER TABLE ... ADD COLUMN     … ACCESS EXCLUSIVE を要求 → T1を待つ
時刻3  T3: SELECT                         … ACCESS SHARE を要求 → T2の後ろで待つ！
時刻4  T4, T5, T6 ... の SELECT もすべて待つ
```

T3 の `SELECT` は T1 とは衝突しないのに、**前に並んでいる T2 と衝突する** ため待たされます。結果として、「一瞬で終わるはずの `ADD COLUMN`」が原因でテーブルへのアクセスが全停止し、コネクションが枯渇します。

### 対策: `lock_timeout`

```sql
SET lock_timeout = '3s';
ALTER TABLE users ADD COLUMN nickname text;
-- 3秒以内にロックが取れなければエラーで諦める → 後ろの行列を解放できる
```

ロックが取れなかったら、少し待ってリトライするのが定石です。マイグレーションツールでも設定しておくと安全です。

---

## 6. デッドロック

2つのトランザクションが **お互いの持つロックを待ち合う** 状態です。

```sql
-- セッションA                          -- セッションB
BEGIN;                                  BEGIN;
UPDATE t SET v=1 WHERE id=1;            UPDATE t SET v=2 WHERE id=2;
UPDATE t SET v=1 WHERE id=2;  -- Bを待つ
                                        UPDATE t SET v=2 WHERE id=1;  -- Aを待つ → デッドロック
```

PostgreSQLはロック待ちが `deadlock_timeout`（デフォルト1秒）続くとデッドロック検出を行い、**片方のトランザクションをエラーにして中断** させます。

```
ERROR:  deadlock detected
DETAIL:  Process 12345 waits for ShareLock on transaction 678; blocked by process 12346.
```

### 防ぎ方

- **ロックを取る順番を揃える**（例: 常に `id` の昇順で更新する）
- トランザクションを短くする
- それでも起きうる前提で、アプリ側でリトライする

---

## 7. ロック状況の調べ方

### 誰が誰を待たせているか

```sql
SELECT
  pid,
  pg_blocking_pids(pid) AS blocked_by,
  wait_event_type,
  state,
  now() - xact_start AS xact_age,
  query
FROM pg_stat_activity
WHERE cardinality(pg_blocking_pids(pid)) > 0;
```

- `pg_blocking_pids(pid)`: そのプロセスをブロックしているプロセスIDの配列
- `wait_event_type = 'Lock'` ならロック待ち

### テーブルにどんなロックがかかっているか

```sql
SELECT l.pid, l.mode, l.granted, c.relname
FROM pg_locks l
JOIN pg_class c ON c.oid = l.relation
WHERE c.relname = 'users';
```

`granted = false` の行が「待っている人」です。

### 困ったときの最終手段

```sql
SELECT pg_cancel_backend(pid);     -- 実行中のクエリだけキャンセル
SELECT pg_terminate_backend(pid);  -- 接続ごと切断
```

`idle in transaction`（BEGINしたまま放置）のセッションはロックを持ち続けるので、よく犯人になります。`idle_in_transaction_session_timeout` で自動切断できます。

---

## 8. アプリから使えるロック機能

### `SELECT ... FOR UPDATE`: 読んでから更新する

```sql
BEGIN;
SELECT stock FROM items WHERE id = 1 FOR UPDATE;  -- 他の更新を止める
-- アプリで在庫チェック
UPDATE items SET stock = stock - 1 WHERE id = 1;
COMMIT;
```

「読んだ値を元に更新する」処理で、他のトランザクションに割り込まれないようにします。

### `NOWAIT` と `SKIP LOCKED`

```sql
-- ロックが取れなければ待たずに即エラー
SELECT * FROM items WHERE id = 1 FOR UPDATE NOWAIT;

-- ロック中の行は飛ばして取れる行だけ取る（ジョブキューの定番）
SELECT * FROM jobs
WHERE status = 'pending'
ORDER BY id
LIMIT 1
FOR UPDATE SKIP LOCKED;
```

`SKIP LOCKED` を使うと、複数のワーカーが同じジョブを奪い合わずに並行処理できます。

### アドバイザリロック

テーブルや行とは無関係に、**アプリが決めた数値** に対してロックを取ります。

```sql
SELECT pg_advisory_xact_lock(42);    -- トランザクション終了で自動解放
SELECT pg_try_advisory_lock(42);     -- 取れなければ false を返す（セッション単位）
SELECT pg_advisory_unlock(42);       -- セッション単位のロックを解放
```

「バッチ処理を同時に1つしか動かさない」といった排他制御に便利です。

---

## 9. まとめ

| 覚えること | 内容 |
|---|---|
| MVCC | 読み取りと書き込みは基本的にお互いをブロックしない |
| テーブルロック | 8段階。`ACCESS EXCLUSIVE` は `SELECT` すら止める |
| 行ロック | 4段階。同じ行への書き込み同士が衝突する。行に直接記録される |
| 待ち行列 | 強いロックの待ちが、後続の弱いロックまで止める → `lock_timeout` |
| デッドロック | 1秒後に検出されて片方がエラー → ロック順を揃える |
| 運用 | `CREATE INDEX CONCURRENTLY`, `lock_timeout`, 長いトランザクションを避ける |

関連: [PostgreSQLのMVCCの基礎](../postgres-mvcc/postgres-mvcc-basics.md)

続き: [オンラインDDL](./postgres-lock-online-ddl.md) / [外部キーと暗黙の行ロック](./postgres-lock-foreign-key.md) / [ジョブキュー](./postgres-lock-job-queue.md) / [ロックの内部](./postgres-lock-internals.md)

---

## 参考

- PostgreSQL公式ドキュメント「13.3. Explicit Locking」 https://www.postgresql.org/docs/current/explicit-locking.html
- PostgreSQL公式ドキュメント「pg_locks」 https://www.postgresql.org/docs/current/view-pg-locks.html
