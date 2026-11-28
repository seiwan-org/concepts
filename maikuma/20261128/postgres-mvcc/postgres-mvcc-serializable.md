# 発展: Serializable と異常現象 ― スナップショットだけでは防げないもの

対象: [PostgreSQLのMVCCの基礎](./postgres-mvcc-basics.md) §6 を読んだ人
ゴール: Repeatable Read（スナップショット分離）でも起きる **write skew** を説明でき、それを **ロック・制約・Serializable（SSI）** のどれで防ぐべきか選べるようになる

関連: [VACUUMと膨張](./postgres-mvcc-vacuum-bloat.md) / [InnoDB との比較](./postgres-mvcc-vs-innodb.md) / [ロックの基礎](../postgres-lock/postgres-lock-basics.md)

---

## 1. 異常現象のカタログ

同時実行で起きる「おかしな結果」には名前が付いています。

| 異常 | 何が起きるか |
|---|---|
| **ダーティリード** | 他人のコミット前の値を読む |
| **ノンリピータブルリード** | 同じ行を2回読んだら値が変わっていた |
| **ファントム** | 同じ条件で2回検索したら、行が増えて（減って）いた |
| **更新の消失（lost update）** | 2人が読んで→書くと、片方の書き込みが消える |
| **write skew** | 2人が **別々の行** を、互いの読んだ結果を前提に書き、合わせると制約が破れる |
| **読み取り専用の異常** | 書かないトランザクションが、ありえない組み合わせの状態を見る |

PostgreSQL の分離レベルごとの対応:

| 異常 | Read Committed | Repeatable Read | Serializable |
|---|---|---|---|
| ダーティリード | 起きない | 起きない | 起きない |
| ノンリピータブルリード | **起きる** | 起きない | 起きない |
| ファントム | **起きる** | 起きない（※） | 起きない |
| 更新の消失 | **起きる**（読んでから書く場合） | 起きない（エラーになる） | 起きない |
| write skew | **起きる** | **起きる** | 起きない |
| 読み取り専用の異常 | **起きる** | **起きる** | 起きない |

※ SQL標準では Repeatable Read でファントムが許されていますが、PostgreSQL の Repeatable Read はスナップショットを使うので起きません。

**PostgreSQL の Repeatable Read = スナップショット分離（Snapshot Isolation, SI）** です。SI はほとんどの異常を防ぎますが、write skew だけはすり抜けます。

---

## 2. write skew: スナップショットの盲点

### 例: 当直医が0人になる

ルール: 「当直医は常に1人以上」。今、Alice と Bob の2人が当直中です。

```sql
-- T1（Alice）                                  -- T2（Bob）
BEGIN ISOLATION LEVEL REPEATABLE READ;          BEGIN ISOLATION LEVEL REPEATABLE READ;
SELECT count(*) FROM doctors WHERE on_call;     SELECT count(*) FROM doctors WHERE on_call;
  -- 2 → 自分が抜けても1人残る                        -- 2 → 自分が抜けても1人残る
UPDATE doctors SET on_call = false              UPDATE doctors SET on_call = false
  WHERE name = 'Alice';                           WHERE name = 'Bob';
COMMIT;                                         COMMIT;
-- 結果: 当直医 0 人
```

なぜ防げないのか:

- 2人とも **同じスナップショット**（2人とも当直中）を見て判断した
- 書いた行は **別々**（Alice の行と Bob の行）なので、行ロックも衝突しない
- 「同じ行への書き込み同士」なら Repeatable Read はエラーにしてくれるが（基礎編 §6）、**書いた行が重ならない** のでチェックに引っかからない

**「読んだもの」と「書いたもの」がずれている** のが write skew の本質です。

### よくある write skew

| 場面 | 読むもの | 書くもの |
|---|---|---|
| 会議室予約の重複 | 「その時間に予約はあるか」 | 新しい予約行を INSERT |
| ユーザー名の重複（一意制約なし） | 「その名前は使われているか」 | 新しいユーザー行を INSERT |
| 残高の合計チェック | 普通預金 + 定期預金の合計 | どちらか一方から引き出し |
| 在庫の引当 | 引当済み数の合計 | 新しい引当行を INSERT |

予約・重複チェックのように **「まだ存在しない行」を条件にしている** 場合は特に厄介で、`SELECT ... FOR UPDATE` ではロックする行がそもそもありません。

---

## 3. 防ぎ方の選択肢

### 3.1 制約で防ぐ（最優先）

DB の制約で表現できるなら、それが一番確実で速いです。

