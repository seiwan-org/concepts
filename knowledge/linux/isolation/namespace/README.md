---
authors: [seiwan]
created: 2026-12-17
updated: 2026-12-17
---

# namespace

プロセスごとに「見える範囲」を分けるカーネルの機能を、種類ごとに学ぶ。コマンドの使い方ではなく、仕組みを学ぶ。

## 読む順番

本文は未執筆。章立ての予定:

| 順番 | ドキュメント | 内容 |
| --- | --- | --- |
| 1 | （未執筆）`01-…` namespace の仕組み | clone / unshare / setns・/proc/{pid}/ns |
| 2 | （未執筆）`02-…` 種類ごとに分かれるもの | PID / mount / network / UTS / IPC / cgroup / time |
| 3 | （未執筆）`03-…` user namespace | UID の対応付け・rootless コンテナ |

## コンテナとの繋がり

コンテナの「隔離」の大部分は namespace。Pod 内のコンテナは network namespace などを共有する。全体の対応は [Linux・コンテナ・Kubernetes の繋がり](../../../infra/container/linux-container-k8s/README.md) にまとめている。
