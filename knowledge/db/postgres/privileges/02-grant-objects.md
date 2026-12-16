# オブジェクト権限と GRANT ― テーブルに届くまでの3つの関門

対象: アプリ開発者〜DB 運用の初心者
ゴール: 「テーブルに `GRANT SELECT` したのに読めない」理由を説明でき、新しく作られるテーブルにも権限が付くように設定できるようになる

---

## 1. テーブルを読むまでの3つの関門

ロール `app_ro` が `app.orders` を `SELECT` するには、3つの層の権限がすべて要ります。

```mermaid
flowchart LR
    %% 接続からテーブルまで、外側から順に権限を確かめる
    conn["接続"] -->|"DATABASE の CONNECT"| db["データベース"]
    db -->|"SCHEMA の USAGE"| sch["スキーマ app"]
    sch -->|"TABLE の SELECT"| tbl["テーブル app.orders"]
```

```sql
GRANT CONNECT ON DATABASE shop   TO app_ro;
GRANT USAGE   ON SCHEMA   app    TO app_ro;
GRANT SELECT  ON TABLE    app.orders TO app_ro;
```

よくある詰まりは、テーブルには `GRANT` したのにスキーマの `USAGE` を忘れて `permission denied for schema app` になるパターンです。スキーマの `USAGE` は「中のオブジェクトを名前で引ける」権限で、これがないとテーブル権限まで辿り着けません。

（接続そのものは、権限より前に `pg_hba.conf` の設定でも制限されます。）

---

## 2. 権限の種類

主な権限と、`\dp` などで表示される略号です。出典: <https://www.postgresql.org/docs/current/ddl-priv.html>

| 権限 | 略号 | 付けられる対象 |
| --- | --- | --- |
| `SELECT` | `r` | テーブル（ビュー等を含む）・列・シーケンス・ラージオブジェクト |
| `INSERT` | `a` | テーブル・列 |
| `UPDATE` | `w` | テーブル・列・シーケンス・ラージオブジェクト |
| `DELETE` | `d` | テーブル |
| `TRUNCATE` | `D` | テーブル |
| `REFERENCES` | `x` | テーブル・列（外部キーを張る） |
| `TRIGGER` | `t` | テーブル |
| `MAINTAIN` | `m` | テーブル（`VACUUM`・`ANALYZE`・`REINDEX` など。PG17〜） |
| `CREATE` | `C` | データベース（スキーマを作る）・スキーマ（中にオブジェクトを作る）・テーブルスペース |
| `CONNECT` | `c` | データベース |
| `TEMPORARY` | `T` | データベース（一時テーブルを作る） |
| `EXECUTE` | `X` | 関数・プロシージャ |
| `USAGE` | `U` | スキーマ・シーケンス・型・ドメイン・言語・外部データラッパー等 |
| `SET` / `ALTER SYSTEM` | `s` / `A` | 設定パラメータ（PG15〜） |

列単位でも付けられます。

```sql
GRANT SELECT (id, status) ON app.users TO support;  -- email などは見せない
```

`UPDATE ... WHERE` や `DELETE ... WHERE` は条件を評価するために対象列の `SELECT` も必要になる点に注意します。

### 付ける・外す

```sql
GRANT  SELECT, INSERT ON ALL TABLES IN SCHEMA app TO app_rw;   -- 今ある全テーブル
REVOKE INSERT         ON app.orders FROM app_rw;
GRANT  SELECT ON app.orders TO lead WITH GRANT OPTION;         -- lead は他人に SELECT を配れる
```

`ON ALL TABLES IN SCHEMA` は **実行した時点で存在するテーブルだけ** が対象です。あとで作られたテーブルには付きません（→ 5 節）。

---

## 3. PUBLIC ― 全員が最初から持っている権限

`PUBLIC` は「すべてのロール（今後作られるものも含む）」を表す特別な指定です。いくつかのオブジェクトは、作られた時点で `PUBLIC` に権限が付きます。

| オブジェクト | PUBLIC に最初から付く権限 |
| --- | --- |
| データベース | `CONNECT`・`TEMPORARY` |
| 関数・プロシージャ | `EXECUTE` |
| 言語・型・ドメイン | `USAGE` |
| テーブル・スキーマ・シーケンスなど | なし |

