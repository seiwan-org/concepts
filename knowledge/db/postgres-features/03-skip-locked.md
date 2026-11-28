# FOR UPDATE SKIP LOCKED ― テーブルをジョブキューにする

対象: 外部のキューを足さずに、PostgreSQL のテーブルで非同期ジョブを処理したい開発者
ゴール: SKIP LOCKED の動きと、実運用に耐えるジョブ取得パターン（リース・再試行・回収）を設計できる

## 1. 何も工夫しないと何が起きるか

複数の Worker が次のクエリで未処理タスクを取ると、問題が起きる。

```sql
SELECT * FROM tasks WHERE status = 'pending' ORDER BY id LIMIT 1;
```

| 書き方 | 起きること |
| --- | --- |
| `SELECT` だけ | 全 Worker が同じタスクを取り、二重に処理する |
| `FOR UPDATE` | 2台目以降が1台目のロック解放を待つ。結局1台ずつしか進まない |
| `FOR UPDATE NOWAIT` | ロック中ならすぐエラー。リトライの嵐になる |
| `FOR UPDATE SKIP LOCKED` | ロック中の行を飛ばして、次の空いている行を返す |

## 2. 基本形

```sql
BEGIN;
SELECT *
FROM tasks
WHERE status = 'pending'
ORDER BY id
LIMIT 1
FOR UPDATE SKIP LOCKED;
-- 取得した行を処理する
UPDATE tasks SET status = 'done' WHERE id = :id;
COMMIT;
```

| 時点 | Worker A | Worker B |
| --- | --- | --- |
| ① | タスク1を取得してロック | |
| ② | タスク1を処理中 | タスク1を飛ばし、タスク2を取得してロック |
| ③ | コミットしてロックを解放 | タスク2を処理中 |

## 3. 1文で取る ― UPDATE ... RETURNING

取得と状態の変更を1文にまとめると、往復が減り書き漏れもなくなる。

```sql
UPDATE tasks
SET status = 'running',
    locked_by = :worker_id,
    locked_until = now() + interval '5 minutes',
    attempts = attempts + 1
WHERE id = (
    SELECT id FROM tasks
    WHERE status = 'pending'
    ORDER BY id
    LIMIT 1
    FOR UPDATE SKIP LOCKED
)
RETURNING *;
```

複数件をまとめて取るなら `LIMIT 10` にし、`WHERE id = (...)` を `WHERE id IN (...)` に変える。

## 4. 2つの設計: ロックを持ち続けるか、リースにするか

| 方式 | 流れ | 長所 | 短所 |
| --- | --- | --- | --- |
| A. トランザクション保持 | BEGIN → 取得 → 処理 → 完了に更新 → COMMIT | Worker が落ちたら自動でロールバックされ、タスクが pending に戻る | 処理の間ずっとトランザクションが開く。長いと VACUUM を妨げ、接続も占有する |
| B. リース（貸し出し） | 3節の UPDATE で running にしてすぐ COMMIT → 処理 → 完了に更新 | トランザクションが短い | Worker が落ちると running のまま残る。回収処理が要る |

処理が数秒で終わるなら A、外部 API 呼び出しなどで長くかかるなら B が向く。

### B の回収処理

```sql
-- 期限切れのリースを pending に戻す（定期実行）
UPDATE tasks
SET status = 'pending', locked_by = NULL, locked_until = NULL
WHERE status = 'running' AND locked_until < now();
```

- 試行回数が上限を超えたら `status = 'dead'` にして、人が調べる（デッドレター）。
- 処理が長引くときは、Worker が `locked_until` を延長する（ハートビート）。

## 5. テーブルとインデックスの例

```sql
CREATE TABLE tasks (
    id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    status       TEXT NOT NULL DEFAULT 'pending',
    payload      JSONB NOT NULL,
    run_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    attempts     INT NOT NULL DEFAULT 0,
    locked_by    TEXT,
    locked_until TIMESTAMPTZ
);

-- 未処理だけを対象にした部分インデックス
CREATE INDEX idx_tasks_pending ON tasks (run_at, id) WHERE status = 'pending';
```

`run_at` を持たせると、「5分後に実行」「失敗したら指数バックオフで再実行」を `WHERE run_at <= now()` で表せる。部分インデックスは [Partial Index](./07-partial-index.md) を参照。

## 6. 注意点

| 注意 | 内容 |
| --- | --- |
| 順序は厳密ではない | 飛ばされた行より後ろの行が先に処理される。厳密な FIFO が必要なら別の仕組みが要る |
| 少なくとも1回 | 処理後・完了更新前に落ちると再実行される。処理は冪等にする |
| 不要行の膨張 | 更新・削除が多いキューテーブルは不要な行バージョンが溜まりやすい。autovacuum を強めに設定するか、完了行を別テーブルへ移す（[postgres-mvcc の 02](../postgres-mvcc/02-vacuum-bloat.md)） |
| 一般の参照には使わない | SKIP LOCKED は「ロック中の行が見えない」一貫性のない結果を返す。キュー以外の SELECT では使わない |
| ロックの強さ | 外部キーで参照される行なら、`FOR NO KEY UPDATE SKIP LOCKED` のほうが子テーブルへの INSERT を妨げない |

## 7. 外部キューとの比較

| 観点 | PostgreSQL + SKIP LOCKED | SQS / RabbitMQ など |
| --- | --- | --- |
| 業務データとの原子性 | 同じトランザクションでジョブを登録できる | 別システムなので Outbox などが要る |
| スループット | 毎秒数百〜数千件程度が目安（構成次第） | より大きな流量に向く |
| 運用 | 追加インフラなし | 別サービスの監視・課金 |
| 機能 | 再試行・遅延・デッドレターを自分で作る | 標準で備わっていることが多い |

ジョブキューのロックの詳細は [postgres-lock の 04](../postgres-lock/04-job-queue.md) を参照。

## 参考

- [SELECT: The Locking Clause](https://www.postgresql.org/docs/current/sql-select.html#SQL-FOR-UPDATE-SHARE)
- [Explicit Locking](https://www.postgresql.org/docs/current/explicit-locking.html)
