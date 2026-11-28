# FOR UPDATE SKIP LOCKED ― ロック中の行を飛ばして次を取る

対象: DB をジョブキューとして使いたい開発者
ゴール: 複数 Worker が同じタスクを取り合わずに並列処理できる仕組みを説明できる

## できること

他 Worker がロック中のレコードを待たず、次の未処理タスクを取得する。

```sql
BEGIN;
SELECT *
FROM tasks
WHERE status = 'pending'
ORDER BY id
LIMIT 1
FOR UPDATE SKIP LOCKED;
-- 同一トランザクション内で取得行を処理中に更新
COMMIT;
```

> トランザクションを開始し、未処理タスクをID順に探して、ロックされていない1件を取得・ロックする。取得後、同じトランザクション内で状態を更新してからコミットする想定である。この例では更新文自体は省略されている。

## 2つの Worker の動き

Worker A が先に `id = 1` のタスクを取得すると、その行をロックする。

| 時点 | Worker A | Worker B |
| --- | --- | --- |
| ① | タスク1を取得してロック | |
| ② | タスク1を処理中に変更 | ロック中のタスク1を飛ばし、タスク2を取得してロック |
| ③ | コミットしてロックを解放 | タスク2を処理中に変更してコミット |

`SKIP LOCKED` があるため、Worker B はタスク1のロック解除を待たずに、次のタスクを探せる。

## 使いどころと限界

- メール配信、バッチ処理、ジョブキュー、Transactional Outbox に利用可能。
- 厳密 FIFO、再試行、タイムアウト、障害復旧は別途設計する。外部キューの完全な代替ではない。

ジョブキューの詳しい設計は [postgres-lock の 04](../postgres-lock/04-job-queue.md) を参照。

## 参考

- [Explicit Locking](https://www.postgresql.org/docs/current/explicit-locking.html)
