# ロールとロール属性 ― ユーザーもグループも「ロール」

対象: アプリ開発者〜DB 運用の初心者
ゴール: PostgreSQL の「ロール」が何で、`SUPERUSER`・`CREATEROLE`・`LOGIN` などの属性が何を許すかを説明できるようになる

---

## 1. ユーザーとグループの区別はない

PostgreSQL では、ログインする「ユーザー」も、権限をまとめる「グループ」も、同じ **ロール（role）** です。

```sql
CREATE ROLE alice LOGIN PASSWORD 'xxx';  -- ログインできるロール = 「ユーザー」
CREATE ROLE readonly;                    -- ログインできないロール = 「グループ」として使う
GRANT readonly TO alice;                 -- alice を readonly のメンバーにする
```

- `CREATE USER` は `CREATE ROLE ... LOGIN` の別名です。違いは `LOGIN` が既定で付くかどうかだけ。
- `CREATE GROUP` も `CREATE ROLE` の別名です。
- ロールは **クラスタ（インスタンス）全体で共有** されます。データベースごとではありません。一方、テーブルなどへの権限はデータベースの中のオブジェクトに付きます。

> ロールにロールを付与できる（入れ子にできる）のが PostgreSQL の権限管理の中心です。詳しくは [03 ロールのメンバーシップと ADMIN OPTION](./03-membership-admin.md)。

---

## 2. 権限は2種類ある

PostgreSQL の「権限」は、性質の違う2つに分かれます。混ぜると混乱するので最初に区別します。

| 種類 | 付け方 | 例 | 何に対する権限か |
| --- | --- | --- | --- |
| **ロール属性** | `CREATE ROLE` / `ALTER ROLE` | `SUPERUSER`・`CREATEDB`・`LOGIN` | クラスタ全体での「できること」 |
| **オブジェクト権限** | `GRANT` / `REVOKE` | `SELECT ON orders`・`USAGE ON SCHEMA app` | 個々のオブジェクトに対する操作 |

さらに、**ロールのメンバーシップ**（`GRANT ロール TO ロール`）でオブジェクト権限を束ねて配ります。

---

## 3. ロール属性の一覧

属性はメンバーシップで **継承されません**（後述）。主なものを挙げます。

| 属性 | 許すこと | 注意 |
| --- | --- | --- |
| `LOGIN` | 接続できる | ないロールはグループ用 |
| `SUPERUSER` | **すべての権限チェックを飛ばす**（ログイン以外） | アプリには絶対に付けない |
| `CREATEDB` | データベースを作れる | |
| `CREATEROLE` | ロールを作れる。自分が `ADMIN OPTION` を持つロールを変更・削除できる | PG16 で大きく制限された。[03](./03-membership-admin.md#5-pg16-での-createrole-の変更) |
| `REPLICATION` | レプリケーション接続・スロット操作 | `CREATEROLE` では付けられない |
| `BYPASSRLS` | 行レベルセキュリティ（RLS）を無視する | `CREATEROLE` では付けられない |
| `INHERIT` | このロールが **メンバーになるとき** の `INHERIT` オプションの既定値 | PG16 から意味が変わった。[03](./03-membership-admin.md) |
| `CONNECTION LIMIT n` | 同時接続数の上限 | |
| `PASSWORD` / `VALID UNTIL` | パスワードと有効期限 | |

`CREATEROLE` は「SUPERUSER を作る」「SUPERUSER を操作する」「`REPLICATION`・`BYPASSRLS` を付け外しする」ことはできません。出典: <https://www.postgresql.org/docs/current/role-attributes.html>

### 属性は継承されない

```sql
CREATE ROLE admins CREATEDB;
GRANT admins TO alice;
-- alice は CREATEDB できない
```

`LOGIN`・`SUPERUSER`・`CREATEDB`・`CREATEROLE` などの属性は、グループのメンバーになっても引き継がれません。使うには `SET ROLE admins` でそのロールに切り替える必要があります（`SET` オプションがあるとき）。継承されるのは **オブジェクト権限** だけ、と覚えておきます。

---

## 4. SUPERUSER が特別な理由

`SUPERUSER` は「強い権限」ではなく **権限チェックそのものを行わない** 属性です。

- どのテーブルも読める・書ける・消せる（`REVOKE` しても効かない）
- `COPY ... TO PROGRAM` でサーバー OS のコマンドを実行できる → **OS ユーザー `postgres` を乗っ取れる**
- RLS も無視する

このため、アプリの接続ユーザーやマイグレーションユーザーに SUPERUSER を付けると、SQL インジェクション1つで DB サーバーまで取られます。SUPERUSER でしかできなかった運用作業の多くは、今は [定義済みロール](./04-predefined-roles.md) で個別に渡せます。

> マネージド DB（Amazon RDS・Cloud SQL・Azure Database for PostgreSQL など）では、本物の SUPERUSER は利用者に渡されません。代わりに `rds_superuser` のような「強いがSUPERUSERではない」ロールが用意されています。この違いは、拡張の導入や所有者変更で「なぜか権限が足りない」原因になります。

---

## 5. 確かめ方

```sql
-- psql
\du                      -- ロールと属性の一覧

-- SQL
SELECT rolname, rolsuper, rolcreaterole, rolcreatedb, rolcanlogin, rolinherit, rolbypassrls
FROM pg_roles
ORDER BY rolname;
```

次は、テーブルやスキーマに付ける **オブジェクト権限** を見ます → [02 オブジェクト権限と GRANT](./02-grant-objects.md)
