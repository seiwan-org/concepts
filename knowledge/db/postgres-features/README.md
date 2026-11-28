---
authors: [Se4ki6]
created: 2026-11-28
updated: 2026-11-28
---

# POSTOGRESのすごい機能

PostgreSQLは、アプリケーション側で実装しがちな整合性制御・検索・非同期処理などをDB側でも実現できる高機能なRDBである。システム設計では、外部サービスを追加する前にDB単体で要件を満たせるか検討する価値がある。



## 機能一覧

| 機能 | できること |
| --- | --- |
| Exclusion Constraint | 時間帯などの重複を禁止 |
| Range型 | 数値・日時の範囲を保持 |
| MVCC | スナップショットによる同時実行制御 |
| 行ロック / Advisory Lock | 行・論理キーの排他制御 |
| UPSERT | INSERTとUPDATEの原子的な切り替え |
| JSONB | JSONの格納・検索 |
| B-Tree / GIN / GiST / BRIN等 | データ特性に応じた検索高速化 |
| Partial Index | 条件付きインデックス |
| SKIP LOCKED | 並列ジョブ取得 |
| LISTEN / NOTIFY | DB経由のイベント通知 |
| 論理レプリケーション | データ変更の連携 |
| Row Level Security | 行単位のアクセス制御 |
| Materialized View | 集計結果の物理保存 |
| 全文検索 | 文書検索・ランキング |
| Extension | ベクトル検索・地理空間検索など |

## 1. Exclusion Constraint（排他制約）

会議室予約で、同一会議室の時間帯重複をDB制約として禁止できる。事前SELECTだけでは同時INSERTによる競合を防げないが、排他制約ならDBが競合する書き込みを拒否する。

```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE TABLE reservations (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    room_id INT NOT NULL,
    during TSTZRANGE NOT NULL,
    CHECK (NOT isempty(during)),
    EXCLUDE USING GIST (
        room_id WITH =,
        during WITH &&
    )
);
```

> `btree_gist` を有効にし、会議室IDと予約時間帯を持つテーブルを作成する。空の時間帯を禁止し、同じ `room_id` で `during` が重なる予約を排他制約で拒否する。

