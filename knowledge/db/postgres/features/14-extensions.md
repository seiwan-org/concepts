# 拡張機能（Extension）― PostgreSQL に機能を足す

対象: ベクトル検索・地理空間・時系列・定期ジョブなどを PostgreSQL で扱いたい開発者
ゴール: Extension の導入・管理の方法と代表的な Extension の使い方を知り、外部サービスを足す前の候補にできる

## 1. Extension とは

型・関数・演算子・インデックス方式などをまとめて追加するパッケージ。

```sql
SELECT name, default_version, installed_version
FROM pg_available_extensions ORDER BY name;   -- 使える Extension

CREATE EXTENSION IF NOT EXISTS pg_trgm;        -- 有効化（DB ごと）
ALTER EXTENSION pg_trgm UPDATE;                -- バージョンアップ
DROP EXTENSION pg_trgm;                        -- 削除
```

psql では `\dx` で、有効になっている Extension を一覧できる。

| 種類 | 例 | 導入 |
| --- | --- | --- |
| contrib（本体に同梱） | pg_trgm・btree_gist・pg_stat_statements・postgres_fdw | パッケージがあれば `CREATE EXTENSION` だけ |
| 外部の Extension | pgvector・PostGIS・TimescaleDB・pg_cron | サーバーへのインストールが必要 |
| 事前ロードが必要 | pg_stat_statements・pg_cron・TimescaleDB・pgaudit | `shared_preload_libraries` に追加して再起動 |

## 2. 一覧

| Extension | 用途 | 代わりになる外部サービス |
| --- | --- | --- |
| pgvector | ベクトルの類似度検索 | ベクトル DB |
| PostGIS | 地理空間（距離・領域・経路） | 地理空間専用の DB |
| TimescaleDB | 時系列（自動パーティション・圧縮・集計） | 時系列 DB |
| pg\_trgm | 文字列の類似度・部分一致の高速化 | 検索エンジン（簡易な用途） |
| pg\_stat\_statements | SQL ごとの実行統計 | APM の DB 監視 |
| pg\_cron | DB の中の定期ジョブ | cron・スケジューラ |
| btree\_gist | GiST で `=` などを使う（排他制約で必要） | ― |
| pgaudit | 監査ログ | ― |
| postgres\_fdw | 別の PostgreSQL のテーブルを参照する | ETL |

## 3. pgvector ― ベクトル検索

```sql
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE documents (
    id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    content   TEXT,
    embedding vector(1536)
);

CREATE INDEX ON documents USING hnsw (embedding vector_cosine_ops);

SELECT id, content
FROM documents
ORDER BY embedding <=> :query_embedding
LIMIT 5;
```

| 演算子 | 距離 |
| --- | --- |
| `<->` | ユークリッド距離（L2） |
| `<=>` | コサイン距離 |
| `<#>` | 内積の負値 |

- インデックスは HNSW（検索が速く精度が高い。作成は重い）と IVFFlat（作成が速い。データを入れてから作る）がある。どちらも近似検索で、正確な上位 k 件とは限らない。
- 業務データと同じテーブルに置けるので、`WHERE tenant_id = ...` で絞ってからの類似検索や、トランザクションでの整合を取りやすい。
- 仕組みは [index の 07](../../fundamentals/index/08-vector.md) を参照。

## 4. PostGIS ― 地理空間

```sql
CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE shops (
    id       BIGINT PRIMARY KEY,
    name     TEXT,
    location geography(Point, 4326)
);
CREATE INDEX ON shops USING GIST (location);

-- 現在地から 500m 以内の店
SELECT name FROM shops
WHERE ST_DWithin(location, ST_MakePoint(139.767, 35.681)::geography, 500);
```

- `geometry` は平面上の計算（速い）、`geography` は地球の球面上の計算（メートル単位で正確）。
- `ST_Contains`（領域に含まれるか）、`ST_Intersects`（交わるか）、`ST_Distance`（距離）など数百の関数がある。

## 5. pg_stat_statements ― 遅い SQL を見つける

```sql
SELECT calls,
       round(total_exec_time) AS total_ms,
       round(mean_exec_time, 1) AS mean_ms,
       left(query, 80) AS query
FROM pg_stat_statements
ORDER BY total_exec_time DESC
LIMIT 10;
```

- 値だけが違う SQL を1つにまとめて集計する。
- 合計時間が大きいもの（回数 × 平均）から直すのが効率的。
- まず入れておくべき Extension の筆頭。

## 6. pg_cron ― 定期ジョブ

```sql
SELECT cron.schedule('purge-old-logs', '0 3 * * *',
    $$DELETE FROM logs WHERE created_at < now() - interval '90 days'$$);

SELECT * FROM cron.job;                         -- 登録済みのジョブ
SELECT * FROM cron.job_run_details ORDER BY start_time DESC LIMIT 10;   -- 実行履歴
```

[Materialized View](./13-materialized-view.md) の REFRESH、古いデータの削除、パーティションの作成（[postgres/partitioning](../partitioning/README.md)）などに使う。

## 7. postgres_fdw ― 別の DB のテーブルを読む

```sql
CREATE EXTENSION IF NOT EXISTS postgres_fdw;
CREATE SERVER legacy FOREIGN DATA WRAPPER postgres_fdw
    OPTIONS (host 'legacy.example', dbname 'app');
CREATE USER MAPPING FOR CURRENT_USER SERVER legacy
    OPTIONS (user 'reader', password '...');
IMPORT FOREIGN SCHEMA public LIMIT TO (customers)
    FROM SERVER legacy INTO legacy_schema;

SELECT * FROM legacy_schema.customers WHERE id = 1;
```

WHERE 句などは可能な限り相手側で実行される。それでも、大きな表同士の JOIN は遅くなりやすい。移行期間中の参照や、少量のデータの突き合わせに向く。

## 8. 構成例: 農業ローバー

| データ | Extension | 使い方 |
| --- | --- | --- |
| 圃場の領域・ローバーの位置 | PostGIS | 「ローバーが圃場の外に出たか」を `ST_Contains` で判定 |
| センサーの計測値（毎秒） | TimescaleDB | 時間で自動パーティション、古いデータを圧縮、1時間平均を連続集計 |
| 定期処理 | pg_cron | 古い生データの削除・日次レポートの作成 |

## 9. マネージド DB で使うときの注意

- 使える Extension とバージョンはサービスごとに違う。例えば Amazon RDS / Aurora では TimescaleDB を使えない。採用前に公式の対応一覧を確かめる。
- `shared_preload_libraries` の変更はパラメータグループなどで行い、再起動が必要。
- Extension のバージョンアップは、DB のメジャーバージョンアップと合わせて計画する。
- TimescaleDB の一部機能など、ライセンスが PostgreSQL と異なるものがある。

## 参考

- [Additional Supplied Modules (contrib)](https://www.postgresql.org/docs/current/contrib.html)
- [CREATE EXTENSION](https://www.postgresql.org/docs/current/sql-createextension.html)
- [pgvector](https://github.com/pgvector/pgvector)
- [PostGIS](https://postgis.net/documentation/)
