# 比較: PostgreSQL と MySQL（InnoDB）の MVCC ― 追記型と undo 型

対象: [PostgreSQLのMVCCの基礎](./01-basics.md) を読んだ人
ゴール: 同じ「MVCC」でも、**古い版をどこに置くか** で何が変わるのか（VACUUM の有無、UPDATE のコスト、長いトランザクションの痛み方、分離レベルの挙動）を説明できるようになる

関連: [VACUUMと膨張](./02-vacuum-bloat.md) / [Serializable と異常現象](./03-serializable.md) / [インデックス: クラスタ化と非クラスタ化](../../fundamentals/index/02-clustered.md) / [インデックス: カバリング](../../fundamentals/index/03-covering.md) / [インデックス: LSM-Tree](../../fundamentals/index/06-lsm-tree.md)

---

## 1. 一言でいうと

| | PostgreSQL | InnoDB |
|---|---|---|
| UPDATE | 新しい版を **テーブルに追記** | テーブルの行を **その場で書き換え**、古い版を **undo ログ** に退避 |
| 古い版の場所 | テーブル本体（ヒープ） | undo ログ（別領域） |
| 最新の版を読む | そのまま見える版を探す | そのまま読める |
| 古い版を読む | そのまま見える版を探す | undo をたどって **復元** する |
| 掃除 | **VACUUM** | **purge**（バックグラウンドスレッド） |

Oracle も InnoDB と同じ undo 型、SQL Server の RCSI（Read Committed Snapshot）は tempdb に版を退避する方式です。追記型は PostgreSQL がほぼ唯一の主要な例です。

---

## 2. InnoDB の仕組み

### 行の隠し列

InnoDB のテーブルは **主キー順の B+Tree（クラスタ化インデックス）** そのものです（→ [クラスタ化と非クラスタ化](../../fundamentals/index/02-clustered.md)）。各行には隠し列があります。

| 隠し列 | 意味 | PostgreSQL で近いもの |
|---|---|---|
| `DB_TRX_ID`（6バイト） | この行を最後に変更したトランザクションID | `xmin` |
| `DB_ROLL_PTR`（7バイト） | 変更前の版が入った undo レコードへのポインタ | `ctid` チェーン（向きが逆） |

### UPDATE

```
UPDATE t SET v = 'B' WHERE id = 1;   （トランザクション 101）

クラスタ化インデックス:  [id=1, v='B', trx=101, roll_ptr ─┐]   ← その場で書き換え
                                                          ↓
undo ログ:                                  [v='A', trx=100, roll_ptr → さらに前の版]
```

最新版は常にテーブル側にあり、古い版は undo ログに **新しい→古い** の向きでつながります。

### 読み取り（Read View）

InnoDB のスナップショットは **Read View** と呼ばれ、中身は PostgreSQL とほぼ同じです（実行中のトランザクションIDの一覧と、上限・下限）。

```
行を読む:
  ① テーブル上の最新版の DB_TRX_ID を見る
  ② 自分の Read View から見えるなら、それを返す
  ③ 見えなければ DB_ROLL_PTR をたどって undo から1つ前の版を復元し、②に戻る
```

PostgreSQL は「ヒープ上に並んだ複数の版から、見える1つを選ぶ」、InnoDB は「最新版から、見える版まで巻き戻す」という違いです。

### DELETE と purge

DELETE は行に削除マークを付けるだけで、物理削除は **purge スレッド** が行います。purge は「もう誰も必要としない undo ログ」も捨てます。考え方は VACUUM とほぼ同じですが、**バックグラウンドで常時動いていて、テーブル本体に古い版が残らない** のが違いです。

---

## 3. 何が違ってくるか

### 3.1 テーブルの膨張

| | PostgreSQL | InnoDB |
|---|---|---|
| UPDATE の多いテーブル | 古い版がテーブル内に溜まり **膨張しやすい** | テーブルサイズはほぼ一定。古い版は undo に行く |
| 長いトランザクションがいると | テーブルとインデックスが膨張 | **undo ログ（History list length）が膨張** |

InnoDB でも長いトランザクションは問題を起こしますが、場所が違います。

```sql
-- MySQL: purge されずに溜まっている undo の量
SHOW ENGINE INNODB STATUS\G
--   History list length 1234567   ← 増え続けていたら長いトランザクションを疑う
```

### 3.2 長いトランザクションの痛み方

