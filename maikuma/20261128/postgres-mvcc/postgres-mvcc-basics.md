# PostgreSQLのMVCCの基礎 ― 読み取りと書き込みがぶつからない仕組み

対象: DB初心者〜中級者
ゴール: 「PostgreSQLでは SELECT が UPDATE を待たない」理由と、その代償として **VACUUM が必要になる** 理由を説明できるようになる

---

## 1. MVCCがないと何が起きるか

同時に動く2つのトランザクションを考えます。

```
T1: UPDATE accounts SET balance = 0 WHERE id = 1;   （まだCOMMITしていない）
T2: SELECT balance FROM accounts WHERE id = 1;
```

T2 は何を読むべきでしょうか。

- T1 の書きかけの値 `0` を読む → T1 がROLLBACKしたら **存在しなかった値** を読んだことになる（ダーティリード）
- T1 が終わるまで待つ → 正しいが、**読み取りが書き込みに待たされる**

素朴なロック方式では後者になり、更新の多いテーブルでは読み取りがどんどん詰まります。

**MVCC（Multi-Version Concurrency Control, 多版型同時実行制御）** は第3の道を取ります。

> 行を上書きせずに **新しいバージョンを追加** し、各トランザクションには **自分が見てよいバージョン** だけを見せる

T2 は T1 の変更前のバージョンを読めばよいので、待つ必要がありません。

---

## 2. 行は「バージョン」として保存される

PostgreSQLのテーブルの1行（物理的には **タプル** と呼ぶ）には、ユーザーが定義した列のほかに、隠れたシステム列があります。

| システム列 | 意味 |
|---|---|
| `xmin` | このバージョンを **作った** トランザクションのID |
| `xmax` | このバージョンを **削除（または更新）した** トランザクションのID。0なら未削除 |
| `ctid` | このバージョンの物理的な位置（ページ番号, ページ内の番号） |

これらは `SELECT` で明示すれば見られます。

```sql
CREATE TABLE t (id int, v text);
INSERT INTO t VALUES (1, 'A');

SELECT xmin, xmax, ctid, * FROM t;
--  xmin | xmax | ctid  | id | v
-- ------+------+-------+----+---
--   100 |    0 | (0,1) |  1 | A
```

### トランザクションID（XID）

トランザクションが書き込みをすると、**単調増加する32bitの番号（XID）** が割り当てられます。「どのトランザクションが先に始まったか」をこの番号で判断します。

```sql
SELECT pg_current_xact_id();   -- 現在のトランザクションのXID
```

---

## 3. INSERT / UPDATE / DELETE で何が起きるか

### INSERT

新しいタプルを追加し、`xmin` に自分のXIDを書きます。

```
XID 100: INSERT (1, 'A')

  ctid  | xmin | xmax | 値
  (0,1) | 100  |  0   | (1,'A')
```

### UPDATE = 「古い版の削除」+「新しい版の追加」

PostgreSQLの UPDATE は **その場で書き換えません**。

```
XID 101: UPDATE t SET v = 'B' WHERE id = 1;

  ctid  | xmin | xmax | 値
  (0,1) | 100  | 101  | (1,'A')   ← 古い版。xmax に 101 が入る
  (0,2) | 101  |  0   | (1,'B')   ← 新しい版
```

古い版の `ctid` は新しい版を指すように更新され、**バージョンのチェーン** ができます。

### DELETE

タプルを消さずに、`xmax` に自分のXIDを書くだけです。

```
XID 102: DELETE FROM t WHERE id = 1;

  ctid  | xmin | xmax | 値
  (0,1) | 100  | 101  | (1,'A')
  (0,2) | 101  | 102  | (1,'B')   ← xmax が入っただけで、物理的には残っている
```

つまり **UPDATE も DELETE も、古いデータは物理的に残り続けます**。これが後で説明する VACUUM が必要な理由です。

> 補足: `xmax` は行ロック（`SELECT ... FOR UPDATE` など）の記録にも使われます。ロックの記事で「行ロックは行そのものに書き込まれる」と説明したのはこのことです。

---

## 4. スナップショット: 「どの版が見えるか」の判定材料

各トランザクション（または各文）は、開始時に **スナップショット** を取ります。スナップショットは「その瞬間に、どのトランザクションが終わっていて、どれが実行中か」の記録です。

```sql
SELECT pg_current_snapshot();
--  100:104:100,102
```

この `xmin:xmax:実行中リスト` は次の意味です。

| 部分 | 意味 |
|---|---|
| `100`（xmin） | これより小さいXIDはすべて終了済み |
| `104`（xmax） | これ以上のXIDはまだ始まっていない（＝未来） |
| `100,102`（実行中リスト） | スナップショット取得時点で実行中だったXID |

これにより、各XIDは次のどちらかに分類されます。

