# 発展: HOT 更新が効いているかを確かめる ― 統計ビューと効かない理由

対象: [PostgreSQLのMVCCの基礎](./01-basics.md) §7「HOT（Heap-Only Tuple）更新」を読んだ人
ゴール: 自分のテーブルで HOT 更新が効いているかを `pg_stat_user_tables` で確かめ、効いていないときの理由（インデックス列の更新・ページの空き不足）を説明できるようになる

関連: [VACUUMと膨張](./02-vacuum-bloat.md) / [InnoDB との比較](./04-vs-innodb.md) / [インデックス: カバリング](../../fundamentals/index/03-covering.md) / [ロック: ジョブキュー](../lock/04-job-queue.md)

---

## 1. おさらい: HOT になる2つの条件

UPDATE が HOT 更新になるのは、次の2つを両方満たすときです。

1. **インデックスが参照する列を変えていない**
2. 旧版が入っているページに、新版を置ける **空きがある**

満たすと、次の2つが得られます。

- 新版のためのインデックスエントリを作らなくてよい（インデックスは旧版を指したまま、ページ内のチェーンで新版へたどる）
- 古い版を VACUUM を待たずに、そのページを触る通常の操作の中で片付けられる（ページの pruning）

---

## 2. 例外: BRIN の列は変えても HOT になれる

条件1の「インデックス」には、**要約インデックス（summarizing index）を含みません**。PostgreSQL 本体にある要約インデックスは BRIN だけです。

BRIN は行ごとではなく「ページの範囲ごとの最小値・最大値」を持つインデックスなので、行の位置を指すエントリがありません。そのため BRIN の列を変えても HOT 更新になれます。ただし BRIN の要約自体は更新が必要になることがあります。

| 変えた列に張られているインデックス | HOT になれるか |
| --- | --- |
| なし | なれる（空きがあれば） |
| B-Tree・GIN・GiST など | なれない |
| BRIN だけ | なれる（BRIN の要約は更新されることがある） |

---

## 3. 効いているかを確かめる

`pg_stat_user_tables`（全テーブルなら `pg_stat_all_tables`）の3列を見ます。

| 列 | 意味 |
| --- | --- |
| `n_tup_upd` | 更新した行の総数。下の2つを含む |
| `n_tup_hot_upd` | HOT 更新した行の数 |
| `n_tup_newpage_upd` | 新版が別のページに入った更新の数。**必ず非 HOT** |

```sql
SELECT relname,
       n_tup_upd,
       n_tup_hot_upd,
       n_tup_newpage_upd,
       round(100.0 * n_tup_hot_upd / nullif(n_tup_upd, 0), 1) AS hot_pct
FROM pg_stat_user_tables
ORDER BY n_tup_upd DESC
LIMIT 20;
```

---

## 4. 効いていないときの読み方

`hot_pct` が低いテーブルは、残りの非 HOT 更新がどちらの条件で外れたかを見ます。

```mermaid
flowchart TD
    %% n_tup_upd の内訳を、HOT の2条件のどちらで外れたかに振り分ける
    upd["UPDATE された行<br>n_tup_upd"] --> samePage{"新版は同じページに<br>入ったか"}
    samePage -->|"いいえ: n_tup_newpage_upd"| noSpace["条件2で外れた<br>ページの空き不足"]
    samePage -->|はい| idxCol{"インデックス列を<br>変えたか"}
    idxCol -->|"いいえ: n_tup_hot_upd"| hot["HOT 更新"]
    idxCol -->|はい: 残り| idxChange["条件1で外れた<br>インデックス列の更新"]
    noSpace -.->|対策| ff["fillfactor を下げる"]
    idxChange -.->|対策| review["インデックスを見直す"]
    class hot ok
    classDef ok fill:#cbe9d9,stroke:#176b56
```

- **`n_tup_newpage_upd` が多い** → 条件2（ページの空き）で外れている。更新の多いテーブルなら `fillfactor` を下げて（例: 90）ページに空きを残すと、HOT が増えやすい。
- **`n_tup_upd - n_tup_hot_upd - n_tup_newpage_upd` が多い** → 新版は同じページに入ったのに HOT にならなかった。つまり条件1（インデックス列を変えた）で外れている。更新している列にインデックスが本当に必要かを見直す。カバリングインデックスの `INCLUDE` 列も対象になる点に注意（[インデックス: カバリング](../../fundamentals/index/03-covering.md)）。

`fillfactor` を下げなくても HOT 更新は起きます。新しい行が自然に別のページへ移り、空きのあるページが残るためです。`fillfactor` は、統計で条件2が原因とわかってから下げれば十分です。

---

## 5. まとめ

- HOT 更新の条件は「インデックス列を変えない」「同じページに空きがある」。BRIN の列は例外で、変えても HOT になれる。
- 効いているかは `pg_stat_user_tables` の `n_tup_hot_upd` / `n_tup_upd` で見る。
- 外れた原因は、`n_tup_newpage_upd` が多ければページの空き、それ以外ならインデックス列の更新。

---

## 参考

- PostgreSQL公式ドキュメント「Heap-Only Tuples (HOT)」 https://www.postgresql.org/docs/current/storage-hot.html
- PostgreSQL公式ドキュメント「The Cumulative Statistics System」（pg_stat_all_tables） https://www.postgresql.org/docs/current/monitoring-stats.html
