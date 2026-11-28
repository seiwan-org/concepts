# 発展: PostgreSQL でジョブキューを作る ― SKIP LOCKED とその周辺

対象: [PostgreSQLのロックの基礎](./postgres-lock-basics.md) §8 を読んだ人
ゴール: `FOR UPDATE SKIP LOCKED` を使ったジョブキューを、**ワーカーが落ちたとき**・**テーブルが膨張したとき**・**コネクションプーラーを挟んだとき** まで含めて設計できるようになる

関連: [MVCC: VACUUMと膨張](../postgres-mvcc/postgres-mvcc-vacuum-bloat.md) / [ロックの内部](./postgres-lock-internals.md)

---

## 1. なぜ DB をキューにするのか

SQS や Kafka などの専用キューがあるのに、PostgreSQL をキューとして使う理由は主にこれです。

> **業務データの更新とジョブの登録を、1つのトランザクションでできる**

```sql
BEGIN;
INSERT INTO orders (...) VALUES (...);
INSERT INTO jobs (kind, payload) VALUES ('send_order_mail', '{"order_id": 123}');
COMMIT;   -- 両方入るか、両方入らないか
```

外部キューだと「DB はコミットしたがキュー送信に失敗した」「キューに送ったが DB はロールバックした」が起こりえます（いわゆる **トランザクショナル・アウトボックス** の問題）。DB キューならこれが自然に解決します。インフラが1つ減るのも利点です。

実際、Oban（Elixir）、GoodJob / Solid Queue（Ruby）、River（Go）、graphile-worker / pg-boss（Node.js）など多くのライブラリがこの方式です。

---

## 2. 素朴な実装はなぜダメか

```sql
-- ワーカーが次のジョブを取る（ダメな例）
BEGIN;
SELECT id FROM jobs WHERE status = 'pending' ORDER BY id LIMIT 1 FOR UPDATE;
UPDATE jobs SET status = 'running' WHERE id = ...;
COMMIT;
```

ワーカーが10個あると、**全員が同じ先頭行を取りに行き、1人以外はその行ロックを待ちます**。先頭が終わると次の先頭に全員が殺到し……と、並列にしたはずが実質1並列になります。

`FOR UPDATE` を外すと、今度は2人が同じジョブを同時に取って二重実行します。

---

## 3. SKIP LOCKED: ロック中の行は飛ばす

```sql
WITH next AS (
  SELECT id FROM jobs
  WHERE status = 'pending' AND run_at <= now()
  ORDER BY run_at, id
  LIMIT 1
  FOR UPDATE SKIP LOCKED
)
UPDATE jobs j
SET status = 'running', locked_at = now(), attempts = attempts + 1
FROM next
WHERE j.id = next.id
RETURNING j.*;
```

`SKIP LOCKED` は「行ロックが取れない行は **待たずに無かったことにする**」という指定です。

```
jobs:  [1: ワーカーAがロック中] [2: ワーカーBがロック中] [3] [4] ...
ワーカーC → 1 と 2 は飛ばして 3 を取る
```

これで各ワーカーが別々の行を取れます。

### 注意点

- **結果は一貫したスナップショットではない**: 「ロックされていた行」を飛ばすので、厳密な FIFO にはなりません。キューとしては通常問題になりません
- インデックスが重要。毎回 `pending` を探すので、部分インデックスを張っておきます

```sql
CREATE INDEX jobs_pending_idx ON jobs (run_at, id) WHERE status = 'pending';
```

---

## 4. 設計の分かれ道: ロックを「持ち続ける」か「すぐ手放す」か

### 方式A: 処理中ずっとトランザクションを開いておく

```
BEGIN
  SELECT ... FOR UPDATE SKIP LOCKED   ← 行ロック取得
  （ジョブを処理: メール送信など、数秒〜数分）
  DELETE FROM jobs WHERE id = ...
COMMIT                                ← 行ロック解放
```

- 利点: ワーカーが落ちると **接続が切れてトランザクションがロールバック** され、ロックも自動解放。ジョブは自然に `pending` に戻る
- 欠点: **処理時間ぶん、トランザクションが開きっぱなし** になる
  - ワーカー数ぶんのコネクションを占有する
  - 長いトランザクションは **VACUUM を妨げる**（後述 §5）
  - 処理中に外部APIを叩くと、DBのトランザクション内で外部I/O待ちをすることになる

### 方式B: 状態を書いてすぐコミット（リース方式）

```
BEGIN
  SELECT ... FOR UPDATE SKIP LOCKED
  UPDATE jobs SET status='running', locked_until = now() + interval '5 min'
COMMIT                                ← ロックはすぐ解放

（ジョブを処理。長いときは locked_until を定期的に延長 = ハートビート）

UPDATE jobs SET status='done' WHERE id = ...   （または DELETE）
```

- 利点: トランザクションが短い。コネクションも処理中は手放せる
- 欠点: ワーカーが落ちると `running` のまま残る → **`locked_until` を過ぎたジョブを `pending` に戻す回収処理** が必要
- 「処理は終わったが done の更新前に落ちた」場合は再実行されるので、**ジョブは冪等に作る**（at-least-once）

長いジョブや外部I/Oを伴うジョブは方式B、短くて DB 内で完結するジョブは方式A、が目安です。多くのライブラリは方式Bを採用しています。

---

## 5. キューテーブルは MVCC 的に最悪のワークロード

キューテーブルは「INSERT → UPDATE（running）→ UPDATE（done）or DELETE」が高速に繰り返されます。[MVCCの基礎](../postgres-mvcc/postgres-mvcc-basics.md) を思い出すと、**1ジョブあたり複数の古い版（デッドタプル）** が生まれることになります。

