# エッジケース: VACUUM が追いつかない ― 膨張（bloat）と autovacuum のチューニング

対象: [PostgreSQLのMVCCの基礎](./postgres-mvcc-basics.md) を読んだ人
ゴール: 「テーブルが膨れて遅くなった」「autovacuum が終わらない」「wraparound の警告が出た」を、**VACUUM がなぜ掃除できなかったのか** で説明し、手を打てるようになる

関連: [Serializable と異常現象](./postgres-mvcc-serializable.md) / [InnoDB との比較](./postgres-mvcc-vs-innodb.md) / [ロック: ジョブキュー](../postgres-lock/postgres-lock-job-queue.md) / [インデックス: ページ分割と断片化](../db-index/db-index-page-split.md)

---

## 1. 膨張（bloat）とは

基礎編のとおり、UPDATE・DELETE のたびに古い版（デッドタプル）が残り、VACUUM がそれを「再利用可能な空き」に変えます。
膨張とは、**生きているデータの量に対して、テーブル・インデックスのファイルが不必要に大きい状態** です。

```
理想:  [生][生][生][空][生][生][空][生]   ← 空きは次の INSERT/UPDATE で再利用される
膨張:  [死][死][生][死][死][死][死][生][死][死]...（ファイルは 10 倍）
```

膨張すると、

- シーケンシャルスキャンが読むページ数が増える（同じ行数でも遅い）
- 共有バッファに乗る「生きた行」の割合が下がり、キャッシュヒット率が落ちる
- インデックスも膨らみ、インデックススキャンも遅くなる

ポイントは、**普通の VACUUM ではファイルは基本的に縮まない** ことです（末尾の空きページだけは切り詰められる）。一度膨らんだら、空きを再利用しながら使い続けるか、作り直すしかありません。

---

## 2. VACUUM の中で何が起きているか

```
① ヒープをスキャン: 各ページのデッドタプルを見つけ、その位置（TID）をメモリに貯める
   （ついでにページ内の整理 = pruning、ヒントビット、凍結、Visibility Map の更新）
② 各インデックスをスキャン: ①で集めた TID を指すエントリを削除
③ ヒープに戻り: ①の TID の行ポインタを「未使用」にする → 再利用可能に
④ テーブル末尾が空きページなら切り詰める（ACCESS EXCLUSIVE を一瞬取る）
```

②は **インデックスを丸ごと読む** ので、インデックスが多い・大きいテーブルでは VACUUM が長くなります。
①で TID を貯めるメモリは `maintenance_work_mem`（autovacuum では `autovacuum_work_mem`）で制限され、溢れると②③を **何周も** 繰り返します（PG17 で TID の格納形式が改善され、大幅に効率化されました）。

進捗はビューで見られます。

```sql
SELECT relid::regclass, phase, heap_blks_scanned, heap_blks_total, index_vacuum_count
FROM pg_stat_progress_vacuum;
```

`index_vacuum_count` が 2 以上なら、メモリ不足で②を複数回やっています。

---

## 3. 掃除できない原因: xmin ホライズン

VACUUM が消せるのは「**どのトランザクションからも見える可能性がなくなった版**」だけです。その境界線を **xmin ホライズン** と呼びます。

```
xmin ホライズン = 今生きているすべての「見る人」が持つ最も古いスナップショット
  → これより新しく死んだ版は、まだ誰かに見えるかもしれないので消せない
```

ホライズンを古いまま止めてしまう犯人は4種類です。

| 犯人 | 確認方法 |
|---|---|
| 長いトランザクション / `idle in transaction` | `pg_stat_activity.backend_xmin` |
| 放置されたレプリケーションスロット | `pg_replication_slots.xmin` / `catalog_xmin` |
| レプリカの `hot_standby_feedback = on` + レプリカ上の長いクエリ | `pg_stat_replication.backend_xmin` |
| 放置された準備済みトランザクション（2PC） | `pg_prepared_xacts` |

```sql
-- 4種類まとめて「何がホライズンを止めているか」
SELECT 'session' AS kind, pid::text AS who, age(backend_xmin) AS xmin_age
  FROM pg_stat_activity WHERE backend_xmin IS NOT NULL
UNION ALL
SELECT 'slot', slot_name, age(coalesce(xmin, catalog_xmin))
  FROM pg_replication_slots WHERE coalesce(xmin, catalog_xmin) IS NOT NULL
UNION ALL
SELECT 'replica', application_name, age(backend_xmin)
  FROM pg_stat_replication WHERE backend_xmin IS NOT NULL
UNION ALL
SELECT 'prepared', gid, age(transaction)
  FROM pg_prepared_xacts
ORDER BY xmin_age DESC;
```

特に見落としやすいのが **レプリケーションスロット** です。CDC ツール（Debezium など）を止めたままスロットだけ残すと、ホライズンが止まるうえに WAL も消せず、ディスクまで埋まります。

