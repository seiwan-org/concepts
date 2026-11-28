# 発展: ロックの内部 ― ロックテーブル、fast-path、LWLock

対象: [PostgreSQLのロックの基礎](./postgres-lock-basics.md) を読んだ人
ゴール: `pg_locks` に出てこない「ロック待ち」（`wait_event_type = LWLock`）の正体と、**パーティションやインデックスが多いと高負荷時に急に遅くなる** 理由を説明できるようになる

関連: [ジョブキュー](./postgres-lock-job-queue.md) / [外部キーと暗黙の行ロック](./postgres-lock-foreign-key.md)

---

## 1. PostgreSQL のロックは3階建て

基礎編で扱ったテーブルロック・行ロックは、実はいちばん上の階だけです。

| 階 | 名前 | 守るもの | 保持期間 | 見え方 |
|---|---|---|---|---|
| 上 | **重量ロック（heavyweight lock / regular lock）** | テーブル・トランザクションID・アドバイザリなど | トランザクション終了まで | `pg_locks`、`wait_event_type = 'Lock'` |
| 中 | **LWLock（軽量ロック）** | 共有メモリ上のデータ構造（バッファ、WAL、ロックテーブル自体など） | 数マイクロ秒〜ミリ秒 | `wait_event_type = 'LWLock'` |
| 下 | **スピンロック** | ごく短い変数の更新 | 数命令 | 見えない（CPU使用率として現れる） |

行ロックは別枠で、**タプルの `xmax` に書き込む** 方式でした（基礎編 §4）。

LWLock は「重量ロックの管理表そのもの」や「共有バッファのページ」を守る、内部実装用のロックです。デッドロック検出もなく、**短時間で必ず解放する** という実装上の規律で成り立っています。

---

## 2. 重量ロックテーブルと `max_locks_per_transaction`

テーブルロックは共有メモリ上の **ロックテーブル**（ハッシュ表）に記録されます。このサイズは起動時に固定です。

```
ロックテーブルのスロット数 ≒ max_locks_per_transaction × (max_connections + max_prepared_transactions)
                              （デフォルト 64）
```

名前に反して **「1トランザクションあたり64個まで」ではありません**。全体の合計枠で、1つのトランザクションが枠を大量に使うこともできます。枠を使い切ると次のエラーになります。

```
ERROR:  out of shared memory
HINT:  You might need to increase "max_locks_per_transaction".
```

### 何が大量にロックを使うのか

ロックは「テーブル」だけでなく **インデックスごと、パーティションごと** に取られます。

```
SELECT * FROM events WHERE user_id = 1;
  events がパーティション 365 個、各パーティションにインデックス 3 個
  → パーティションの絞り込み（プルーニング）が効かないと
     365 × (1 + 3) ≒ 1,460 個のロック
```

- 1トランザクションで多数のテーブルを `DROP` / `TRUNCATE` する
- `pg_dump`（全テーブルに ACCESS SHARE を取る）
- 大量パーティションへのクエリ

などで枠を使い切りやすくなります。`max_locks_per_transaction` の変更には再起動が必要です。

---

## 3. fast-path: 弱いロックはロックテーブルに書かない

### 問題: ロックテーブルの奪い合い

すべての SELECT がテーブルに ACCESS SHARE を取ります。もし毎回、共有のロックテーブル（全接続で1つ）に書き込むなら、そこが大渋滞になります。ロックテーブルは LWLock で守られている（16個のパーティションに分割）ので、同じテーブルを大量の接続が読むと **同じパーティションの LWLock を奪い合う** ことになります。

### 解決: 自分専用の小さな表に書く

PostgreSQL 9.2 で導入された **fast-path ロック** は、

> 弱いロック（`ACCESS SHARE` / `ROW SHARE` / `ROW EXCLUSIVE`）は、**各バックエンド専用の小さな配列** に記録するだけで済ませる

という最適化です。弱いロック同士は衝突しない（基礎編の衝突表）ので、他人に知らせる必要が無いからです。

```
バックエンドA の fast-path 枠: [orders, orders_pkey, users, users_pkey, ...]   ← 自分専用、奪い合いなし
バックエンドB の fast-path 枠: [orders, orders_pkey, ...]
共有ロックテーブル:            （弱いロックはここに来ない）
```

### 誰かが強いロックを取ろうとしたら

`ALTER TABLE` などが強いロックを取ろうとすると、そのテーブルについて fast-path を無効化し、全バックエンドの fast-path 枠から該当エントリを共有ロックテーブルへ移してから衝突判定します。強いロックはまれなので、この手間は許容されています。

`pg_locks.fastpath` 列で、そのロックが fast-path かどうかを確認できます。

```sql
SELECT relation::regclass, mode, fastpath FROM pg_locks WHERE pid = pg_backend_pid();
```

### fast-path 枠が溢れると急に遅くなる

fast-path の枠は **1バックエンドあたり16個**（PG17まで固定）しかありません。17個目以降の弱いロックは共有ロックテーブルに書かれます。

```
クエリが触るテーブル + インデックスの合計
  ≤ 16  → すべて fast-path。高並列でも速い
  > 16  → 溢れた分は共有ロックテーブル → LWLock "LockManager" の奪い合い
```

インデックスが多いテーブルの JOIN や、パーティションテーブルへのクエリで簡単に16を超えます。**普段は問題なく、同時接続が増えたときだけ** `wait_event = LockManager` が大量に出てスループットが頭打ちになる、という現れ方をします。

対策:

- パーティションのプルーニングが効くクエリにする（WHERE にパーティションキー）
- 使っていないインデックスを消す
- パーティション数を必要以上に増やさない
- PG18 以降は、fast-path の枠数が `max_locks_per_transaction` に応じて増えるようになったので、これを上げることで緩和できる

