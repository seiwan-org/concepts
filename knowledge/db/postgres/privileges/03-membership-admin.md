# ロールのメンバーシップと ADMIN OPTION ― 「権限を使える」と「メンバーを管理できる」は別物

対象: アプリ開発者〜DB 運用の初心者（[01](./01-roles-basics.md)・[02](./02-grant-objects.md) を読んだ人）
ゴール: `GRANT ロール TO ロール` に付く `ADMIN`・`INHERIT`・`SET` の3つのオプションの違いと、PG16 で `CREATEROLE` が何を失ったかを説明できるようになる

---

## 1. メンバーシップの3つのオプション

`GRANT readonly TO alice` は「alice を readonly のメンバーにする」操作です。PG16 からは、このメンバーシップ1本ごとに3つのオプションが付きます。

```sql
GRANT readonly TO alice WITH ADMIN FALSE, INHERIT TRUE, SET TRUE;
```

| オプション | TRUE のとき alice ができること | 既定値 |
| --- | --- | --- |
| `INHERIT` | readonly の **オブジェクト権限を自動で使える**（何もしなくても readonly 権限で SELECT できる） | alice の `INHERIT` 属性（普通は TRUE） |
| `SET` | `SET ROLE readonly` で **readonly そのものになれる**（属性も使え、作ったオブジェクトの所有者が readonly になる） | TRUE |
| `ADMIN` | readonly の **メンバーを管理できる**（他人を readonly に入れる・外す、readonly の名前や設定を変える、など） | FALSE |

出典: <https://www.postgresql.org/docs/current/sql-grant.html>、<https://www.postgresql.org/docs/current/role-membership.html>

ポイントは、**`ADMIN` は「readonly の権限を使える」ことを意味しない** ことです。`ADMIN TRUE, INHERIT FALSE, SET FALSE` なら、alice は readonly のメンバーを出し入れできるだけで、readonly の権限でテーブルを読むことはできません。

> ただし ADMIN を持っていれば自分自身を `INHERIT TRUE` で readonly に入れ直せるので、これは「うっかり使ってしまう」のを防ぐ仕組みであって、セキュリティ境界ではありません（公式ドキュメントも同じ注意を書いています）。

### 書き方の変遷

| バージョン | 書き方 |
| --- | --- |
| 〜PG15 | `GRANT r TO u WITH ADMIN OPTION` だけ。INHERIT はロール属性でしか決められなかった |
| PG16〜 | `WITH ADMIN TRUE/FALSE`・`INHERIT TRUE/FALSE`・`SET TRUE/FALSE`。`WITH ADMIN OPTION` も引き続き使える |

既存のメンバーシップのオプションを変えるときは、同じ `GRANT` をオプション違いで流し直します。オプションだけ外すなら `REVOKE ADMIN OPTION FOR readonly FROM alice;`（`INHERIT OPTION FOR`・`SET OPTION FOR` も同様）。

---

## 2. INHERIT と SET の違いを例で見る

```sql
CREATE ROLE owner_role;               -- テーブルの所有者
CREATE ROLE rw;                       -- 読み書き用
CREATE ROLE deployer LOGIN;

GRANT rw         TO deployer WITH INHERIT TRUE,  SET FALSE;
GRANT owner_role TO deployer WITH INHERIT FALSE, SET TRUE;
```

```mermaid
flowchart LR
    %% 左がログインするロール、右が権限を持つロール
    deployer["deployer<br>(LOGIN)"] -->|"INHERIT TRUE<br>SET FALSE"| rw["rw<br>(SELECT/INSERT...)"]
    deployer -->|"INHERIT FALSE<br>SET TRUE"| owner["owner_role<br>(テーブルの所有者)"]
```

- 接続した直後の deployer は、`rw` の権限で読み書きできる（INHERIT）。
- `ALTER TABLE` は所有者しかできないので、普段はできない。
- マイグレーションのときだけ `SET ROLE owner_role;` すると、所有者として DDL を実行できる（SET）。新しく作るテーブルの所有者も owner_role になる。
- `rw` には `SET ROLE` できない。

このように「普段使う権限」と「切り替えて使う強い権限」を分けられます。

### 継承の連鎖

メンバーシップは入れ子にでき、`INHERIT TRUE` が続く限り権限が伝わります。途中に `INHERIT FALSE` があると、そこで止まります。`SET ROLE` も、`SET TRUE` のメンバーシップが途切れずに続いているロールにだけ切り替えられます。

### ロール属性の INHERIT との関係

| バージョン | `ALTER ROLE alice NOINHERIT` の意味 |
| --- | --- |
| 〜PG15 | alice の **すべての** メンバーシップで継承しない（過去の付与にも遡って効く） |
| PG16〜 | 今後 alice をメンバーにするときの `INHERIT` オプションの **既定値** にすぎない。過去の付与には影響しない |

PG16 で「ロールごとに継承する・しない」を分けられるようになった代わりに、属性を変えても既存のメンバーシップは変わらなくなりました。

---

## 3. ADMIN OPTION で何ができるか

readonly の `ADMIN OPTION` を持つロールは、次ができます。