### 1つの長いトランザクションの影響範囲

ホライズンは **テーブルごとではなく、データベース全体で共通** です（物理レプリケーションスロットやレプリカの feedback は、クラスタ内の全データベースに効きます）。分析用のテーブルを読む1時間のクエリが、**まったく関係ない高頻度更新テーブル（キュー、セッション、カウンタなど）の掃除を1時間止めます**。

```
10:00  分析クエリ開始（reports テーブルを読むだけ）
10:00〜11:00  jobs テーブルで 100万回 UPDATE → 100万個のデッドタプルが消せない
              → jobs の検索がどんどん遅くなる
11:00  分析クエリ終了 → ようやく VACUUM が掃除できる（でもファイルは膨らんだまま）
```

対策:

```sql
ALTER SYSTEM SET idle_in_transaction_session_timeout = '5min';
-- 分析は別のレプリカで（ただし hot_standby_feedback に注意）
```

PG17 以降には `transaction_timeout` もあり、トランザクション全体の時間に上限を設けられます。

---

## 4. autovacuum はいつ動くか

autovacuum は、テーブルごとに次の条件を満たすと VACUUM します。

```
デッドタプル数 > autovacuum_vacuum_threshold + autovacuum_vacuum_scale_factor × テーブルの行数
                 （デフォルト 50）              （デフォルト 0.2 = 20%）
```

**大きいテーブルほど起動が遅れる** のが問題です。

| テーブルの行数 | VACUUM が起動するデッドタプル数 |
|---|---|
| 1万行 | 2,050 |
| 100万行 | 約20万 |
| 10億行 | **約2億** |

10億行のテーブルでは、2億個のゴミが溜まるまで掃除されません（PG18 では上限 `autovacuum_vacuum_max_threshold`（デフォルト1億）が追加されました）。

INSERT だけのテーブルは、PG13 以降は挿入件数でも起動します（`autovacuum_vacuum_insert_threshold` / `..._insert_scale_factor`）。これがないと Visibility Map が更新されず、Index-Only Scan が効かない（→ [カバリングインデックス](../db-index/db-index-covering.md)）、凍結がまとめて来る、といった問題がありました。

### 起動しても遅い: コスト制限

autovacuum はサービスへの影響を抑えるため、**一定量の I/O をしたら休む** ようになっています。

| パラメータ | デフォルト | 意味 |
|---|---|---|
| `autovacuum_vacuum_cost_limit` | -1（= `vacuum_cost_limit` の 200） | これだけ「コスト」を使ったら休む |
| `autovacuum_vacuum_cost_delay` | 2ms（PG12+。以前は 20ms） | 休む時間 |
| `autovacuum_max_workers` | 3 | 同時に動くワーカー数 |

注意点は、**cost_limit は全ワーカーで分け合う** ことです。ワーカーを増やしただけでは1つあたりが遅くなり、全体の速度は変わりません。SSD 時代のサーバーでは、cost_limit を 1000〜数千に上げるのが一般的です。

### テーブル単位のチューニング

全体設定を変えるより、**更新が激しいテーブルだけ** 積極的にするのが安全です。

```sql
ALTER TABLE jobs SET (
  autovacuum_vacuum_scale_factor = 0.0,
  autovacuum_vacuum_threshold    = 5000,   -- 5000 件死んだら即掃除
  autovacuum_vacuum_cost_delay   = 0       -- 休まない
);

ALTER TABLE events SET (
  autovacuum_vacuum_scale_factor = 0.01    -- 巨大テーブルは 1% で起動
);
```

---

## 5. autovacuum とロックの関係

autovacuum は `SHARE UPDATE EXCLUSIVE` を取ります（通常の読み書きとは衝突しない）。

- 誰かが衝突するロック（`ALTER TABLE` など）を要求すると、**通常の autovacuum は自分から中断して譲ります**
- ただし **wraparound 防止のための autovacuum（`to prevent wraparound`）は譲りません**。このとき DDL は autovacuum の終了を待ち、[待ち行列の罠](../postgres-lock/postgres-lock-basics.md) でその後ろの SELECT まで止まります

```sql
SELECT pid, query FROM pg_stat_activity
WHERE backend_type = 'autovacuum worker';
-- query に "(to prevent wraparound)" と付いていたら、それは止まらない
```

- §2 の④（末尾の切り詰め）は一瞬 `ACCESS EXCLUSIVE` を取ります。レプリカではこれがクエリのキャンセルを引き起こすことがあり、`ALTER TABLE ... SET (vacuum_truncate = false)` で無効化できます

---

## 6. 凍結と wraparound を詳しく

基礎編 §8 の凍結について、関係するしきい値を整理します。

