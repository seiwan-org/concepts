# Advisory Lock ― 行ではなく「アプリが決めたキー」をロックする

対象: まだ存在しない行の二重作成や、定期ジョブの多重起動を防ぎたい開発者
ゴール: Advisory Lock の種類（セッション / トランザクション・排他 / 共有・待つ / 待たない）を使い分け、落とし穴を避けられる

## 1. 行ロックでは守れないもの

`SELECT ... FOR UPDATE` は既存の行しかロックできない。次のような場面では、ロックする行がそもそも無い。

- ユーザー42の今月の請求書を作る処理が、同時に2回走る（請求書の行はまだ無い）。
- 毎時の集計バッチを複数のサーバーで起動しているが、実行するのは1台だけにしたい。
- 外部 API への同期処理を、顧客ごとに直列化したい。

Advisory Lock は、アプリが決めた数値をキーにしてロックを取る仕組み。PostgreSQL は数値の意味を知らない。「同じキーを取ろうとした者同士が排他される」だけ。

## 2. 関数の一覧

| 関数 | 単位 | モード | 取れないとき |
| --- | --- | --- | --- |
| `pg_advisory_xact_lock(key)` | トランザクション | 排他 | 待つ |
| `pg_try_advisory_xact_lock(key)` | トランザクション | 排他 | false を返す |
| `pg_advisory_xact_lock_shared(key)` | トランザクション | 共有 | 待つ |
| `pg_advisory_lock(key)` | セッション | 排他 | 待つ |
| `pg_try_advisory_lock(key)` | セッション | 排他 | false を返す |
| `pg_advisory_unlock(key)` | セッション | ― | 解放する |
| `pg_advisory_unlock_all()` | セッション | ― | 全て解放する |

- キーは `bigint` 1つ、または `int` 2つ（例: `(テーブル種別, ID)`）。
- トランザクション単位のロックは COMMIT / ROLLBACK で自動的に解放され、手動では解放できない。
- セッション単位のロックは COMMIT しても残る。明示的に unlock するか、接続を切るまで持ち続ける。

## 3. パターン1: 存在しない行の二重作成を防ぐ

```sql
BEGIN;
SELECT pg_advisory_xact_lock(1, 42);   -- (1 = 請求書, 42 = ユーザーID)
SELECT 1 FROM invoices WHERE user_id = 42 AND month = '2026-12';
-- 無ければ INSERT
COMMIT;
```

| 時点 | 処理 A | 処理 B |
| --- | --- | --- |
| ① | キー (1, 42) のロックを取得 | |
| ② | 請求書が無いことを確認し、作成する | 同じキーのロック解放を待つ |
| ③ | コミットしてロックを解放 | ロックを取得する |
| ④ | | 請求書が作成済みなので何もせず終了する |

この例では `UNIQUE (user_id, month)` を設けるほうが確実。Advisory Lock が活きるのは、「外部 API を呼んでから作る」など、UNIQUE 制約だけでは表せない一連の処理を直列化したいとき。

## 4. パターン2: 定期ジョブを1台だけで動かす

```sql
SELECT pg_try_advisory_lock(9001) AS acquired;
```

- `true` が返ったサーバーだけがジョブを実行し、最後に `pg_advisory_unlock(9001)` を呼ぶ。
- `false` が返ったサーバーは何もせず終了する。
- 実行中のサーバーが落ちると接続が切れ、ロックは自動的に解放される。

## 5. 文字列からキーを作る

キーは数値なので、文字列を使いたいときはハッシュする。

```sql
SELECT pg_advisory_xact_lock(hashtext('invoice:42'));
```

- `hashtext` は内部用の関数で、ハッシュが衝突すれば無関係な処理同士が待ち合う（正しさは壊れないが、無駄に待つ）。
- 可能なら `int` 2つの形（種別, ID）を使い、種別の番号表をコードで管理するほうが分かりやすい。

## 6. 落とし穴

| 落とし穴 | 内容 | 対策 |
| --- | --- | --- |
| コネクションプール | PgBouncer のトランザクションモードでは、セッション単位のロックが別のクライアントに引き継がれたり、解放されないまま残ったりする | プール越しではトランザクション単位（`_xact_`）を使う |
| 重ねがけ | セッション単位のロックは同じキーで2回取ると、2回 unlock するまで解放されない | 取得と解放を必ず対にする |
| 約束を守らない処理 | ロックを取らずに直接 UPDATE する処理は防げない | 書き込み経路を1か所に集める。制約で守れるものは制約で守る |
| LIMIT と一緒に使う | `SELECT pg_advisory_lock(id) FROM t ... LIMIT 10` は、返す行より多くの行でロック関数が評価されることがある | サブクエリで先に行を絞ってからロックする |
| ロック表の上限 | 大量のキーを同時に持つと共有メモリのロック表を使い切る（`max_locks_per_transaction` に依存） | 1トランザクションで大量に取らない |

## 7. 観察する

```sql
SELECT locktype, classid, objid, mode, granted, pid
FROM pg_locks
WHERE locktype = 'advisory';
```

`int` 2つの形では `classid` と `objid` にそれぞれのキーが入る。`granted = false` の行は、ロックを待っているセッション。

## 8. 他のロックとの比較

| 方式 | ロック対象 | 自動で守られるか |
| --- | --- | --- |
| 行ロック（`FOR UPDATE`） | 既存の行 | その行を更新する全ての処理が待つ |
| テーブルロック（`LOCK TABLE`） | テーブル全体 | 該当するモードの全処理が待つ |
| Advisory Lock | 任意の数値キー | 同じキーを取る処理同士だけが待つ |

ロック全般は [postgres-lock](../postgres-lock/README.md) を参照。

## 参考

- [Advisory Locks](https://www.postgresql.org/docs/current/explicit-locking.html#ADVISORY-LOCKS)
- [Advisory Lock Functions](https://www.postgresql.org/docs/current/functions-admin.html#FUNCTIONS-ADVISORY-LOCKS)
