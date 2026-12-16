# Partial Index（部分インデックス）― 条件に合う行だけを索引する

対象: 一部の行だけを頻繁に検索するテーブルや、条件付きの一意制約が欲しい開発者
ゴール: 部分インデックスで容量と書き込みコストを抑え、「論理削除でも一意」などの制約を作れる。使われない条件も説明できる

## 1. 考え方

普通のインデックスは全行を対象にする。部分インデックスは `WHERE` に合う行だけを対象にする。

```sql
CREATE INDEX idx_pending_tasks
ON tasks (created_at)
WHERE status = 'pending';
```

> `tasks` のうち `status` が `pending` の行だけを対象に、`created_at` のインデックスを作る。

## 2. 効果

100万件中、未処理が1万件のテーブルで考える。

| 観点 | 全行インデックス | 部分インデックス |
| --- | --- | --- |
| 対象行 | 100万 | 約1万（1%） |
| サイズ | 大きい | 小さく、メモリに載りやすい |
| 書き込みコスト | 全ての INSERT・UPDATE で更新 | 条件に合う行の変更時だけ更新 |
| 使えるクエリ | 何でも | 条件を満たすと分かるクエリだけ |

完了済みの行が増え続けるキューテーブルや、「有効なものだけ」「エラーのものだけ」を頻繁に探すテーブルで特に効く。

## 3. 使われる条件 ― プランナーに伝わるか

プランナーは、クエリの WHERE がインデックスの条件を含むと証明できたときだけ部分インデックスを使う。

| クエリの WHERE | `WHERE status = 'pending'` の部分インデックス |
| --- | --- |
| `status = 'pending'` | 使える |
| `status = 'pending' AND created_at < now()` | 使える |
| `status IN ('pending', 'running')` | 使えない（running の行が索引に無い） |
| `status = $1`（パラメータ） | 汎用プランでは使えないことがある |

最後の例が落とし穴。プリペアドステートメントを繰り返し使うと、値に依存しない汎用プランに切り替わることがあり、`$1` が `'pending'` だとは証明できない。部分インデックスを使いたいクエリでは、条件の値を SQL に直書きする。

## 4. 条件付きの一意制約

部分インデックスに UNIQUE を付けると、「条件に合う行の中で一意」を表せる。

### 有効なセッションは1ユーザー1件

```sql
CREATE UNIQUE INDEX idx_active_session
ON sessions (user_id)
WHERE is_active = true;
```

### 論理削除でもメールアドレスを一意にする

```sql
CREATE UNIQUE INDEX idx_users_email_alive
ON users (email)
WHERE deleted_at IS NULL;
```

> 削除済みの行は対象外なので、退会したユーザーと同じメールアドレスで再登録できる。普通の `UNIQUE (email)` ではこれができない。

### UPSERT で使う

部分 UNIQUE インデックスを [UPSERT](./05-upsert.md) の競合対象にするときは、条件も書く。

```sql
INSERT INTO users (email, name) VALUES ('a@example.com', 'A')
ON CONFLICT (email) WHERE deleted_at IS NULL
DO UPDATE SET name = EXCLUDED.name;
```

## 5. 式インデックスとの組み合わせ

```sql
-- 未読通知を新しい順に
CREATE INDEX idx_notifications_unread
ON notifications (user_id, created_at DESC)
WHERE read_at IS NULL;

-- 大文字小文字を無視した一意（有効なアカウントだけ）
CREATE UNIQUE INDEX idx_accounts_lower_name
ON accounts (lower(name))
WHERE active;
```

## 6. 注意点

- 条件に使う列が頻繁に変わると、行がインデックスに出入りするたびに更新コストがかかる。
- 条件を細かく分けて部分インデックスを大量に作ると、プランナーの選択と管理が複雑になる。数個にとどめる。
- 効いているかは `EXPLAIN` で確かめる。

## 参考

- [Partial Indexes](https://www.postgresql.org/docs/current/indexes-partial.html)
