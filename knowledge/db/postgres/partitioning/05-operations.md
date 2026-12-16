# 運用: パーティションの追加・切り離しとロック

対象: [制約とインデックス](./04-constraints-indexes.md) まで読んだ人
ゴール: パーティションの追加・削除・切り離しを、本番を止めずに行う手順を選べるようになる。既存の大きなテーブルをパーティション化する方法を説明できるようになる

関連: [ロックの基礎](../postgres-lock/01-basics.md) / [オンラインDDL](../postgres-lock/02-online-ddl.md)

---

## 1. 操作ごとのロック

パーティションの付け外しは DDL なので、ロックを取ります。どのロックを **親に** 取るかが本番での安全性を決めます。

| 操作 | 親テーブルのロック | 対象パーティションのロック | 本番での扱い |
| --- | --- | --- | --- |
| `CREATE TABLE ... PARTITION OF` | `ACCESS EXCLUSIVE` | （新規） | 一瞬で終わるが、親への全アクセスと競合する。`lock_timeout` 必須 |
| `ALTER TABLE ... ATTACH PARTITION` | `SHARE UPDATE EXCLUSIVE` | `ACCESS EXCLUSIVE`（範囲の検証スキャン中も） | 親の読み書きは止めない。事前の CHECK 制約で検証スキャンを省く |
| `ALTER TABLE ... DETACH PARTITION` | `ACCESS EXCLUSIVE` | `ACCESS EXCLUSIVE` | 一瞬だが親を止める |
| `DETACH PARTITION ... CONCURRENTLY` | `SHARE UPDATE EXCLUSIVE` | `SHARE UPDATE EXCLUSIVE` → 最後に `ACCESS EXCLUSIVE` | 親の読み書きは止めない。トランザクションブロック内では使えない。デフォルトパーティションがあると使えない |
| `DROP TABLE パーティション` | `ACCESS EXCLUSIVE` | `ACCESS EXCLUSIVE` | 一瞬だが親を止める。先に DETACH CONCURRENTLY してから DROP すると安全 |

`ACCESS EXCLUSIVE` は SELECT とも競合する最も強いロックです。一瞬で終わる操作でも、長いトランザクションが親を使っていると **ロック待ちの列ができ、後ろの SELECT まで全部止まります**。この連鎖と `lock_timeout` の使い方は [オンラインDDL 2節](../postgres-lock/02-online-ddl.md) を参照。

## 2. 新しいパーティションを足す

### 2.1 先回りで作る

該当するパーティションが無い行はエラーになる（[02章](./02-basics.md)）ので、**使う前に作っておく** のが基本です。

```sql
SET lock_timeout = '3s';
CREATE TABLE orders_2026_12 PARTITION OF orders
    FOR VALUES FROM ('2026-12-01') TO ('2027-01-01');
```

- 数か月先まで作っておくと、ジョブが1回失敗しても間に合います。
- 作り忘れはそのまま INSERT 失敗＝障害になるので、「翌月のパーティションがあるか」を監視します。

### 2.2 ATTACH で取り込む（親を止めない）

`CREATE TABLE ... PARTITION OF` は親に `ACCESS EXCLUSIVE` を取ります。親を止めたくないなら、普通のテーブルとして作ってから `ATTACH` します。

```sql
-- 1. 親と同じ形の普通のテーブルを作る
CREATE TABLE orders_2027_01 (LIKE orders INCLUDING DEFAULTS INCLUDING CONSTRAINTS);

-- 2. 範囲と同じ CHECK 制約を付ける（ATTACH 時の検証スキャンを省くため）
ALTER TABLE orders_2027_01 ADD CONSTRAINT orders_2027_01_range
    CHECK (order_date >= DATE '2027-01-01' AND order_date < DATE '2027-02-01');

-- 3. 取り込む（親には SHARE UPDATE EXCLUSIVE だけ）
ALTER TABLE orders ATTACH PARTITION orders_2027_01
    FOR VALUES FROM ('2027-01-01') TO ('2027-02-01');

-- 4. 不要になった CHECK 制約を消す
ALTER TABLE orders_2027_01 DROP CONSTRAINT orders_2027_01_range;
```

- ATTACH は、取り込むテーブルの全行が範囲内かを **全件スキャンで検証** します。その間、そのテーブルは `ACCESS EXCLUSIVE` です。同じ条件の有効な CHECK 制約があれば、スキャンは省かれます。
- データが入っている大きなテーブルに CHECK 制約を付けるなら、`ADD CONSTRAINT ... NOT VALID` → `VALIDATE CONSTRAINT` の2段階にすると、検証中のロックを弱くできます。
- 親にインデックスがあれば、取り込むテーブルの同じ定義のインデックスがそのまま使われます。無ければ ATTACH 中に作られます（時間がかかる）。先に作っておきます。
- ATTACH はデータを先に入れて検証してから見せる使い方にも向いています（一括ロード → 検査 → ATTACH）。

## 3. 古いデータを捨てる

```sql
-- 親を止めずに切り離す
ALTER TABLE orders DETACH PARTITION orders_2023_11 CONCURRENTLY;

-- 必要ならバックアップ・集計・別ストレージへの退避
-- COPY orders_2023_11 TO ...;

-- 消す（もう親とは無関係なので、親のロックは要らない）
DROP TABLE orders_2023_11;
```