- **過去**: スナップショット時点で終了済み（コミットしていれば、その変更は見える）
- **見えない**: 実行中だった、またはまだ始まっていなかった（その変更は見えない）

上の例では、XID 101 と 103 は「過去」、100・102・104以降は「見えない」です。

---

## 5. 可視性ルール（簡略版）

あるタプルが自分に見えるかどうかは、おおむね次のルールで決まります。

```
見える ⇔
  ① xmin のトランザクションがコミット済みで、自分のスナップショットから見て「過去」
  かつ
  ② xmax が 0
     または xmax のトランザクションがアボートした
     または xmax のトランザクションが自分のスナップショットから見て「見えない」
```

言い換えると「**作られたことは見えていて、消されたことはまだ見えていない**」バージョンが見えます。
（自分自身が書いた変更は、コミット前でも自分には見えます）

### 具体例

```
  ctid  | xmin | xmax | 値
  (0,1) | 100  | 101  | (1,'A')
  (0,2) | 101  |  0   | (1,'B')
```

| 読む側 | XID 101 の状態 | 見える版 |
|---|---|---|
| 101 開始前にスナップショットを取った T | 「見えない」 | `(0,1)` の `'A'` |
| 101 コミット後にスナップショットを取った T | 「過去」かつコミット済み | `(0,2)` の `'B'` |
| 101 がROLLBACKした場合 | アボート | `(0,1)` の `'A'`（`(0,2)` は永遠に見えない） |

どの場合も **ロック待ちは発生しません**。読み取り側は可視性を判定して、見える版を選ぶだけです。

### コミット状態はどこにある？

XIDがコミットしたかどうかは **`pg_xact`（旧称 clog）** という、XIDごとに2bitの状態を持つファイルに記録されています。
毎回これを引くのは遅いので、一度判定したタプルには **ヒントビット**（「xminはコミット済み」などのフラグ）が書き込まれ、次からは素早く判定できます。

> そのため、**SELECTだけでもページが更新されて書き込みが発生する** ことがあります。初めて見ると驚くポイントです。

---

## 6. 分離レベルとスナップショット

「スナップショットをいつ取るか」によって、分離レベルの振る舞いが変わります。

| 分離レベル | スナップショットを取るタイミング | 特徴 |
|---|---|---|
| **Read Committed**（デフォルト） | **文ごと** | 文を実行するたびに、その時点のコミット済みデータが見える |
| **Repeatable Read** | **トランザクションの最初の文** | トランザクション中ずっと同じデータが見える |
| **Serializable** | Repeatable Read と同じ + 依存関係の監視 | 直列に実行したのと同じ結果を保証（SSI） |

※ `Read Uncommitted` を指定しても、PostgreSQLでは Read Committed として動きます（ダーティリードは起きない）。

### 例: Read Committed と Repeatable Read の違い

```sql
-- T1                                  -- T2
BEGIN;
SELECT v FROM t WHERE id = 1;  -- 'A'
                                       UPDATE t SET v = 'B' WHERE id = 1;
                                       COMMIT;
SELECT v FROM t WHERE id = 1;
-- Read Committed  → 'B'（文ごとに新しいスナップショット）
-- Repeatable Read → 'A'（最初のスナップショットを使い続ける）
COMMIT;
```

### 書き込み同士がぶつかったら

MVCCで解決できるのは **読み取りと書き込み** の衝突です。**同じ行への書き込み同士** は、行ロックで後から来た方が待ちます。先行トランザクションが終わったあとの挙動は分離レベルで異なります。

- **Read Committed**: 先行がコミットしたら、**最新の版に対して WHERE 条件を再評価** して更新を続行する
- **Repeatable Read / Serializable**: 自分のスナップショットより新しい変更とぶつかったので、エラーになる

```
ERROR:  could not serialize access due to concurrent update
```

Repeatable Read 以上を使う場合、アプリ側で **リトライする前提** の設計が必要です。

### Read Committed での注意点

```sql
-- 安全: DB内で読んで計算して書く（最新の版に対して再評価される）
UPDATE accounts SET balance = balance - 100 WHERE id = 1;

-- 危険: アプリで読んでから書く（読んだ後に他人が更新すると上書きしてしまう）
SELECT balance FROM accounts WHERE id = 1;          -- 1000
UPDATE accounts SET balance = 900 WHERE id = 1;     -- 他人の更新を消すかも
```

後者は `SELECT ... FOR UPDATE` で行ロックを取るか、Repeatable Read を使って防ぎます。

---

## 7. MVCCの代償: 不要な版（デッドタプル）が溜まる

UPDATE や DELETE のたびに古い版が残るので、放っておくとテーブルが膨れ上がります。

**どのトランザクションからも見えなくなった古い版** を **デッドタプル** と呼びます。

```
  ctid  | xmin | xmax | 値
  (0,1) | 100  | 101  | (1,'A')   ← 101 がコミット済みで、101より前のスナップショットを持つ人がもういない → デッド
  (0,2) | 101  |  0   | (1,'B')
```

