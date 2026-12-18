# backend/lifecycle

[バックエンド](../README.md)の単元「起動と停止」。上から順に読む。

<!-- 一覧は curriculum.yaml（生成コピー）から `just index` で生成する。手で編集しない -->
<!-- topics:start -->
| 順 | トピック | 内容 | 前提 |
| --- | --- | --- | --- |
| 1 | [graceful-shutdown](graceful-shutdown/README.md) | グレースフルシャットダウン（シグナル・HTTP サーバーとワーカーの止め方・後片付けの順序・Kubernetes / ECS / Container Apps・タイムアウトの予算） | `concepts/infra/container/linux-container-k8s`・`concepts/linux/kernel/signal` |
<!-- topics:end -->