DETACH CONCURRENTLY の中身（公式ドキュメント）:

1. 1つ目のトランザクションで、親とパーティションに `SHARE UPDATE EXCLUSIVE` を取り、「切り離し中」の印を付けてコミットする
2. 親を使っている既存のトランザクションがすべて終わるのを待つ
3. 2つ目のトランザクションでパーティションに `ACCESS EXCLUSIVE` を取って切り離しを完了する

途中でキャンセルされた場合は `ALTER TABLE orders DETACH PARTITION orders_2023_11 FINALIZE;` で完了させます。「切り離し中」にできるのは1つの親につき同時に1パーティションだけです。

## 4. 自動化: pg_partman

毎月のパーティション作成と古いパーティションの削除を手で書く代わりに、拡張機能 **pg_partman** を使うのが定番です。

- 親テーブルと「月ごと」「先に何個作るか」「何か月残すか」を登録しておく
- 定期的なメンテナンス関数（バックグラウンドワーカーか `pg_cron` から呼ぶ）が、パーティションの作成・削除（または切り離し）をする
- AWS RDS / Aurora、Azure Database for PostgreSQL など主要なマネージドサービスで使える

自前で書く場合も、「先回りで作る」「保持期間を過ぎたものを DETACH → DROP」「失敗を監視」の3つを満たせば十分です。

参考: https://github.com/pgpartman/pg_partman

## 5. 既存の大きなテーブルをパーティション化する

普通のテーブルをその場でパーティション化することはできません。主な方法は3つです。

| 方法 | 手順 | 向いている場面 |
| --- | --- | --- |
| A. 古いテーブルを丸ごと1パーティションにする | 新しい親を作る → 既存テーブルに範囲の CHECK 制約を付ける（`NOT VALID` → `VALIDATE`）→ 親に ATTACH → 名前を入れ替える。以降の新しい月は新しいパーティションに入る | 止める時間を最小にしたい。古いデータは時間とともに捨てられる |
| B. 新しいパーティション化テーブルにコピー | 新しい親とパーティションを作る → バッチでコピー → 差分を追いつかせる（トリガーや論理レプリケーション）→ 名前を入れ替える | データ量が中程度。きれいに分け直したい |
| C. 論理レプリケーションで別の DB へ | パーティション化した新しい DB へ論理レプリケーション → 切り替え | メジャーバージョンアップと同時に行う、など |

方法 A の注意点:

- 既存テーブルの主キーは、新しい親の主キー（パーティションキーを含む）と同じ形でなければいけません。主キーが `order_id` だけなら、先に `(order_id, order_date)` へ作り替える必要があります。
- 名前の入れ替えは `ACCESS EXCLUSIVE` を取るので、`lock_timeout` 付きで短く行います。

どの方法でも、**アプリの SQL が新しい制約（ユニーク制約・ON CONFLICT の対象列・外部キー）で動くか** を先に確かめます。

## 6. パーティションの統合・分割

「月ごとのパーティションを年ごとにまとめたい」「大きくなったパーティションを分けたい」に当たる専用の SQL（`MERGE PARTITIONS` / `SPLIT PARTITION`）は、PG19 の時点でも ALTER TABLE にありません（PG17 で一度入ったが、リリース前に取り消された）。今は次の手順になります。

1. 新しい範囲のテーブルを作り、データをコピーする
2. 古いパーティションを DETACH する
3. 新しいテーブルを ATTACH する

## 7. 統計情報と VACUUM

- autovacuum は **各パーティションを** VACUUM・ANALYZE します。
- ただし **親（パーティション化テーブル）自体の統計は autovacuum が集めません**。親全体での統計が必要なクエリ（パーティションをまたぐ結合の見積もりなど）のために、定期的に `ANALYZE orders;` を流します。PG19 では `vacuumdb --analyze-only` を対象指定なしで実行したとき、パーティション化テーブルも ANALYZE するようになりました。
- 更新の無い古いパーティションは、一度凍結されれば autovacuum がほぼ触らなくなります。凍結の仕組みは [VACUUMと膨張 6節](../postgres-mvcc/02-vacuum-bloat.md) を参照。

## 8. まとめ

- `CREATE TABLE ... PARTITION OF`・`DETACH`・`DROP` は親に `ACCESS EXCLUSIVE`。`ATTACH` と `DETACH CONCURRENTLY` は親を止めない
- 新しいパーティションは先回りで作り、作り忘れを監視する。ATTACH の前に CHECK 制約で検証スキャンを省く
- 古いデータは `DETACH CONCURRENTLY` → `DROP`
- 自動化は pg_partman が定番
- 既存テーブルの移行は「丸ごと1パーティションにして ATTACH」が止める時間を最小にできる
- 親の統計は autovacuum が集めないので、定期的に ANALYZE する

## 参考

- PostgreSQL 文書 5.13.2.2 Partition Maintenance: https://www.postgresql.org/docs/current/ddl-partitioning.html
- ALTER TABLE（ATTACH / DETACH PARTITION）: https://www.postgresql.org/docs/current/sql-altertable.html
- PostgreSQL 19 リリースノート: https://www.postgresql.org/docs/19/release-19.html
- pg_partman: https://github.com/pgpartman/pg_partman