つまり **何もしなくても、どのロールもどのデータベースにも接続でき、どの関数も呼べます**。テーブルは読めないので普通は害がありませんが、「このDBには特定のロールしか入れたくない」なら明示的に外します。

```sql
REVOKE CONNECT, TEMPORARY ON DATABASE shop FROM PUBLIC;
REVOKE EXECUTE ON FUNCTION app.reset_all() FROM PUBLIC;
```

### public スキーマの変更（PG15）

PG14 までは `public` スキーマに `PUBLIC` の `CREATE` 権限が付いていて、**誰でも public にテーブルや関数を作れました**。これは `search_path` を悪用した攻撃（他人が使う関数名と同じ名前の関数を先に置く）の入口になっていました。

PG15 からは、新しく作るデータベースで `public` スキーマの `CREATE` が `PUBLIC` から外され、所有者が `pg_database_owner`（そのDBの所有者）になりました。古いバージョンからアップグレードしたDBには **昔の設定が残る** ので、次を流しておくと安全です。

```sql
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
```

---

## 4. 所有者 ― GRANT の外側にいる人

オブジェクトを作ったロールが、その **所有者（owner）** になります。所有者は特別で、

- そのオブジェクトの権限をすべて暗黙に持つ（自分から `REVOKE` しても、いつでも自分に `GRANT` し直せる）
- `DROP`・`ALTER`（列追加・名前変更など）は **所有者だけ** ができる。`GRANT` では渡せない
- 他人に `GRANT` / `REVOKE` できる

「アプリから `ALTER TABLE` したい」ときに `GRANT` では解決できないのはこのためです。所有者ロールに `SET ROLE` するか、所有者ロールのメンバーになる必要があります（[03](./03-membership-admin.md)）。

所有者を変えるのは `ALTER TABLE ... OWNER TO`。ロールをまとめて片付けるのは `REASSIGN OWNED` / `DROP OWNED` です（[05](./05-design-practice.md)）。

---

## 5. ALTER DEFAULT PRIVILEGES ― これから作られるオブジェクトの権限

`GRANT ... ON ALL TABLES IN SCHEMA` は今あるテーブルにしか効きません。マイグレーションで後からテーブルが増えるたびに `GRANT` し直すのは漏れの元なので、**作られた瞬間に付く権限** を先に登録しておきます。

```sql
-- 「migrator が app スキーマに作るテーブル」には、app_ro に SELECT を付ける
ALTER DEFAULT PRIVILEGES FOR ROLE migrator IN SCHEMA app
    GRANT SELECT ON TABLES TO app_ro;

ALTER DEFAULT PRIVILEGES FOR ROLE migrator IN SCHEMA app
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_rw;

ALTER DEFAULT PRIVILEGES FOR ROLE migrator IN SCHEMA app
    GRANT USAGE ON SEQUENCES TO app_rw;   -- serial / identity の採番に要る
```

最大の落とし穴は **`FOR ROLE`（作る人）の指定** です。

- 既定権限は「**誰が作ったオブジェクトか**」ごとに登録されます。
- `FOR ROLE` を省くと「この文を実行したロールが作るもの」だけが対象です。
- `postgres` で登録したのに、実際のマイグレーションは `migrator` で流している → **新しいテーブルに権限が付かない**。

PG16 からは、`FOR ROLE` に指定できるのは「自分が `INHERIT` 付きでメンバーになっているロール」に限られました（出典: <https://www.postgresql.org/docs/release/16.0/>）。

確認は psql の `\ddp` です。

---

## 6. 確かめ方

```sql
\dp app.*          -- テーブルの権限（ACL）
\dn+               -- スキーマの権限
\l                 -- データベースの権限
\ddp               -- 既定権限
```

`\dp` の `Access privileges` 列は `app_ro=r/migrator` のような形式で、「`app_ro` に `r`（SELECT）を `migrator` が付与した」と読みます。`*` が付いた略号は `WITH GRANT OPTION` 付きです。

ロール目線で「実際に使えるか」を確かめるには関数を使います。メンバーシップ経由の権限も含めて判定されます。

```sql
SELECT has_table_privilege('app_ro', 'app.orders', 'SELECT');
SELECT has_schema_privilege('app_ro', 'app', 'USAGE');
```

次は、権限を束ねて配る **ロールのメンバーシップ** と、その管理権限である `ADMIN OPTION` を見ます → [03 ロールのメンバーシップと ADMIN OPTION](./03-membership-admin.md)
