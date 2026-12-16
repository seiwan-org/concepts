# Row Level Security（RLS）― 行ごとに見える・書ける範囲を決める

対象: マルチテナントのデータを1つのテーブルに持ち、テナント分離を DB でも保証したい開発者
ゴール: ポリシーの書き方（USING / WITH CHECK・PERMISSIVE / RESTRICTIVE）と、バイパスされる経路・接続プールでの漏洩を理解して安全に導入できる

## 1. なぜ DB 側でやるか

アプリで全てのクエリに `WHERE tenant_id = :tenant` を付ける方式は、1か所の書き忘れで他テナントのデータが漏れる。RLS では、テーブルにポリシーを付けると、そのテーブルへの全てのクエリに条件が自動で足される。アプリの書き忘れがあっても漏れない、最後の防衛線になる。

## 2. 基本形

```sql
ALTER TABLE customers ENABLE ROW LEVEL SECURITY;

CREATE POLICY tenant_isolation ON customers
    USING (tenant_id = current_setting('app.tenant_id')::int);
```

アプリはリクエストごとにテナントを設定してからクエリを投げる。

```sql
BEGIN;
SET LOCAL app.tenant_id = '42';
SELECT * FROM customers;   -- tenant_id = 42 の行だけが返る
COMMIT;
```

- `app.tenant_id` はアプリが自由に決めた設定名（ドットを含む名前なら任意に作れる）。
- RLS を有効にしてポリシーが1つも無いと、所有者以外には1行も見えない（既定で拒否）。

## 3. USING と WITH CHECK

| 句 | 対象 | 効果 |
| --- | --- | --- |
| `USING` | 既存の行（SELECT・UPDATE・DELETE） | 条件に合わない行は「存在しない」ことになる |
| `WITH CHECK` | 新しく書き込む行（INSERT・UPDATE 後の行） | 条件に合わない行を書こうとするとエラー |

```sql
CREATE POLICY tenant_isolation ON customers
    FOR ALL
    TO app_user
    USING      (tenant_id = current_setting('app.tenant_id')::int)
    WITH CHECK (tenant_id = current_setting('app.tenant_id')::int);
```

WITH CHECK を省略すると USING と同じ条件が使われる。他テナントの ID で INSERT されたり、UPDATE で `tenant_id` を書き換えて他テナントへ移されたりするのを防ぐ。

## 4. コマンド別・ロール別のポリシー

```sql
-- 誰でも読めるが、書けるのは作成者だけ
CREATE POLICY read_all   ON posts FOR SELECT USING (true);
CREATE POLICY write_own  ON posts FOR UPDATE USING (author = current_user);
CREATE POLICY delete_own ON posts FOR DELETE USING (author = current_user);
```

- `FOR SELECT / INSERT / UPDATE / DELETE / ALL` でコマンドを限定する。
- `TO ロール名` で対象のロールを限定する（ロールは [postgres-privileges](../postgres-privileges/README.md)）。

## 5. PERMISSIVE と RESTRICTIVE

| 種類 | 組み合わせ方 | 用途 |
| --- | --- | --- |
| PERMISSIVE（既定） | 複数あれば OR | 「自分の行」または「公開された行」を見せる |
| RESTRICTIVE | 必ず AND される | 「どのポリシーでも、テナントだけは必ず一致」を強制する |

```sql
CREATE POLICY must_match_tenant ON documents
    AS RESTRICTIVE
    USING (tenant_id = current_setting('app.tenant_id')::int);
```

PERMISSIVE のポリシーを後から足しても、テナント条件が崩れない。

## 6. バイパスされる経路

| 経路 | 対策 |
| --- | --- |
| スーパーユーザー | アプリをスーパーユーザーで接続しない |
| `BYPASSRLS` 属性を持つロール | 付けるのは移行・バックアップ用のロールだけにする |
| テーブルの所有者 | 所有者とアプリ用ロールを分ける。分けられないなら `ALTER TABLE ... FORCE ROW LEVEL SECURITY` |
| ビュー | ビューは既定で作成者の権限で動く。PostgreSQL 15+ なら `WITH (security_invoker = true)` |
| `SECURITY DEFINER` 関数 | 関数の所有者の権限で動く。中でテーブルを読むなら注意 |

## 7. 接続プールでの漏洩

コネクションプールでは、接続が別のリクエストに使い回される。`SET`（セッション単位）でテナントを設定すると、前のリクエストのテナント ID が次のリクエストに残る。

- `SET LOCAL`（トランザクション単位）か `set_config('app.tenant_id', '42', true)` を使い、トランザクションの終わりで自動的に消えるようにする。
- 設定されていないときに安全側に倒すため、`current_setting('app.tenant_id', true)` を使う。第2引数 `true` で、未設定なら NULL が返り、`tenant_id = NULL` はどの行にも一致しない。

## 8. その他の注意

| 注意 | 内容 |
| --- | --- |
| 性能 | ポリシーの条件が全クエリに足される。`tenant_id` を含むインデックスを用意する |
| 存在の漏洩 | UNIQUE 制約や外部キーのチェックは RLS を無視する。他テナントにある値で INSERT すると UNIQUE 違反になり、「その値が存在する」ことが分かってしまう |
| テスト | `SET ROLE app_user` に切り替えて、他テナントの行が見えないこと・書けないことをテストで確かめる |
| 管理系の処理 | 集計バッチなど全テナントを読む処理は、BYPASSRLS を持つ専用ロールで動かす |

## 参考

- [Row Security Policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)
- [CREATE POLICY](https://www.postgresql.org/docs/current/sql-createpolicy.html)
