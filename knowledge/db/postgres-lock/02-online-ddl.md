# エッジケース: 止めずにスキーマを変える ― オンラインDDL

対象: [PostgreSQLのロックの基礎](./postgres-lock-basics.md) を読んだ人
ゴール: 「この ALTER TABLE は本番で流して大丈夫か？」を、**取るロックの強さ** と **保持する時間（テーブル書き換え・全件スキャンの有無）** の2軸で判断できるようになる

関連: [外部キーと暗黙の行ロック](./postgres-lock-foreign-key.md) / [MVCC: VACUUMと膨張](../postgres-mvcc/postgres-mvcc-vacuum-bloat.md)

---

## 1. DDL が危ないのは「強さ × 長さ」

基礎編で見たとおり、多くの `ALTER TABLE` は `ACCESS EXCLUSIVE`（SELECT すら止める）を取ります。ただし、**一瞬で終わるなら** 問題になりません。危ないのは次の掛け算です。

| | 一瞬で終わる（メタデータ変更のみ） | 長くかかる（書き換え・全件スキャン） |
|---|---|---|
| **弱いロック**（SHARE UPDATE EXCLUSIVE など） | 安全 | だいたい安全（読み書きは通る） |
| **強いロック**（ACCESS EXCLUSIVE など） | `lock_timeout` 付きなら安全 | **危険**（その間テーブルが止まる） |

DDL が「長くかかる」原因は主に2つです。

- **テーブル書き換え（rewrite）**: 全行を新しいファイルに書き直す。テーブルサイズに比例して時間がかかる
- **検証スキャン**: 書き換えはしないが、制約を満たすか全行を読んで確認する

オンラインDDLのコツは、**「強いロックの区間」と「長い区間」を別のステップに分ける** ことです。

---

## 2. 前提: 一瞬で終わる DDL にも `lock_timeout` は必須

基礎編 §5 の「待ち行列の罠」を思い出してください。メタデータを変えるだけの一瞬の DDL でも、**ロックを取るまでの待ち時間** の間、後続の全クエリを止めます。

```sql
SET lock_timeout = '3s';          -- ロック待ちの上限
SET statement_timeout = '15min';  -- 書き換え系を誤って流したときの保険
ALTER TABLE users ADD COLUMN nickname text;
```

取れなかったら数秒あけてリトライします。マイグレーションツールに組み込むのが定番です。

### トランザクション内 DDL の落とし穴

PostgreSQL の DDL はトランザクションの中で実行でき、ロールバックもできます（便利な性質です）。ただし **ロックは COMMIT まで保持** されます。

```sql
BEGIN;
ALTER TABLE users ADD COLUMN a text;          -- ACCESS EXCLUSIVE を取得（一瞬）
UPDATE users SET a = 'x';                     -- ← 数分かかる。その間 users は ACCESS EXCLUSIVE のまま！
COMMIT;
```

多くのマイグレーションツールは1ファイル＝1トランザクションで実行するので、**DDL と大量データ更新を同じマイグレーションに入れない** ようにします。

---

## 3. 操作別: 安全か、どうすれば安全にできるか

### 3.1 カラム追加 `ADD COLUMN`

| 書き方 | 書き換え | 判定 |
|---|---|---|
| `ADD COLUMN c text`（デフォルトなし） | なし | 安全（一瞬） |
| `ADD COLUMN c int DEFAULT 0`（PG11+） | なし | 安全（一瞬） |
| `ADD COLUMN c timestamptz DEFAULT clock_timestamp()` | **あり** | 危険 |
| `ADD COLUMN c uuid DEFAULT gen_random_uuid()` | **あり** | 危険 |

PG11 以降、**揮発性でない（行ごとに値が変わらない）デフォルト値** は、各行に書き込まず「値が無い行はこのデフォルトとみなす」とカタログに記録するだけで済みます（`pg_attribute.attmissingval`）。
`now()` は文中で一定（STABLE）なので一瞬で済みますが、`clock_timestamp()` や `random()` は行ごとに値が違うので全行書き換えになります。

### 3.2 型変更 `ALTER COLUMN ... TYPE`

| 変更 | 書き換え |
|---|---|
| `varchar(50)` → `varchar(100)` / `text` | なし（バイナリ互換） |
| `varchar(100)` → `varchar(50)` | なし。ただし全件チェックあり |
| `int` → `bigint` | **あり**（インデックスも作り直し） |
| `timestamp` → `timestamptz` | 原則あり（PG12以降、セッションのタイムゾーンが UTC なら書き換えなし） |

`int → bigint`（主キーが21億に近づいた、の定番）は、`ACCESS EXCLUSIVE` を取ったまま全行書き換えになるので、大きなテーブルではそのまま流せません。**expand / contract（拡張してから縮小）** パターンで分割します。