- **PostgreSQL**: 古いスナップショットを持つ読み取り自体は速い（見える版が物理的にある）。痛むのは **他の人**（膨張で全員が遅くなる）
- **InnoDB**: 古いスナップショットで読むと、**undo を長くたどって復元する** ので、その読み取りが遅くなる。History list が伸びると、最新版を読む人にも影響が出る

### 3.3 UPDATE とインデックス

ここが設計上いちばん大きな違いです。

```
PostgreSQL: インデックスは「ヒープ上の物理位置（ctid）」を指す
InnoDB:     セカンダリインデックスは「主キーの値」を指す
```

この「行の場所」の持ち方の違い自体は [クラスタ化と非クラスタ化 §3](../../fundamentals/index/02-clustered.md) で説明しています。ここでは MVCC の UPDATE で何が起きるかを見ます。

| | PostgreSQL | InnoDB |
|---|---|---|
| インデックス列 **以外** を UPDATE | 新しい版の位置が変わるので、**全インデックスにエントリ追加**（HOT 更新なら回避） | 行はその場で書き換え。**セカンダリインデックスは触らない** |
| インデックス列を UPDATE | 全インデックスにエントリ追加 | そのインデックスだけ「古いエントリに削除マーク + 新エントリ」 |
| セカンダリインデックスで検索 | インデックス → ヒープ（1回） | インデックス → **主キーの B+Tree をもう一度たどる**（2回） |

インデックスが10本あるテーブルで1列だけ UPDATE すると、PostgreSQL では（HOT にならなければ）10本すべてに書き込みが発生します。これは **書き込み増幅** と呼ばれ、Uber が 2016 年に PostgreSQL から MySQL へ移行した理由として挙げた点の1つです。
PostgreSQL 側は HOT 更新（基礎編 §7）、PG14 のボトムアップ削除などで対策していますが、構造的な差は残っています。

### 3.4 セカンダリインデックスと可視性

どちらも **インデックスには版の可視性情報がない**（または不完全）ので、インデックスだけで答えを返せるか判断が必要です。

| | PostgreSQL | InnoDB |
|---|---|---|
| 判断材料 | Visibility Map（ページ全体が全員に見えるか） | ページの `PAGE_MAX_TRX_ID`（ページを最後に変えたトランザクション） |
| 見えるか分からないとき | ヒープを読みに行く（Heap Fetches） | クラスタ化インデックスを読みに行く |

詳しくは [カバリングインデックス](../../fundamentals/index/03-covering.md) §3 で扱っています。

### 3.5 ロールバックとクラッシュリカバリ

| | PostgreSQL | InnoDB |
|---|---|---|
| ROLLBACK | `pg_xact` に「アボート」と書くだけ。**一瞬** | undo を適用して元に戻す。**大きなトランザクションほど時間がかかる** |
| クラッシュ後 | WAL を REDO するだけ（未コミット分は「アボート扱い」で見えないだけ） | REDO の後、未コミット分を undo で巻き戻す |

1億行を UPDATE して途中でキャンセルすると、PostgreSQL は即座に終わりますが（ゴミは VACUUM が後で掃除）、InnoDB は同じくらいの時間をかけて巻き戻すことがあります。

### 3.6 トランザクションIDの周回

| | PostgreSQL | InnoDB |
|---|---|---|
| トランザクションIDのサイズ | **32bit**（約42億） | **48bit**（約281兆） |
| 周回対策 | **凍結（freeze）が必須**。怠ると書き込み停止 | 実質不要 |

PostgreSQL の運用で語られる「wraparound 事故」は、InnoDB には基本的にありません（→ [VACUUMと膨張](./02-vacuum-bloat.md) §6）。

---

## 4. 分離レベルの挙動の違い

MVCC の仕組みが似ていても、**分離レベルの意味はかなり違います**。

### デフォルト

| | PostgreSQL | InnoDB |
|---|---|---|
| デフォルト | **Read Committed** | **Repeatable Read** |

### InnoDB の「一貫性読み取り」と「現在読み取り」

InnoDB の Repeatable Read では、読み取りが2種類あります。

| 種類 | 対象 | 読む版 |
|---|---|---|
| 一貫性読み取り（consistent read） | 普通の `SELECT` | トランザクション最初の読み取り時点のスナップショット |
| 現在読み取り（current read） | `UPDATE` / `DELETE` / `SELECT ... FOR UPDATE / FOR SHARE` | **最新のコミット済みの版**（ロックを取る） |

これが PostgreSQL と違う挙動を生みます。