### VACUUM

デッドタプルを掃除するのが **VACUUM** です。

| コマンド | やること | ロック |
|---|---|---|
| `VACUUM` | デッドタプルの領域を **再利用可能** にする（ファイルサイズは基本的に縮まない） | 通常の読み書きを止めない |
| `VACUUM FULL` | テーブルを丸ごと書き直して **ファイルを縮める** | `ACCESS EXCLUSIVE`（SELECTすら止まる） |

通常は **autovacuum**（バックグラウンドで自動実行されるVACUUM）に任せます。デッドタプルが一定数を超えたテーブルに自動で実行されます。

### 長いトランザクションは掃除を妨げる

VACUUM が消せるのは「**誰からも見えなくなった版**」だけです。

```
10:00  T1: BEGIN; SELECT ...;   （Repeatable Read のまま放置 / idle in transaction）
10:01〜 大量の UPDATE が走る
         → T1 のスナップショットから見えるかもしれないので、古い版を消せない
         → テーブルとインデックスが膨張（bloat）し続ける
```

長時間のバッチ、放置された `idle in transaction`、レプリカの `hot_standby_feedback` などが原因になりやすいです。

```sql
-- 古いスナップショットを抱えているセッションを探す
SELECT pid, state, now() - xact_start AS xact_age, backend_xmin, query
FROM pg_stat_activity
WHERE backend_xmin IS NOT NULL
ORDER BY age(backend_xmin) DESC;
```

### HOT（Heap-Only Tuple）更新

UPDATE のたびに新しい版ができると、**インデックスにも新しい版へのエントリを追加** する必要があり、コストがかかります。

次の2条件を満たすと、PostgreSQLは **HOT更新** を行い、インデックスを更新せずに済ませます。

1. インデックスが張られている列を変更していない
2. 新しい版を **同じページ内** に置ける空きがある

インデックスは古い版を指したままで、そこから同じページ内の `ctid` チェーンをたどって新しい版に到達します。
更新の多いテーブルでは `fillfactor` を下げて（例: 90）ページに空きを残しておくと、HOT更新が起きやすくなります。

---

## 8. XIDの周回（wraparound）と凍結

XIDは **32bit（約42億）** なので、いつか使い切って一周します。PostgreSQLはXIDを円環として扱い、「自分より約21億前までは過去、約21億先までは未来」と判断します。

そのままだと、非常に古い行のXIDが一周して **「未来のトランザクションが作った行」と誤判定され、突然見えなくなる** という事故が起きます。

これを防ぐのが **凍結（freeze）** です。

- 十分に古いタプルには「**すべてのトランザクションから見える**」という印を付ける（以後XIDの比較をしない）
- 凍結も VACUUM（autovacuum）の仕事
- 凍結が追いつかず限界に近づくと、PostgreSQLは安全のため **新しい書き込みを拒否** する

```sql
-- データベースごとの「最も古い未凍結XID」の年齢（20億に近づいたら危険）
SELECT datname, age(datfrozenxid) FROM pg_database ORDER BY 2 DESC;
```

autovacuum を止めたり、長いトランザクションを放置したりしてはいけない、もう一つの大きな理由です。

---

## 9. まとめ

| 覚えること | 内容 |
|---|---|
| MVCCの考え方 | 行を上書きせず新しい版を追加し、各トランザクションは見てよい版だけを見る |
| xmin / xmax | その版を作ったXIDと、消したXID |
| UPDATE | 古い版の削除 + 新しい版の追加。古い版は物理的に残る |
| スナップショット | 「どのXIDが終わっていたか」の記録。これで可視性を判定する |
| 分離レベル | Read Committed は文ごと、Repeatable Read はトランザクションごとにスナップショット |
| 書き込み同士 | MVCCでは解決しない。行ロックで待ち、RR以上ではエラーになりうる |
| VACUUM | デッドタプルの掃除とXIDの凍結。autovacuumに任せ、長いトランザクションを避ける |

関連: [PostgreSQLのロックの基礎](../postgres-lock/postgres-lock-basics.md)

続き: [VACUUMと膨張](./postgres-mvcc-vacuum-bloat.md) / [Serializable と異常現象](./postgres-mvcc-serializable.md) / [InnoDB との比較](./postgres-mvcc-vs-innodb.md)

---

## 参考

- PostgreSQL公式ドキュメント「Chapter 13. Concurrency Control」 https://www.postgresql.org/docs/current/mvcc.html
- PostgreSQL公式ドキュメント「24.1. Routine Vacuuming」 https://www.postgresql.org/docs/current/routine-vacuuming.html
- PostgreSQL公式ドキュメント「Heap-Only Tuples (HOT)」 https://www.postgresql.org/docs/current/storage-hot.html