```
ジョブ1件の一生:
  INSERT                → 版1
  UPDATE running        → 版1 はデッド、版2
  UPDATE done / DELETE  → 版2 はデッド（DELETE なら版3はできないが、版2が残る）
```

何が起きるか:

1. デッドタプルが溜まり、`WHERE status = 'pending'` の検索が **死んだ行やインデックスエントリを延々と読み飛ばす** ようになる
2. 1日100万件流すテーブルで「生きている行は100件なのに、テーブルは数GB」という状態になる
3. 誰かが長いトランザクションを開いていると VACUUM が掃除できず、悪化が止まらない

### 対策

| 対策 | 内容 |
|---|---|
| autovacuum をテーブル単位で強化 | `ALTER TABLE jobs SET (autovacuum_vacuum_scale_factor = 0, autovacuum_vacuum_threshold = 1000, autovacuum_vacuum_cost_delay = 0);` |
| 完了ジョブを別テーブルへ | `jobs` には未処理だけを置き、履歴は `jobs_done` へ移す（アクティブテーブルを小さく保つ） |
| パーティションで捨てる | 日付パーティションにして、古いパーティションは `DROP`（DELETE より圧倒的に安い） |
| 長いトランザクションを避ける | 方式Bを使う。同じDBで長時間の分析クエリを流さない |
| fillfactor を下げる | `status` にインデックスが無ければ HOT 更新が効きやすくなる（ただし部分インデックスの条件列を変えると HOT にならない） |

---

## 6. ポーリングをやめる: LISTEN / NOTIFY

ワーカーが「新しいジョブは？」と毎秒 SELECT するのは無駄なので、通知を使えます。

```sql
-- ワーカー側
LISTEN jobs_channel;

-- 登録側（トランザクション内でOK。COMMIT 時に配信される）
INSERT INTO jobs ...;
NOTIFY jobs_channel;
```

- 通知は **COMMIT されたときだけ** 配信される（ロールバックしたら届かない）
- 通知は取りこぼしうるので、**ポーリングと併用**（通知で即起きる + 数秒おきの保険ポーリング）が定石
- `NOTIFY` を含むトランザクションのコミット時には、通知キューへの書き込みのため **データベース全体で直列化されるロック** を取ります。秒間数千件の NOTIFY では詰まりの原因になるので、まとめて1回通知するなどの工夫が必要です

---

## 7. アドバイザリロックで代用する方法と、その罠

`SKIP LOCKED`（PG9.5+）以前は、アドバイザリロックで同じことをする手法がありました。

```sql
SELECT * FROM jobs
WHERE status = 'pending' AND pg_try_advisory_xact_lock(id)
ORDER BY id LIMIT 1;
```

罠:

- `WHERE` の評価順はプランナー次第なので、**`LIMIT 1` でも複数行のロックを取ってしまう** ことがある（取ったロックはトランザクション終了まで残る）
- ID がアドバイザリロックのキー空間で他の用途と衝突しうる

今から作るなら `SKIP LOCKED` を使います。アドバイザリロックは「この種類のバッチは同時に1つだけ」のような、行と対応しない排他に使います。

---

## 8. コネクションプーラー（PgBouncer）との相性

PgBouncer の **transaction モード**（トランザクションごとに裏のDB接続を貸し出す）を使うと、セッション単位の機能が壊れます。

| 機能 | transaction モードで |
|---|---|
| `FOR UPDATE SKIP LOCKED`（トランザクション内） | 問題なし |
| `pg_advisory_xact_lock`（トランザクション単位） | 問題なし |
| `pg_advisory_lock`（**セッション単位**） | **危険**。ロックした接続が別のクライアントに貸し出され、解放されない・他人が解放する |
| `LISTEN` | **使えない**（通知を受ける接続が固定されない） |
| `SET`（`SET LOCAL` でないもの） | 他のクライアントに設定が漏れる |

キューのワーカーは、LISTEN 用だけ **プーラーを経由しない直接接続** を1本持つ構成がよく使われます。

---

## 9. どこまで DB キューでいけるか

| 向いている | 向いていない |
|---|---|
| 秒間数十〜数百件程度 | 秒間数万件以上のストリーム |
| 業務データと同時に登録したい（アウトボックス） | 多数のコンシューマに配信（pub/sub、ファンアウト） |
| 遅延実行・リトライ・優先度・一意性制約を SQL で書きたい | 長期間の保持・再生（イベントソーシング） |

規模が大きくなったら、DB キューを **アウトボックス** として使い、そこから Kafka などへ転送する構成に移行するのが一般的です。

---

## 10. まとめ

- `FOR UPDATE SKIP LOCKED` で、ワーカー同士が待ち合わずに別々のジョブを取れる
- **ロックを処理中ずっと持つ（方式A）** か **状態を書いてすぐ手放す（方式B・リース）** かを選ぶ。長いジョブは方式B + 冪等
- キューテーブルは **デッドタプルの製造機**。autovacuum の強化、アクティブ行の分離、パーティション DROP で対処
- LISTEN / NOTIFY はポーリングと併用。NOTIFY の多用はコミットを直列化する
- PgBouncer transaction モードでは **セッション単位のアドバイザリロックと LISTEN が壊れる**

---

## 参考

- PostgreSQL公式ドキュメント「SELECT（The Locking Clause）」 https://www.postgresql.org/docs/current/sql-select.html#SQL-FOR-UPDATE-SHARE
- PostgreSQL公式ドキュメント「NOTIFY」 https://www.postgresql.org/docs/current/sql-notify.html
- PgBouncer「Features（SQL feature map for pooling modes）」 https://www.pgbouncer.org/features.html