```
1. 新カラムを追加            ALTER TABLE t ADD COLUMN id_new bigint;          （一瞬）
2. 新しい書き込みを両方に入れる  トリガー or アプリで id_new にも書く
3. 既存行をバッチで埋める      UPDATE t SET id_new = id WHERE id BETWEEN ... ; （数千行ずつ、こまめにCOMMIT）
4. インデックス・制約を準備    CREATE UNIQUE INDEX CONCURRENTLY ...; NOT NULL も後述の手順で
5. 短いメンテ区間で入れ替え    1トランザクションで RENAME / 制約付け替え（一瞬）
6. 古いカラムを削除           ALTER TABLE t DROP COLUMN id_old;               （一瞬）
```

ステップ3のバッチ更新は行ロックしか取らず、こまめに COMMIT すれば他の処理を長く待たせません（ただし大量の古い版が出るので VACUUM が追いつくか見ておく → [VACUUMと膨張](../postgres-mvcc/postgres-mvcc-vacuum-bloat.md)）。

### 3.3 `SET NOT NULL`

`ALTER COLUMN c SET NOT NULL` は、`ACCESS EXCLUSIVE` を取ったまま **全行を読んで NULL が無いか確認** します。書き換えはしませんが、大きなテーブルだと止まります。

PG12 以降は、**同じ意味の有効な CHECK 制約があればスキャンを省略** します。これを利用します。

```sql
-- ① 制約だけ付ける（既存行は検証しない）… ACCESS EXCLUSIVE だが一瞬
ALTER TABLE users ADD CONSTRAINT users_email_nn CHECK (email IS NOT NULL) NOT VALID;

-- ② 既存行を検証 … SHARE UPDATE EXCLUSIVE なので読み書きは止まらない
ALTER TABLE users VALIDATE CONSTRAINT users_email_nn;

-- ③ NOT NULL にする … ②の制約があるのでスキャン不要、一瞬
ALTER TABLE users ALTER COLUMN email SET NOT NULL;

-- ④ 用済みの CHECK を消す
ALTER TABLE users DROP CONSTRAINT users_email_nn;
```

### 3.4 CHECK 制約・外部キーの追加 ― `NOT VALID` + `VALIDATE`

制約の追加は「ロック区間」と「検証区間」に分けられる代表例です。

| ステップ | CHECK | 外部キー |
|---|---|---|
| `ADD CONSTRAINT ... NOT VALID` | ACCESS EXCLUSIVE（一瞬） | 子・親とも SHARE ROW EXCLUSIVE（一瞬） |
| `VALIDATE CONSTRAINT` | SHARE UPDATE EXCLUSIVE（読み書きOK） | 子: SHARE UPDATE EXCLUSIVE / 親: ROW SHARE |

`NOT VALID` の時点で **新しく入る行には制約が効きます**。既存行の検証だけを後回しにする、という意味です。

外部キーを普通に `ADD FOREIGN KEY` すると、検証スキャンの間ずっと **親テーブルにも SHARE ROW EXCLUSIVE** がかかり、親への INSERT/UPDATE/DELETE が止まります。子テーブルのマイグレーションなのに親側のサービスが止まる、という事故になりやすいので要注意です（→ [外部キーと暗黙の行ロック](./postgres-lock-foreign-key.md)）。

### 3.5 主キー・ユニーク制約の追加

`ADD PRIMARY KEY` / `ADD UNIQUE` は内部でインデックスを作るので、その間テーブルをロックします。先にインデックスだけをオンラインで作り、それを制約に昇格させます。

```sql
CREATE UNIQUE INDEX CONCURRENTLY users_email_key ON users (email);
ALTER TABLE users ADD CONSTRAINT users_email_key UNIQUE USING INDEX users_email_key;  -- 一瞬
```

主キーの場合は対象列が NOT NULL である必要があり、そうでないと暗黙に `SET NOT NULL`（全件スキャン）が走ります。先に §3.3 の手順で NOT NULL にしておきます。

---

## 4. `CREATE INDEX CONCURRENTLY` の中身と落とし穴

### 何をしているのか

普通の `CREATE INDEX` は `SHARE` ロック（書き込みを止める）を取り、テーブルを1回読んで作ります。
`CONCURRENTLY` は `SHARE UPDATE EXCLUSIVE`（読み書きを止めない）だけで済ませる代わりに、**テーブルを2回スキャンし、途中で何度も「他のトランザクションの終了待ち」をします**。

```
① カタログに「作成中（invalid）」のインデックスを登録
② 待つ: このテーブルに書き込みうる既存トランザクションがすべて終わるまで
     （以降の書き込みは、新しいインデックスの存在を知っている）
③ 1回目のスキャン: スナップショットを取ってテーブルを読み、インデックスを構築
   → 構築後、新しい書き込みはこのインデックスにも反映されるようになる（ready）
④ 待つ: ③の間に始まっていた書き込みトランザクションが終わるまで
⑤ 2回目のスキャン: ③の後に入った行で、インデックスに漏れているものを追加
⑥ 待つ: ⑤のスナップショットより古いスナップショットを持つトランザクションが終わるまで
⑦ インデックスを valid にする（クエリで使われ始める）
```

