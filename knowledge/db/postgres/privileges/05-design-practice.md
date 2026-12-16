# 実践: ロール設計・確認 SQL・よくある事故

対象: アプリ開発者〜DB 運用の初心者（01〜04 を読んだ人）
ゴール: アプリ用のロール一式を自分で組め、「権限が効かない」「ロールが消せない」ときに原因を調べられるようになる

---

## 1. 定石の構成

「権限を持つロール（グループ）」と「ログインするロール（ユーザー）」を分け、ユーザーには権限を直接付けません。

```mermaid
flowchart LR
    %% 左: ログインするロール / 右: 権限を持つロール（NOLOGIN）
    subgraph login["ログインするロール"]
        migrator["migrator"]
        api["app_api"]
        bi["analyst_taro"]
    end
    subgraph group["権限を持つロール（NOLOGIN）"]
        owner["app_owner<br>テーブルの所有者"]
        rw["app_rw<br>読み書き"]
        ro["app_ro<br>読み取り"]
    end
    migrator -->|"SET TRUE<br>INHERIT FALSE"| owner
    api -->|"INHERIT TRUE"| rw
    bi -->|"INHERIT TRUE"| ro
```

| ロール | LOGIN | 役割 |
| --- | --- | --- |
| `app_owner` | しない | スキーマとテーブルの所有者。DDL はこのロールで実行する |
| `app_rw` | しない | DML（SELECT/INSERT/UPDATE/DELETE）の権限を持つ |
| `app_ro` | しない | SELECT の権限を持つ |
| `migrator` | する | マイグレーション用。`SET ROLE app_owner` して DDL を流す |
| `app_api` | する | アプリの接続ユーザー。`app_rw` を継承 |
| 人のアカウント | する | 必要に応じて `app_ro` などを継承 |

人の入れ替わりは「ログインロールの追加・削除」と「メンバーシップの付け外し」だけで済み、テーブルの権限には触りません。

---

## 2. 構築 SQL

SUPERUSER（マネージド DB なら管理者ロール）で実行します。

```sql
-- 1. 権限を持つロール
CREATE ROLE app_owner NOLOGIN;
CREATE ROLE app_rw    NOLOGIN;
CREATE ROLE app_ro    NOLOGIN;

-- 2. ログインするロール
CREATE ROLE migrator LOGIN PASSWORD '...';
CREATE ROLE app_api  LOGIN PASSWORD '...';

GRANT app_owner TO migrator WITH INHERIT FALSE, SET TRUE;   -- 切り替えて使う
GRANT app_rw    TO app_api  WITH INHERIT TRUE,  SET FALSE;  -- 普段から使う
GRANT app_ro    TO app_rw;                                  -- rw は ro の権限も持つ

-- 3. データベースとスキーマ
REVOKE CONNECT, TEMPORARY ON DATABASE shop FROM PUBLIC;
GRANT  CONNECT ON DATABASE shop TO app_ro, migrator;        -- app_rw は app_ro 経由で継承

REVOKE CREATE ON SCHEMA public FROM PUBLIC;                 -- PG14 以前から上げた DB 向け
CREATE SCHEMA app AUTHORIZATION app_owner;
GRANT  USAGE ON SCHEMA app TO app_ro;

-- 4. これから app_owner が作るオブジェクトの権限
ALTER DEFAULT PRIVILEGES FOR ROLE app_owner IN SCHEMA app
    GRANT SELECT ON TABLES TO app_ro;
ALTER DEFAULT PRIVILEGES FOR ROLE app_owner IN SCHEMA app
    GRANT INSERT, UPDATE, DELETE ON TABLES TO app_rw;
ALTER DEFAULT PRIVILEGES FOR ROLE app_owner IN SCHEMA app
    GRANT USAGE, SELECT ON SEQUENCES TO app_rw;
ALTER DEFAULT PRIVILEGES FOR ROLE app_owner IN SCHEMA app
    REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE app_owner IN SCHEMA app
    GRANT EXECUTE ON FUNCTIONS TO app_rw;
```

マイグレーションツールは、接続後の最初に `SET ROLE app_owner;` を実行するように設定します（多くのツールに「接続時に流す SQL」の設定があります）。これで作られるテーブルの所有者は必ず `app_owner` になり、既定権限が確実に効きます。

> 接続ユーザーの既定の `search_path` を `app` にしておくと、アプリ側で `app.` を書かずに済みます: `ALTER ROLE app_api SET search_path = app;`

---

## 3. 確認 SQL 集

| 知りたいこと | コマンド |
| --- | --- |
| ロールと属性 | `\du` |
| メンバーシップと ADMIN/INHERIT/SET | `\drg`（psql 16〜） |
| テーブルの権限 | `\dp app.*` |
| スキーマの権限・所有者 | `\dn+` |
| 既定権限 | `\ddp` |
| 今のセッションのロール | `SELECT current_user, session_user;` |

