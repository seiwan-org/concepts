# Partial Index（部分インデックス）― 条件に合う行だけを索引する

対象: 一部の行だけを頻繁に検索するテーブルを持つ開発者
ゴール: 部分インデックスでサイズを抑えたり、条件付きの一意制約を作れるようになる

## 例: 未処理タスクだけを索引する

```sql
CREATE INDEX idx_pending_tasks
ON tasks (created_at)
WHERE status = 'pending';
```

> `tasks` のうち、状態が `pending` の行だけを対象に、`created_at` のインデックスを作成する。未処理タスクを作成日時で検索・並べ替える際に利用できる。

未処理が100万件中1万件なら、インデックス対象行は約1%。実サイズ・性能はデータによる。

検索条件がインデックスの述語（`WHERE status = 'pending'`）を満たすとプランナーが判断できる必要がある。

## 例: 条件付きの一意制約

```sql
CREATE UNIQUE INDEX idx_active_session
ON sessions (user_id)
WHERE is_active = true;
```

> 有効なセッションだけを対象に `user_id` の一意インデックスを作成し、同じユーザーが有効なセッションを複数持つことを防ぐ。

「1ユーザーに有効セッション1件」という制約に使える。