---

## 4. 行ロック待ちの裏側: `tuple` ロックと待ち順

基礎編では「行ロック待ちは `pg_locks` に `transactionid` 待ちとして現れる」と書きました。待っている人が複数いると、もう少し複雑です。

```
T1: UPDATE t ... WHERE id = 1;  （ロック保持中）
T2: UPDATE t ... WHERE id = 1;  （待ち）
T3: UPDATE t ... WHERE id = 1;  （待ち）
T4: UPDATE t ... WHERE id = 1;  （待ち）
```

行ロックはタプルに書かれているだけで待ち行列を持たないので、そのままだと T1 終了時に T2〜T4 が一斉に飛びつき、順番が保証されません。そこで PostgreSQL は、**行を待つ人はまず `tuple` という重量ロックを取る** ことで順番を作ります。

| 待っている人 | pg_locks に見えるもの |
|---|---|
| T2（先頭） | `tuple` ロックを取得済み + `transactionid`（T1）を待ち |
| T3, T4 | `tuple` ロックを待ち（T2 の後ろに並ぶ） |

ホットな1行（在庫カウンタ、集計行など）への更新が集中すると、`tuple` 待ちが大量に並ぶのはこのためです。

`pg_locks.locktype` に出てくる主な値:

| locktype | 意味 |
|---|---|
| `relation` | テーブル・インデックスのロック |
| `transactionid` | あるトランザクションの終了待ち（行ロック待ちの本体） |
| `virtualxid` | XID を持たないトランザクションの終了待ち（CREATE INDEX CONCURRENTLY が待つ相手など） |
| `tuple` | 行ロック待ちの順番取り |
| `extend` | テーブルファイルの拡張（大量 INSERT で競合しうる） |
| `advisory` | アドバイザリロック |

---

## 5. よく見る LWLock 待ち

`pg_stat_activity.wait_event_type = 'LWLock'` のときの `wait_event` と、主な原因です（名前は PG13 以降のもの）。

| wait_event | 守っているもの | よくある原因 |
|---|---|---|
| `LockManager` | 共有ロックテーブル | fast-path 溢れ（§3）。多パーティション・多インデックス × 高並列 |
| `BufferMapping` | 共有バッファの対応表 | `shared_buffers` に乗らないデータを大量に読み込み・追い出し |
| `BufferContent` | 個々のバッファページ | 同じページへの集中アクセス（連番主キーの右端ページ、ホットな行） |
| `WALWrite` / `WALInsert` | WAL の書き込み | コミットが多すぎる、ディスクが遅い |
| `SubtransSLRU` | サブトランザクション情報 | SAVEPOINT を大量に使う（後述） |
| `MultiXactMemberSLRU` / `MultiXactOffsetSLRU` | MultiXact 情報 | 同じ行への共有ロック集中（→ [外部キー](./postgres-lock-foreign-key.md) §6） |
| `XactSLRU` | コミット状態（`pg_xact`） | 古いトランザクションのコミット状態を大量に参照 |

### サブトランザクションの罠

`SAVEPOINT` や、PL/pgSQL の `BEGIN ... EXCEPTION` ブロック、一部のORMの「ネストしたトランザクション」は、内部で **サブトランザクション** を作ります。

1つのトランザクション内でサブトランザクションが **64個を超える** と、各バックエンドのキャッシュから溢れ、他のセッションが可視性を判定するたびに `pg_subtrans` を引く必要が出ます。これが全セッションの `SubtransSLRU` 待ちとなって現れ、**1つの行儀の悪いトランザクションがデータベース全体を遅くする** ことがあります。

- ループの中で `EXCEPTION` ブロックを使わない
- 大量の SAVEPOINT を作るバッチを避ける

---

## 6. 観測の仕方

LWLock 待ちは一瞬なので、1回 `pg_stat_activity` を見ただけでは捉えにくいです。**何度もサンプリングして集計** します。

```sql
-- 1秒おきに数十回実行して集計するイメージ
SELECT wait_event_type, wait_event, count(*)
FROM pg_stat_activity
WHERE state = 'active'
GROUP BY 1, 2
ORDER BY 3 DESC;
```

継続的に見るなら `pg_wait_sampling` 拡張や、クラウドの Performance Insights / Query Insights のような待機イベント可視化機能を使います。

---

## 7. まとめ

- ロックは **重量ロック（pg_locks）/ LWLock（内部構造）/ スピンロック** の3階建て。行ロックはタプルに直接書く
- `max_locks_per_transaction` は **全体の枠** を決める。パーティション・インデックスごとにロックを取るので、多パーティションで枯渇しやすい
- 弱いロックは **fast-path（バックエンドごとに16枠、PG18で拡張可能）** で処理される。溢れると `LockManager` の奪い合いで高並列時に頭打ちになる
- 複数人の行ロック待ちは `tuple` ロックで順番を作る
- `wait_event_type = 'LWLock'` は **サンプリングして集計**。SubtransSLRU・MultiXact 系はアプリの使い方が原因のことが多い

---

## 参考

- PostgreSQL公式ドキュメント「pg_locks」 https://www.postgresql.org/docs/current/view-pg-locks.html
- PostgreSQL公式ドキュメント「Wait Events（pg_stat_activity）」 https://www.postgresql.org/docs/current/monitoring-stats.html#WAIT-EVENT-TABLE
- PostgreSQL公式ドキュメント「max_locks_per_transaction」 https://www.postgresql.org/docs/current/runtime-config-locks.html
- PostgreSQL ソースコード「src/backend/storage/lmgr/README」 https://github.com/postgres/postgres/blob/master/src/backend/storage/lmgr/README