```sql
-- ユーザー名の重複 → 一意制約
ALTER TABLE users ADD CONSTRAINT users_name_key UNIQUE (name);

-- 会議室予約の重複 → 排他制約（同じ部屋で時間帯が重なる行を禁止）
CREATE EXTENSION IF NOT EXISTS btree_gist;
ALTER TABLE bookings ADD CONSTRAINT no_overlap
  EXCLUDE USING gist (room_id WITH =, during WITH &&);
```

制約は内部で必要なロックを取るので、分離レベルに関係なく守られます。ただし「当直医は1人以上」のような **複数行にまたがる集計の条件** は制約で書けません。

### 3.2 ロックで防ぐ

読んだものを明示的にロックして、「読んだもの＝書くものと衝突させる」方法です。

```sql
-- 当直医の行を全部ロックしてから数える
SELECT count(*) FROM (
  SELECT 1 FROM doctors WHERE on_call FOR UPDATE
) s;
```

存在しない行が条件のときは、**衝突点を人工的に作ります**（conflict materialization）。

```sql
-- 「部屋」の行をロックしてから予約を確認・追加する
SELECT 1 FROM rooms WHERE id = 42 FOR UPDATE;
SELECT ... FROM bookings WHERE room_id = 42 AND during && '[10:00, 11:00)';
INSERT INTO bookings ...;
```

またはアドバイザリロック（`pg_advisory_xact_lock(hashtext('room:42'))`）を使います。
ロック方式は **すべてのコードパスで正しくロックを取る** ことに依存するので、書き忘れがあると破れます。

### 3.3 Serializable にする

アプリのコードを変えずに、DB に「直列実行と同じ結果になること」を保証させます。違反しそうなら、片方をエラーにします。

```sql
BEGIN ISOLATION LEVEL SERIALIZABLE;
...
COMMIT;
-- ERROR:  could not serialize access due to read/write dependencies among transactions
```

---

## 4. SSI の仕組み

PostgreSQL の Serializable は **SSI（Serializable Snapshot Isolation）** という方式です（PG9.1+）。

### 方針: ロックで待たせず、危ない形を検出して中断する

伝統的な Serializable は「読んだ行に共有ロックをかけて書き込みを待たせる」方式（2相ロック）で、読み取りと書き込みがぶつかり、待ちとデッドロックが増えます。
SSI はスナップショット分離のまま動き、**「誰が何を読んだか」を記録するだけ** で、待たせません。

### SIRead ロック（述語ロック）

Serializable トランザクションが読んだ範囲は、`SIReadLock` として記録されます。

```sql
SELECT locktype, relation::regclass, page, tuple, mode FROM pg_locks WHERE mode = 'SIReadLock';
--  locktype | relation | page | tuple | mode
--  tuple    | doctors  |    0 |     1 | SIReadLock
--  page     | doctors_on_call_idx | 3 |  | SIReadLock
```

名前は「ロック」ですが **誰もブロックしません**。「この範囲を読んだ」という記録です。トランザクション終了後も、関係するトランザクションが終わるまで残ります。

### rw 依存と「危険な構造」

他人が読んだ範囲に書き込むと、**rw 依存（rw-antidependency）** が記録されます。

```
T1 が読んだもの を T2 が書いた → T1 →rw T2（T1 は T2 の書き込みを見ていない = T1 は T2 より「前」でなければならない）
```

当直医の例では:

```
T1（Alice）は on_call 全体を読み、Bob の行を書いた T2 の変更を見ていない → T1 →rw T2
T2（Bob）  は on_call 全体を読み、Alice の行を書いた T1 の変更を見ていない → T2 →rw T1
  → T1 は T2 より前、かつ T2 は T1 より前 → 矛盾（どんな直列順でも説明できない）
```

SSI は、**rw 依存が2本連続する形（T_in →rw T_pivot →rw T_out）** を「危険な構造」として検出し、どれかを中断します。この形がなければ直列化可能であることが理論的に保証されています。

### 誤検知（偽陽性）がある

SSI は「危険な構造」を検出するだけで、本当に矛盾するかまでは調べません。また、記録の粒度が粗くなると関係ないトランザクションまで巻き込みます。

| 粒度 | いつそうなるか |
|---|---|
| 行（tuple） | インデックスで特定の行を読んだ |
| ページ | 1ページで多くの行を読んだ（`max_pred_locks_per_page`） |
| テーブル全体 | **シーケンシャルスキャンした**、または多くのページを読んだ（`max_pred_locks_per_relation`） |

