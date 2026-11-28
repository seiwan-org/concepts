# 拡張機能（Extension）― PostgreSQL に機能を足す

対象: ベクトル検索・地理空間・時系列などを PostgreSQL で扱いたい開発者
ゴール: 代表的な Extension と用途を知り、外部サービスを足す前の候補にできる

## 代表的な Extension

| Extension | 用途 |
| --- | --- |
| pgvector | ベクトル・類似度検索 |
| PostGIS | 地理空間・距離・領域検索 |
| TimescaleDB | 時系列データ処理 |
| pg\_trgm | 曖昧検索・文字列類似度 |
| pg\_stat\_statements | SQL 実行統計 |
| pg\_cron | DB 内の定期ジョブ |
| btree\_gist | GiST で一般的な型の比較（[Exclusion Constraint](./01-exclusion-constraint.md) で使用） |
| pgaudit | 監査ログ |
| postgres\_fdw | 外部 PostgreSQL のテーブル参照 |

## 構成例

農業ローバーの例では、PostGIS で圃場領域や位置を扱い、TimescaleDB でセンサーデータを管理する構成を検討できる。

## 注意

マネージド DB での対応状況は、サービス・バージョンごとに確認する。