| パラメータ | デフォルト | 意味 |
|---|---|---|
| `vacuum_freeze_min_age` | 5000万 | これより古い XID の行は、VACUUM のついでに凍結する |
| `vacuum_freeze_table_age` | 1.5億 | テーブルの最古未凍結 XID がこれを超えたら、**全ページを見る積極的 VACUUM** をする |
| `autovacuum_freeze_max_age` | 2億 | これを超えたら、autovacuum が無効でも **強制的に wraparound 防止 VACUUM** を起動 |
| `vacuum_failsafe_age`（PG14+） | 16億 | ここまで来たら、コスト制限を無視・インデックス掃除を省略して凍結を最優先 |
| （書き込み停止） | 約21億手前 | 残りが少なくなると警告、さらに迫ると新規 XID の発行を拒否 |

Visibility Map には「このページは全部凍結済み（all-frozen）」のビットがあり、積極的 VACUUM でもそのページは読み飛ばせます（PG9.6+）。ほとんど更新されない巨大テーブルでも、一度凍結が済めば2回目以降は軽くなります。

MultiXact（→ [外部キー](../postgres-lock/postgres-lock-foreign-key.md) §6）にも同じ仕組みがあり、`autovacuum_multixact_freeze_max_age`（デフォルト4億）を超えると wraparound 防止 VACUUM が走ります。

```sql
-- テーブルごとの「凍結までの距離」
SELECT c.oid::regclass, age(c.relfrozenxid) AS xid_age, mxid_age(c.relminmxid) AS mxid_age
FROM pg_class c WHERE c.relkind IN ('r', 'm', 't')
ORDER BY 2 DESC LIMIT 10;
```

---

## 7. 膨張の測り方と直し方

### 測る

```sql
-- ざっくり: デッドタプル数と最後の VACUUM
SELECT relname, n_live_tup, n_dead_tup, last_autovacuum, autovacuum_count
FROM pg_stat_user_tables ORDER BY n_dead_tup DESC LIMIT 10;

-- 正確に（全ページを読むので重い）
CREATE EXTENSION IF NOT EXISTS pgstattuple;
SELECT * FROM pgstattuple('jobs');           -- dead_tuple_percent, free_percent
SELECT * FROM pgstatindex('jobs_pkey');      -- avg_leaf_density（低いほど膨張）
```

### 直す

| 方法 | ロック | 備考 |
|---|---|---|
| `VACUUM FULL` | ACCESS EXCLUSIVE（ずっと） | 確実だが本番では止まる。2倍のディスク容量が必要 |
| `CLUSTER` | ACCESS EXCLUSIVE（ずっと） | インデックス順に並べ直す。同上 |
| **pg_repack**（拡張） | 開始と終了に一瞬だけ強いロック | 裏で新テーブルを作り、トリガーで差分を追いかけて入れ替える。定番 |
| `REINDEX INDEX CONCURRENTLY`（PG12+） | 読み書きは止めない | インデックスだけ膨張しているならこれで十分 |

インデックスの膨張は、PG13 の **重複排除（deduplication）**、PG14 の **ボトムアップ削除**（同じ行の古い版のエントリをページ分割前に掃除する）で大きく改善されています。古いバージョンからアップグレードしただけで、インデックスサイズが大きく減ることもあります。

---

## 8. チェックリスト

1. **長いトランザクションを作らない**（`idle_in_transaction_session_timeout`、`transaction_timeout`）
2. **使っていないレプリケーションスロットを消す**
3. 更新の多いテーブルは **テーブル単位で autovacuum を積極的に**
4. **`autovacuum_vacuum_cost_limit` をハードウェアに合わせて上げる**
5. `maintenance_work_mem` / `autovacuum_work_mem` を十分に（インデックス掃除を1周で終わらせる）
6. `age(datfrozenxid)` を監視する（2億を大きく超えて増え続けていたら異常）
7. 膨張してしまったら pg_repack / REINDEX CONCURRENTLY

---

## 9. まとめ

- 膨張 = 死んだ版の掃除が追いつかず、ファイルが大きいままの状態。**普通の VACUUM では縮まない**
- 掃除を止める犯人は **xmin ホライズン**: 長いトランザクション、放置スロット、レプリカの feedback、放置された 2PC。しかも **関係ないテーブルの掃除まで止める**
- autovacuum は **大きなテーブルほど起動が遅く**、**コスト制限で遅い**。テーブル単位で調整する
- wraparound 防止 VACUUM は **ロックを譲らない**。DDL と組み合わさると全停止の引き金になる
- 直すときは VACUUM FULL ではなく pg_repack / REINDEX CONCURRENTLY

---

## 参考

- PostgreSQL公式ドキュメント「24.1. Routine Vacuuming」 https://www.postgresql.org/docs/current/routine-vacuuming.html
- PostgreSQL公式ドキュメント「19.10. Automatic Vacuuming」 https://www.postgresql.org/docs/current/runtime-config-autovacuum.html
- PostgreSQL公式ドキュメント「pgstattuple」 https://www.postgresql.org/docs/current/pgstattuple.html
- pg_repack https://reorg.github.io/pg_repack/