```sql
-- InnoDB, REPEATABLE READ
-- T1                                       -- T2
START TRANSACTION;
SELECT count(*) FROM t WHERE v = 'x';  -- 0
                                            INSERT INTO t (v) VALUES ('x'); COMMIT;
SELECT count(*) FROM t WHERE v = 'x';  -- 0（スナップショット）
UPDATE t SET v = 'y' WHERE v = 'x';    -- 1 row affected!（最新の版に対して実行される）
SELECT count(*) FROM t WHERE v = 'y';  -- 1（自分が更新した行は見えるようになる）
```

PostgreSQL の Repeatable Read なら、UPDATE も自分のスナップショットで行を探すので、T2 の行は対象になりません（同じ行を更新しようとした場合はシリアライズエラー）。

### 更新の消失

| | PostgreSQL Repeatable Read | InnoDB Repeatable Read |
|---|---|---|
| 2人が同じ行を「読んで → アプリで計算 → 書く」 | 後から書いた方が **エラー**（`could not serialize access`） | **エラーにならず上書き**（更新の消失が起きる） |

InnoDB では、読んでから書く処理は `SELECT ... FOR UPDATE` で守る必要があります。

### ファントムの防ぎ方: ギャップロック

InnoDB の Repeatable Read は、現在読み取りでのファントムを **ギャップロック / ネクストキーロック**（インデックスのキーとキーの「間」をロックする）で防ぎます。

```sql
-- InnoDB, REPEATABLE READ
SELECT * FROM t WHERE id BETWEEN 10 AND 20 FOR UPDATE;
-- id 10〜20 の行だけでなく、その範囲の「隙間」もロック → 他人は id=15 を INSERT できない
```

- 利点: 予約の重複チェックのような「存在しない行」を条件にした処理を、ロックで守れる
- 欠点: **INSERT がブロックされ、デッドロックが増える**。インデックスが効かないと広い範囲がロックされる

PostgreSQL にはギャップロックがありません。同じ問題は、排他制約や Serializable（SSI、待たせない述語ロック）で解きます（→ [Serializable と異常現象](./03-serializable.md)）。

### Serializable

| | PostgreSQL | InnoDB |
|---|---|---|
| 方式 | **SSI**（待たせず、危険な依存を検出してエラー） | **ロック方式**（普通の SELECT を `FOR SHARE` に変換） |
| 特徴 | 読み書きが待ち合わない。誤検知でエラー → リトライ | 読み取りが書き込みを待たせる。デッドロックが増える |

---

## 5. まとめ表

| 観点 | PostgreSQL（追記型） | InnoDB（undo 型） |
|---|---|---|
| 古い版の場所 | テーブル本体 | undo ログ |
| 掃除 | VACUUM（膨張に注意） | purge（History list length に注意） |
| 非インデックス列の UPDATE | 全インデックス更新（HOT なら回避） | セカンダリインデックスは触らない |
| セカンダリ検索 | インデックス → ヒープ | インデックス → 主キー B+Tree |
| ROLLBACK | 一瞬 | 巻き戻しに時間がかかる |
| XID 周回 | 32bit、凍結必須 | 48bit、実質不要 |
| デフォルト分離レベル | Read Committed | Repeatable Read |
| RR での更新の消失 | エラーで防ぐ | 起きる（FOR UPDATE が必要） |
| ファントム対策 | スナップショット / SSI | ギャップロック |
| Serializable | SSI（待たない） | ロック方式（待つ） |

どちらが優れているというより、**PostgreSQL は「読み取りとロールバックを安く、掃除を後回し」**、**InnoDB は「テーブルを綺麗に保ち、古い版を読む人と巻き戻しにコストを払う」** というトレードオフです。

> 補足: PostgreSQL にも undo 型のストレージを追加する試みがあります（かつての zheap、拡張として開発されている OrioleDB など）。PostgreSQL 12 以降のテーブルアクセスメソッド（Table AM）の仕組みにより、ストレージ方式を差し替える余地が生まれています。

---

## 参考

- MySQL公式ドキュメント「InnoDB Multi-Versioning」 https://dev.mysql.com/doc/refman/8.4/en/innodb-multi-versioning.html
- MySQL公式ドキュメント「Consistent Nonlocking Reads」 https://dev.mysql.com/doc/refman/8.4/en/innodb-consistent-read.html
- MySQL公式ドキュメント「InnoDB Locking（Gap Locks / Next-Key Locks）」 https://dev.mysql.com/doc/refman/8.4/en/innodb-locking.html
- PostgreSQL公式ドキュメント「Chapter 13. Concurrency Control」 https://www.postgresql.org/docs/current/mvcc.html
- Uber Engineering「Why Uber Engineering Switched from Postgres to MySQL」(2016)