シーケンシャルスキャンは「テーブル全体を読んだ」と記録されるので、**そのテーブルへのあらゆる書き込みと rw 依存になります**。Serializable を使うなら、**検索条件にインデックスが効くこと** がエラー率に直結します。

---

## 5. 読み取り専用の異常と `DEFERRABLE`

書き込みをしないトランザクションでも、スナップショット分離では「ありえない状態」を見ることがあります。

```
T1: 定期処理「今日の締め」（batch の番号を進める）
T2: 入金の登録（現在の batch 番号を読んで、その batch に入金を記録）
T3: レポート（現在の batch 番号を読み、締まった batch の合計を出す）

順序次第で T3 は「締まったはずの batch の合計」を出したのに、
後からその batch に入金が増えている、という直列実行ではありえない結果を見る
```

Serializable ではこれも検出して中断します。ただ、長いレポートが中断されるのは困ります。そこで、

```sql
BEGIN ISOLATION LEVEL SERIALIZABLE READ ONLY DEFERRABLE;
```

`DEFERRABLE` を付けると、**異常が起きえない「安全なスナップショット」が取れるまで開始時に少し待ち**、その後は SSI のオーバーヘッドなし・中断なしで実行されます。長時間の集計やバックアップ（`pg_dump --serializable-deferrable`）向けです。

---

## 6. Serializable を使うときの実務

### 必ずリトライする

Serializable では、正しいコードでもエラーは **正常な動作として** 起きます。

```python
for attempt in range(5):
    try:
        with conn.transaction(isolation="serializable"):
            do_business_logic(conn)
        break
    except SerializationFailure:   # SQLSTATE 40001
        sleep(random_backoff(attempt))
    except DeadlockDetected:       # SQLSTATE 40P01
        sleep(random_backoff(attempt))
```

- 再試行時は **トランザクション全体（読み取りから）** をやり直す。アプリが保持している読み取り結果は捨てる
- トランザクション内で外部APIを呼ぶ・メールを送るなどの **やり直せない副作用を入れない**

### すべてのトランザクションを Serializable にする

SSI の保証は「Serializable 同士」の間でしか効きません。同じテーブルを Read Committed で書き換えるトランザクションが混ざると、そこから write skew が入り込みます。

```sql
ALTER DATABASE app SET default_transaction_isolation = 'serializable';
```

### 制約

- **ホットスタンバイ（レプリカ）では Serializable を使えません**（要求するとエラー）。レプリカでの読み取りは Repeatable Read までです
- トランザクションを短く保つ（SIRead ロックが長く残るほど衝突が増える）
- 述語ロックの枠（`max_pred_locks_per_transaction`、デフォルト64）は共有メモリで、足りないと粒度が粗くなります

---

## 7. どれを選ぶか

| 状況 | おすすめ |
|---|---|
| 一意性・範囲の重複が条件 | **制約**（UNIQUE / EXCLUDE） |
| 単一行の「読んでから書く」 | `UPDATE ... SET x = x - 1` で DB 内で計算、または `FOR UPDATE` |
| 複数行にまたがる条件で、対象コードが少ない | ロック（衝突点を作る / アドバイザリロック） |
| 複雑な業務ルールが多く、ロックの書き忘れが怖い | **Serializable + リトライ** |
| 長いレポート | `SERIALIZABLE READ ONLY DEFERRABLE` または Repeatable Read |

---

## 8. まとめ

- PostgreSQL の Repeatable Read は **スナップショット分離**。ファントムも更新の消失も防ぐが、**write skew は防げない**
- write skew = **読んだもの と 書いたもの がずれている** ときに、2つのトランザクションが同じ古いスナップショットで判断して起きる
- 防ぎ方は **制約 > ロック（衝突点を作る） > Serializable** の順に検討
- SSI は **待たせずに rw 依存を記録し、危険な構造を見つけたら中断** する。誤検知があり、**シーケンシャルスキャンはテーブル全体の依存** になる
- Serializable は **リトライ前提**・**全トランザクションで統一**・**レプリカでは使えない**

---

## 参考

- PostgreSQL公式ドキュメント「13.2.3. Serializable Isolation Level」 https://www.postgresql.org/docs/current/transaction-iso.html#XACT-SERIALIZABLE
- PostgreSQL Wiki「Serializable Snapshot Isolation (SSI)」 https://wiki.postgresql.org/wiki/SSI
- Dan R. K. Ports, Kevin Grittner「Serializable Snapshot Isolation in PostgreSQL」(VLDB 2012)
