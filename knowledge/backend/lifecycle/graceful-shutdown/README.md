---
authors: [seiwan]
created: 2026-12-05
updated: 2026-12-05
---

# グレースフルシャットダウン

サーバーやワーカーを「処理中の仕事を壊さずに」止める方法を、OS のシグナルからアプリの実装、Kubernetes・ECS・Azure Container Apps の終了シーケンス、タイムアウトの組み立て方まで扱う。特定の言語・環境に寄らない考え方を軸にし、主要なランタイムの API は例として触れる。

| 順番 | ドキュメント | 内容 |
| --- | --- | --- |
| 01 | [なぜ必要か・基本の流れ](./01-why.md) | 何が壊れるのか、止める4段階（受付停止 → 処理の完了 → 後片付け → 終了） |
| 02 | [シグナルとプロセス](./02-signals.md) | SIGTERM / SIGINT / SIGKILL、コンテナの PID 1 問題、exec 形式と tini |
| 03 | [HTTP サーバーの止め方](./03-http-server.md) | リスナーを閉じる・keep-alive・長い接続（WebSocket / SSE）・主要ランタイムの API |
| 04 | [ワーカーとキューの止め方](./04-workers.md) | ジョブの取り出しを止める、ack と可視性タイムアウト、冪等性、長いジョブの分割 |
| 05 | [後片付けの順序](./05-resources.md) | 依存の逆順で閉じる、DB 接続・トランザクション・ロック・ログやメトリクスの flush |
| 06 | [Kubernetes の終了シーケンス](./06-kubernetes.md) | Pod 削除の流れ、Endpoints から外れるまでの競合、preStop、terminationGracePeriodSeconds |
| 07 | [クラウドの終了シーケンス](./07-cloud.md) | ECS の stopTimeout、ALB の登録解除の遅延、Azure Container Apps、VM / オートスケール |
| 08 | [タイムアウトの予算とチェックリスト](./08-timeout-budget.md) | 各層のタイムアウトの大小関係、確かめ方、設計チェックリスト |

[index.html](./index.html) では、終了シーケンスのタイムライン上で各タイムアウトを動かし、どこでリクエストが落ちるかを確かめられる。