### 落とし穴1: 長いトランザクションがいると終わらない

②④⑥の「待つ」は、**同じデータベース内の他のテーブルを触っているトランザクションも対象** になる場合があります（特に⑥は古いスナップショットを持つものすべて）。
「10分の分析クエリ」や `idle in transaction` が1本いるだけで、`CREATE INDEX CONCURRENTLY` はその終了を待ち続けます。テーブルを止めはしないので気付きにくく、「マイグレーションが終わらない」という形で現れます。

```sql
-- CONCURRENTLY が何を待っているか
SELECT pid, pg_blocking_pids(pid), wait_event_type, wait_event, query
FROM pg_stat_activity WHERE query ILIKE '%CONCURRENTLY%';

-- 進捗（PG12+）
SELECT phase, blocks_done, blocks_total, lockers_done, lockers_total
FROM pg_stat_progress_create_index;
```

### 落とし穴2: 失敗すると INVALID なインデックスが残る

デッドロック、ユニーク違反、キャンセルなどで途中失敗すると、**中途半端なインデックスが残ります**。

```sql
SELECT indexrelid::regclass FROM pg_index WHERE NOT indisvalid;
```

- クエリには使われないのに、**書き込みのたびに更新コストはかかる**
- ユニークインデックスの場合、**新しい書き込みに対してはユニーク性が効いてしまう** ことがある

`DROP INDEX CONCURRENTLY` で消してからやり直すか、`REINDEX INDEX CONCURRENTLY`（PG12+）で作り直します。

### 落とし穴3: トランザクションブロック内で実行できない

`BEGIN ... COMMIT` の中では実行できません（途中で自分でコミットしながら進むため）。マイグレーションツールでは「このマイグレーションはトランザクションを使わない」設定が必要です（Rails の `disable_ddl_transaction!` など）。

### 関連する CONCURRENTLY 系

| コマンド | 用途 |
|---|---|
| `DROP INDEX CONCURRENTLY` | インデックス削除で ACCESS EXCLUSIVE を取らない |
| `REINDEX ... CONCURRENTLY`（PG12+） | 膨張・破損したインデックスをオンラインで作り直す |
| `ALTER TABLE ... DETACH PARTITION ... CONCURRENTLY`（PG14+） | パーティション切り離し |
| `ATTACH PARTITION`（PG12+） | 親には SHARE UPDATE EXCLUSIVE のみ。事前に CHECK 制約を付けておくと検証スキャンを省略できる |

---

## 5. 早見表

| 操作 | ロック | 長い？ | 安全な方法 |
|---|---|---|---|
| ADD COLUMN（デフォルトなし/非揮発） | AX | 一瞬 | `lock_timeout` 付きでそのまま |
| ADD COLUMN（揮発性デフォルト） | AX | 書き換え | カラム追加 → バッチで埋める |
| DROP COLUMN | AX | 一瞬（論理削除） | そのまま（領域は後の書き換えで回収） |
| ALTER TYPE（非互換） | AX | 書き換え | expand / contract |
| SET NOT NULL | AX | 全件スキャン | CHECK NOT VALID → VALIDATE → SET NOT NULL |
| ADD CHECK / FOREIGN KEY | AX / SRX | 全件スキャン | NOT VALID → VALIDATE |
| ADD PRIMARY KEY / UNIQUE | AX | インデックス作成 | CREATE UNIQUE INDEX CONCURRENTLY → USING INDEX |
| CREATE INDEX | SHARE | インデックス作成 | CONCURRENTLY |
| RENAME TABLE / COLUMN | AX | 一瞬 | DB的には安全。アプリとの互換が問題（ビューで旧名を残す等） |
| VACUUM FULL / CLUSTER | AX | 書き換え | pg_repack などの外部ツール |

（AX = ACCESS EXCLUSIVE、SRX = SHARE ROW EXCLUSIVE）

---

## 6. まとめ

- DDL の危険度は **ロックの強さ × 保持時間**。強いロックを短く、長い処理は弱いロックで、が原則
- 一瞬で終わる DDL でも **`lock_timeout` + リトライ** は必須（待ち行列の罠）
- `NOT VALID` → `VALIDATE`、`CONCURRENTLY`、expand / contract で「強い区間」と「長い区間」を分ける
- `CREATE INDEX CONCURRENTLY` は **長いトランザクションがいると終わらない**、**失敗すると INVALID が残る**
- DDL と大量 UPDATE を同じトランザクションに入れない

---

## 参考

- PostgreSQL公式ドキュメント「ALTER TABLE」 https://www.postgresql.org/docs/current/sql-altertable.html
- PostgreSQL公式ドキュメント「CREATE INDEX（Building Indexes Concurrently）」 https://www.postgresql.org/docs/current/sql-createindex.html#SQL-CREATEINDEX-CONCURRENTLY
