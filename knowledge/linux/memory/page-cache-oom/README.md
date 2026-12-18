---
authors: [seiwan]
created: 2026-12-17
updated: 2026-12-17
---

# ページキャッシュとメモリ不足

空いているメモリをカーネルがどう使い、足りなくなったときに何が起きるかを学ぶ。コマンドの使い方ではなく、仕組みを学ぶ。

## 読む順番

本文は未執筆。章立ての予定:

| 順番 | ドキュメント | 内容 |
| --- | --- | --- |
| 1 | （未執筆）`01-…` ページキャッシュ | ファイルの読み書きをメモリに溜める仕組み・「空きメモリが少ない」の読み方 |
| 2 | （未執筆）`02-…` 回収と swap | reclaim・dirty ページの書き戻し・swap |
| 3 | （未執筆）`03-…` OOM killer | 発動の条件・殺すプロセスの選び方・oom_score_adj |

## コンテナとの繋がり

コンテナのメモリ上限は cgroup の memory.max で、超えると cgroup 単位の OOM kill（Kubernetes の OOMKilled）になる。全体の対応は [Linux・コンテナ・Kubernetes の繋がり](../../../infra/container/linux-container-k8s/README.md) にまとめている。
