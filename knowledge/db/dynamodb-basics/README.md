---
authors: [seiwan]
created: 2026-12-12
updated: 2026-12-12
---

# DynamoDB の基礎

AWS のフルマネージド NoSQL である Amazon DynamoDB について、データモデル・読み書きの API・インデックスとキー設計・キャパシティと運用機能を押さえる。[nosql-basics](../nosql-basics/README.md) の 04 章で「キーバリュー＋ドキュメント」と位置付けたサービスを掘り下げる続編。

| 順番 | ドキュメント | 内容 |
| --- | --- | --- |
| 01 | [DynamoDB とは何か](./01-what-is-dynamodb.md) | サーバーレス・キーで引く DB・向き不向き・RDB との役割分担 |
| 02 | [データモデル](./02-data-model.md) | テーブル・項目・属性・主キー（パーティションキー＋ソートキー）・データ型・パーティション |
| 03 | [読み書きの API](./03-read-write.md) | GetItem / Query / Scan・条件付き書き込み・バッチとトランザクション・整合性・ページング |
| 04 | [インデックスとキー設計](./04-indexes-and-key-design.md) | GSI / LSI・アクセスパターンからのキー設計・シングルテーブル設計・ホットパーティション |
| 05 | [キャパシティと運用機能](./05-capacity-and-operations.md) | オンデマンド / プロビジョンド・RCU / WCU の計算・スロットリング・TTL・Streams・バックアップ・グローバルテーブル |