[埋め込み図（元のNotionページ）](https://app.notion.com/p/4262df8641d28036ab0ae895ef76e4d7)

同じ会議室への重複予約はエラー（SQLSTATE 23P01）となる。APIでは409 Conflictなどに変換する。終了を含まない半開区間 \[start, end) を使えば、隣接する予約は許可できる。二重予約防止のためだけのRedis分散ロックは不要になる。

## 2. Range型（範囲型）

| 型 | 用途 |
| --- | --- |
| int4range | 整数 |
| numrange | 数値 |
| daterange | 日付 |
| tsrange | タイムゾーンなしの日時 |
| tstzrange | タイムゾーン付き日時 |

[埋め込み図（元のNotionページ）](https://app.notion.com/p/4262df8641d28036ab0ae895ef76e4d7)

演算子：`&&` は重複、`@>` は包含、`-\|-` は隣接、`<<` は完全に左側。

```sql
SELECT *
FROM reservations
WHERE during && tstzrange(
    '2026-12-01 00:00+09',
    '2026-12-08 00:00+09',
    '[)'
);
```

> 2026年12月1日0時から12月8日0時まで（日本時間）の範囲と重なる予約を取得する。`[)` は開始を含み、終了を含まない範囲を表す。

検索対象期間を完全に包含する予約も取得できる。GiSTによる高速化も可能。開始・終了の2カラムだけで検索する場合は start \< 検索終了 AND end > 検索開始 が半開区間の重複条件。

> (メモ：GIST)
>**GiST（ジスト）**は、PostgreSQL のインデックス方式の一つで、正式には Generalized Search Tree（汎用検索木）といいます。
>今回の予約テーブルでは、`during` 列に時間帯が入っています。この列に GiST インデックスを作ると、指定した期間と重なる予約を探す && 演算子の検索を高速化できる場合があります。
>```sql
>CREATE INDEX idx_reservations_during
>ON reservations USING GIST (during);
>```

## 3. FOR UPDATE SKIP LOCKED

他Workerがロック中のレコードを待たず、次の未処理タスクを取得する。

```sql
BEGIN;
SELECT *
FROM tasks
WHERE status = 'pending'
ORDER BY id
LIMIT 1
FOR UPDATE SKIP LOCKED;
-- 同一トランザクション内で取得行を処理中に更新
COMMIT;
```

> トランザクションを開始し、未処理タスクをID順に探して、ロックされていない1件を取得・ロックする。取得後、同じトランザクション内で状態を更新してからコミットする想定である。この例では更新文自体は省略されている。

> （メモ：FOR UPDATE SKIP LOCKED）
>
> Worker A が先に `id = 1` のタスクを取得すると、その行をロックする。
>
> | 時点 | Worker A | Worker B |
> | --- | --- | --- |
> | ① | タスク1を取得してロック | |
> | ② | タスク1を処理中に変更 | ロック中のタスク1を飛ばし、タスク2を取得してロック |
> | ③ | コミットしてロックを解放 | タスク2を処理中に変更してコミット |
>
> `SKIP LOCKED` があるため、Worker B はタスク1のロック解除を待たずに、次のタスクを探せる。

[埋め込み図（元のNotionページ）](https://app.notion.com/p/4262df8641d28036ab0ae895ef76e4d7)

メール配信、バッチ処理、ジョブキュー、Transactional Outboxに利用可能。厳密FIFO、再試行、タイムアウト、障害復旧は別途設計する。外部キューの完全な代替ではない。

## 4. Advisory Lock

存在する行ではなく、任意の論理キーをロックできる。

```sql
BEGIN;
SELECT pg_advisory_xact_lock(100);
-- 会議室100などの排他制御対象を操作
COMMIT;
```

> 論理キー `100` に対するトランザクション単位の排他ロックを取得する。同じキーを使う処理はロックの解放を待ち、ロックはコミット時に自動的に解放される。

> （メモ：Advisory Lock のユースケース）
>
> Advisory Lock は、アプリケーションが決めたキーにロックをかけ、同じ対象に対する一連の処理を順番に実行するための仕組み。例えば、ユーザー42の月次請求書を作成する処理が同時に2回実行される場合に利用できる。請求書がまだ存在しない段階では、その行を `FOR UPDATE` でロックすることはできない。
>
> | 時点 | 処理 A | 処理 B |
> | --- | --- | --- |
> | ① | キー `42` のロックを取得 | |
> | ② | 請求書の存在を確認し、作成する | 同じキーのロックが解放されるまで待つ |
> | ③ | コミットしてロックを解放 | ロックを取得する |
> | ④ | | 請求書を確認し、作成済みなので終了する |
>
> 例えば次のように、ロックの取得から確認・作成までを同じトランザクション内で行う。
>
> ```sql
> BEGIN;
> SELECT pg_advisory_xact_lock(42);
> -- ユーザー42の請求書を確認し、必要なら作成する
> COMMIT;
> ```
>
> `42` はアプリケーションが決めた論理キーであり、PostgreSQL が自動的にユーザーIDと認識するわけではない。同じキーを取得しようとする別のトランザクションは解放を待ち、`COMMIT` または `ROLLBACK` でロックは自動的に解放される。別のキーを使う処理は、このロックを待たずに進められる。
>
> `FOR UPDATE` は既存の行をロックするのに対し、Advisory Lock は行がまだ存在しない場合を含め、任意の論理キーを使える。ただし、関係する処理が同じキーでロックを取得する約束を守る必要があり、ロックを取らずに直接更新する処理は防げない。請求書の重複防止には、可能ならユーザーと対象月の `UNIQUE` 制約も設ける。

| 方式 | 対象 |
| --- | --- |
| 行ロック | 既存の行 |
| テーブルロック | テーブル |
| Advisory Lock | 任意の論理キー |

同じロック規約を守る処理同士でのみ有効。直接更新を強制的に禁止するものではない。

## 5. インデックス方式

[埋め込み図（元のNotionページ）](https://app.notion.com/p/4262df8641d28036ab0ae895ef76e4d7)

| 方式 | 用途 |
| --- | --- |
| B-Tree | 等価、範囲、ソート、Keyset Pagination |
| GIN (Generalized Inverted Index) | JSONB、配列、全文検索 |
| GiST (Generalized Search Tree) | 範囲、地理空間、近傍検索 |
| BRIN (Block Range Index) | 物理配置と相関の高い巨大ログ・時系列 |
| SP-GiST | 空間分割、プレフィックス検索 |
| Hash | 等価検索 |

実際の選択は演算子クラス、データ分布、更新頻度、実行計画で判断する。EXPLAIN (ANALYZE, BUFFERS) で確認する。

## 6. Partial Index（部分インデックス）

```sql
CREATE INDEX idx_pending_tasks
ON tasks (created_at)
WHERE status = 'pending';
```

> `tasks` のうち、状態が `pending` の行だけを対象に、`created_at` のインデックスを作成する。未処理タスクを作成日時で検索・並べ替える際に利用できる。

[埋め込み図（元のNotionページ）](https://app.notion.com/p/4262df8641d28036ab0ae895ef76e4d7)

未処理が100万件中1万件なら、インデックス対象行は約1%。実サイズ・性能はデータによる。検索条件がインデックスの述語を満たすとプランナーが判断できる必要がある。

```sql
CREATE UNIQUE INDEX idx_active_session
ON sessions (user_id)
WHERE is_active = true;
```

> 有効なセッションだけを対象に `user_id` の一意インデックスを作成し、同じユーザーが有効なセッションを複数持つことを防ぐ。

1ユーザーに有効セッション1件という制約にも使える。

## 7. JSONB

柔軟なJSON属性を保持しつつRDBのトランザクションを活用できる。

```sql
CREATE TABLE customers (
    id BIGINT PRIMARY KEY,
    name TEXT,
    attributes JSONB
);
SELECT * FROM customers
WHERE attributes @> '{"membership":"gold"}';
CREATE INDEX idx_attributes
ON customers USING GIN (attributes);
```

> JSONB列 `attributes` を持つ顧客テーブルを作成し、`membership` が `gold` の顧客を検索する。続いて `attributes` にGINインデックスを作成し、JSONBの包含検索などを高速化できるようにする。

CRMのカスタム項目などに有効。ただし頻繁にJOIN・制約・更新する主要属性は通常のカラムも検討する。

> 

## 8. LISTEN / NOTIFY

```sql
-- 受信側（接続を維持する）
LISTEN reservation_created;
-- 送信側
NOTIFY reservation_created, '12345';
```

> 受信側が `reservation_created` チャンネルの通知を待ち受け、送信側が同じチャンネルへ文字列 `12345` を通知する。通常はそれぞれ別のDB接続で実行する。

[埋め込み図（元のNotionページ）](https://app.notion.com/p/4262df8641d28036ab0ae895ef76e4d7)

Pub/Sub型の通知。トリガーと組み合わせて更新を契機に通知できる。トランザクション内の通知はコミット後に配送される。切断中の通知は再配信されないため、永続キューが必要ならOutboxやSQSなどを利用する。

## 9. Row Level Security（RLS）

```sql
ALTER TABLE customers ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON customers
USING (
    tenant_id = current_setting('app.tenant_id')::int
);
```

> `customers` で行レベルセキュリティを有効にし、行の `tenant_id` が接続に設定された `app.tenant_id` と一致する場合にアクセスを許可するポリシーを作成する。`::int` は設定値を整数に変換する。

※ tenant\_id列を持つ別のマルチテナント向けスキーマを想定。

[埋め込み図（元のNotionページ）](https://app.notion.com/p/4262df8641d28036ab0ae895ef76e4d7)

適切なポリシーによって、アプリ側がテナント条件を忘れても他テナントの行へのアクセスを防げる。テナントIDは信頼できる経路で設定し、接続プール利用時の漏洩、所有者・BYPASSRLSロールによるバイパスを考慮する。

## 10. Materialized View（マテリアライズドビュー）

```sql
CREATE MATERIALIZED VIEW daily_sales AS
SELECT order_date, SUM(amount) AS total
FROM orders
GROUP BY order_date;

REFRESH MATERIALIZED VIEW daily_sales;
```

> `orders` を注文日ごとに集計し、売上合計を保存するマテリアライズドビュー `daily_sales` を作成する。`REFRESH` は集計を再実行して保存内容を更新する。

[埋め込み図（元のNotionページ）](https://app.notion.com/p/4262df8641d28036ab0ae895ef76e4d7)

集計結果を物理保存し、参照時の集計負荷を削減する。元データの更新が自動的に反映されるわけではない。鮮度・更新コスト・ロックを考慮する。

## 11. 拡張機能

| Extension | 用途 |
| --- | --- |
| pgvector | ベクトル・類似度検索 |
| PostGIS | 地理空間・距離・領域検索 |
| TimescaleDB | 時系列データ処理 |
| pg\_trgm | 曖昧検索・文字列類似度 |
| pg\_stat\_statements | SQL実行統計 |
| pg\_cron | DB内の定期ジョブ |
| btree\_gist | GiSTで一般的な型の比較 |
| pgaudit | 監査ログ |
| postgres\_fdw | 外部PostgreSQLのテーブル参照 |

農業ローバーの例ではPostGISで圃場領域や位置を扱い、TimescaleDBでセンサーデータを管理する構成を検討できる。マネージドDBでの対応状況はサービス・バージョンごとに確認する。

## 12. その他の重要機能

- MVCC：行のバージョンとスナップショットで読み書きの競合を抑える。更新同士の競合は残る。
- UPSERT：INSERT ... ON CONFLICT ... DO UPDATE で一意キー競合時の更新を原子的に実行。
- WAL / 論理レプリケーション：変更ログを利用した復旧・レプリケーション・CDC。
- 全文検索：tsvector / tsquery で検索・ランキング。日本語の分かち書きは別途検討。
- VACUUM / Autovacuum：不要な行バージョンの領域再利用やトランザクションID管理。

## 学習ロードマップ

| 優先順位 | 学習項目 | 設計力 |
| --- | --- | --- |
| 1 | MVCC・分離レベル | 同時実行制御 |
| 2 | Range・Exclusion Constraint | 整合性 |
| 3 | 行ロック・Advisory Lock | 排他制御 |
| 4 | B-Tree・GIN・GiST・BRIN | 検索性能 |
| 5 | SKIP LOCKED | 並列処理 |
| 6 | WAL・論理レプリケーション・CDC | 分散設計 |
| 7 | JSONB | データモデリング |
| 8 | LISTEN / NOTIFY | イベント駆動 |
| 9 | VACUUM・Autovacuum | DB内部・運用 |
| 10 | RLS | セキュリティ |

> DBの機能を知るとアーキテクチャの選択肢が増える。Redis、メッセージキュー、検索エンジンなどを最初から追加せず、要件・負荷・障害時の保証を整理し、PostgreSQL単体で満たせる範囲を検討する。

## 参考資料

- [PostgreSQL公式ドキュメント](https://www.postgresql.org/docs/current/)
- [Range Types](https://www.postgresql.org/docs/current/rangetypes.html)
- [Index Types](https://www.postgresql.org/docs/current/indexes-types.html)
- [Explicit Locking](https://www.postgresql.org/docs/current/explicit-locking.html)
- [Row Security Policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
