---
authors: [seiwan]
created: 2026-12-17
updated: 2026-12-17
---

# シグナル

カーネルがプロセスへ非同期に知らせる仕組みと、プロセスの止め方を学ぶ。コマンドの使い方ではなく、仕組みを学ぶ。

## 読む順番

本文は未執筆。章立ての予定:

| 順番 | ドキュメント | 内容 |
| --- | --- | --- |
| 1 | （未執筆）`01-…` シグナルの仕組み | 送信・保留・配送・マスク |
| 2 | （未執筆）`02-…` 既定の動作とハンドラ | SIGTERM / SIGKILL / SIGINT / SIGCHLD / SIGHUP の役割 |
| 3 | （未執筆）`03-…` PID 1 とシグナル | 既定の動作が無視になる理由・init の役割・終了コード |

## コンテナとの繋がり

`docker stop` や Pod の削除は SIGTERM → 猶予 → SIGKILL の順で届く（[グレースフルシャットダウン](../../../backend/lifecycle/graceful-shutdown/README.md)）。全体の対応は [Linux・コンテナ・Kubernetes の繋がり](../../../infra/container/linux-container-k8s/README.md) にまとめている。