`current_user` は `SET ROLE` 後のロール、`session_user` はログインしたロールです。

ロール目線で「読めるか」を一覧するには `information_schema` を使えますが、メンバーシップ経由の権限は出ません。継承分も含めて判定するなら `has_*_privilege` 関数を使います。

```sql
-- app_api が app スキーマの各テーブルで何をできるか
SELECT c.relname,
       has_table_privilege('app_api', c.oid, 'SELECT') AS sel,
       has_table_privilege('app_api', c.oid, 'INSERT') AS ins,
       has_table_privilege('app_api', c.oid, 'UPDATE') AS upd,
       has_table_privilege('app_api', c.oid, 'DELETE') AS del
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'app' AND c.relkind IN ('r', 'p', 'v', 'm')
ORDER BY c.relname;
```

---

## 4. よくある事故と調べ方

### 新しいテーブルだけ読めない

`ALTER DEFAULT PRIVILEGES` の `FOR ROLE` が、実際にテーブルを作ったロールと違うのが原因のほとんどです。

1. `\dp app.new_table` で所有者と ACL を見る
2. `\ddp` で既定権限が **どのロール向けに** 登録されているかを見る
3. 食い違っていれば、所有者を揃える（`ALTER TABLE ... OWNER TO app_owner`）か、既定権限を作る側のロールで登録し直す。今あるテーブルには `GRANT ... ON ALL TABLES IN SCHEMA` で付け直す

### permission denied for schema

テーブルの `GRANT` はあるが、スキーマの `USAGE` がない。`\dn+` で確認する（[02](./02-grant-objects.md#1-テーブルを読むまでの3つの関門)）。

### permission denied for sequence

`serial` 列（既定値が `nextval('...')`）への `INSERT` には、シーケンスの `USAGE` が要ります。既定権限に `ON SEQUENCES` を入れ忘れていないかを見ます。`GENERATED ... AS IDENTITY` 列はテーブルの `INSERT` 権限だけで採番できるので、新しく作るテーブルは identity 列にするとこの事故が起きません。

### must be owner of table

`ALTER TABLE`・`DROP TABLE`・`CREATE INDEX` は所有者しかできません。`GRANT ALL` しても解決しません。所有者ロールに `SET ROLE` するか、所有者を変えます。

### ロールが消せない: role "x" cannot be dropped because some objects depend on it

ロールが何かを所有しているか、どこかで権限を付与されている（または付与した）状態です。各データベースで次を実行してから消します。

```sql
REASSIGN OWNED BY old_user TO app_owner;  -- 所有物を付け替える
DROP OWNED BY old_user;                   -- 残った権限の記録を消す（所有物があれば削除される）
-- ↑ を、old_user が関わる すべてのデータベース で実行する
DROP ROLE old_user;
```

`REASSIGN OWNED` / `DROP OWNED` は **今接続しているデータベースにしか効きません**。ロールはクラスタ全体のものなので、DB が複数あれば全部で流します。

### CREATEROLE 持ちなのに他人のロールを変えられない（PG16〜）

PG16 からは、`CREATEROLE` で変更できるのは自分が `ADMIN OPTION` を持つロールだけです（[03](./03-membership-admin.md#5-pg16-での-createrole-の変更)）。`\drg` でそのロールの `ADMIN OPTION` を誰が持っているかを確かめ、その人（または SUPERUSER）に `GRANT x TO me WITH ADMIN TRUE` してもらいます。

### REVOKE ADMIN OPTION がエラーになる

その ADMIN OPTION を使って配られたメンバーシップが残っています（PG16〜の依存関係の追跡）。`\drg` の `Grantor` 列で、その人が付与したものを探し、`CASCADE` を付けるか個別に付け替えます。

---

## 5. チェックリスト

- [ ] アプリの接続ユーザーは SUPERUSER でも所有者でもない
- [ ] 権限はグループロールに付け、ログインロールはメンバーにするだけ
- [ ] テーブルの所有者は `NOLOGIN` の専用ロール
- [ ] `ALTER DEFAULT PRIVILEGES` の `FOR ROLE` が所有者ロールになっている
- [ ] `public` スキーマの `CREATE` が `PUBLIC` から外れている
- [ ] 不要な DB の `CONNECT` を `PUBLIC` から外している
- [ ] `pg_*_server_*`・`pg_write_all_data` は配っていない（配るなら理由を残す）

関連: 行単位でアクセスを絞る行レベルセキュリティ（RLS）は、`GRANT` で許した範囲を **さらに** 行で絞る仕組みです。`BYPASSRLS` 属性と `pg_read_all_data` の関係は [04](./04-predefined-roles.md) を参照。
