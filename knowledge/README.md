# knowledge

長期の参考書。`{分野}/{単元}/{トピック}/` の3段で置く。単元とトピックの一覧は各分野の `README.md` にあり、上から順に読むのが推奨の順番。

階層と順番の正本はルート（engineer-learn）の `learning/curriculum.yaml`。ここにある [curriculum.yaml](curriculum.yaml) はその生成コピーで、手で直さない。正本に未登録の書きかけのトピックは [inbox/](inbox/README.md) に置く。

## 分野

<!-- 一覧は curriculum.yaml（生成コピー）から `just index` で生成する。手で編集しない -->
<!-- topics:start -->
- [db](db/README.md) — データベース: データベースの仕組みと設計（共通の基礎・PostgreSQL・NoSQL・Redis 系）
- [linux](linux/README.md) — Linux: Linux の根本の仕組み（カーネルとプロセス・メモリ・ファイル・権限と隔離・ネットワーク・起動）。コマンドの使い方ではなく、コンテナや Kubernetes の土台になる仕組みを学ぶ
- [infra](infra/README.md) — インフラ: インフラとその運用（コンテナ基盤・クラウドのマネージドサービス）
- [backend](backend/README.md) — バックエンド: サーバーサイドの設計と運用
<!-- topics:end -->