- `GRANT readonly TO 誰か` / `REVOKE readonly FROM 誰か`
- 付与するメンバーシップに `ADMIN` を付けて、管理権限をさらに配る
- `ALTER GROUP readonly ADD USER ...`（PG16〜。以前は `CREATEROLE` が必要だった）
- `CREATEROLE` も持っていれば、readonly の **変更（パスワード・名前など）と削除**

### 付与者（grantor）の記録と連鎖的な取り消し

PG16 からは、メンバーシップの付与に「誰が付与したか」が厳密に記録されます。

- 付与者は、その時点で対象ロールの `ADMIN OPTION` を持っていなければならない（ブートストラップ SUPERUSER を除く）。SUPERUSER が付与しても、記録上の付与者にはこの条件がかかる。
- `GRANTED BY` で付与者を自分以外にできるのは、そのロールの権限を自分が持っているときだけ。
- 付与者が `ADMIN OPTION` を失うと、その人が配ったメンバーシップも取り消さなければならない（`REVOKE ... CASCADE`）。

```mermaid
flowchart LR
    %% ADMIN を持つ人が配ったメンバーシップは、その人の ADMIN に依存する
    su["postgres<br>(bootstrap superuser)"] -->|"readonly の<br>ADMIN TRUE"| lead["team_lead"]
    lead -->|"readonly を付与"| m1["member_a"]
    lead -->|"readonly を付与"| m2["member_b"]
```

ここで `REVOKE ADMIN OPTION FOR readonly FROM team_lead` をすると、member_a・member_b への付与が team_lead に依存しているためエラーになり、`CASCADE` を付けると一緒に消えます。

---

## 4. ロールは自分のメンバーを管理できない（PG15〜）

PG14 までは、ログインロールは自分自身の `ADMIN OPTION` を暗黙に持っていて、`ADMIN OPTION` なしで自分のロールにメンバーを足したり外したりできました。PG15 でこれは無くなり、メンバーを管理できるのは明示的に `ADMIN OPTION` を持つロールと SUPERUSER（PG15 では `CREATEROLE` も）だけになりました。出典: <https://www.postgresql.org/docs/release/15.0/>

---

## 5. PG16 での CREATEROLE の変更

PG16 で権限管理の中で一番大きく変わったのが `CREATEROLE` です。出典: <https://www.postgresql.org/docs/release/16.0/>、<https://www.postgresql.org/docs/current/role-attributes.html>

| | 〜PG15 | PG16〜 |
| --- | --- | --- |
| 変更・削除できるロール | **SUPERUSER 以外のすべてのロール** | 自分が `ADMIN OPTION` を持つロールだけ |
| 誰にでもメンバーシップを配れるか | 配れた（`pg_read_server_files` などの定義済みロールも含む） | `ADMIN OPTION` を持つロールだけ |
| 作ったロールとの関係 | 特になし | 作った瞬間に、ブートストラップ SUPERUSER から **`ADMIN` 付きのメンバーシップ** が自動で付く |

PG15 までの `CREATEROLE` は「SUPERUSER の一歩手前」で、`pg_execute_server_program` を自分に付けて OS コマンドを実行する、といった昇格の道がありました。PG16 からは「自分が作ったロールを管理できる」権限に縮んでいます。

### createrole_self_grant

自動で付くメンバーシップは `ADMIN TRUE` ですが、`INHERIT` と `SET` は既定で付きません。つまり、作ったロールの権限を作った本人は使えません。使えるようにしたいときは設定 `createrole_self_grant` を使います。

```sql
SET createrole_self_grant = 'set, inherit';
CREATE ROLE app_rw;   -- 作った本人に ADMIN・SET・INHERIT 付きのメンバーシップが付く
```

この自動付与は記録上ブートストラップ SUPERUSER が付与したものなので、作った本人は外せません。外せるのは SUPERUSER です。

### マネージド DB での意味

マネージド DB では管理者ロール（`rds_superuser` など）に `CREATEROLE` が付いているのが普通です。PG16 以降では、**他の人が作ったロール** を管理者ロールで変更しようとして `permission denied` になることがあります。その場合は、そのロールの `ADMIN OPTION` を持つロールから付与してもらいます。

---

## 6. 確かめ方

```sql
\drg                     -- メンバーシップと ADMIN/INHERIT/SET（psql 16〜）

SELECT r.rolname AS role, m.rolname AS member, g.rolname AS grantor,
       am.admin_option, am.inherit_option, am.set_option
FROM pg_auth_members am
JOIN pg_roles r ON r.oid = am.roleid
JOIN pg_roles m ON m.oid = am.member
JOIN pg_roles g ON g.oid = am.grantor
ORDER BY role, member;

SELECT pg_has_role('alice', 'readonly', 'USAGE');   -- 継承で権限を使えるか
SELECT pg_has_role('alice', 'readonly', 'SET');     -- SET ROLE できるか（PG16〜）
SELECT pg_has_role('alice', 'readonly', 'MEMBER');  -- 直接・間接のメンバーか
```

`inherit_option`・`set_option` 列は PG16 から増えたものです。

次は、SUPERUSER を渡さずに運用作業を任せるための **定義済みロール** を見ます → [04 定義済みロールと所有者](./04-predefined-roles.md)
