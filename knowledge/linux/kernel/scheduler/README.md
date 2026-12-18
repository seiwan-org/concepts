---
authors: [seiwan]
created: 2026-12-17
updated: 2026-12-17
---

# スケジューラと CPU 時間

複数のプロセスが CPU をどう分け合うか、CPU が「足りない」とはどういう状態かを学ぶ。コマンドの使い方ではなく、仕組みを学ぶ。

## 読む順番

本文は未執筆。章立ての予定:

| 順番 | ドキュメント | 内容 |
| --- | --- | --- |
| 1 | （未執筆）`01-…` スケジューラの基本 | 実行可能キュー・タイムスライス・コンテキストスイッチ |
| 2 | （未執筆）`02-…` 公平に分ける仕組み | EEVDF / CFS・nice と重み・マルチコア |
| 3 | （未執筆）`03-…` CPU の負荷を読む | 使用率・load average・待ち時間 |

## コンテナとの繋がり

Kubernetes の CPU requests は cgroup の重み、limits は cgroup の上限（スロットリング）になる。全体の対応は [Linux・コンテナ・Kubernetes の繋がり](../../../infra/container/linux-container-k8s/README.md) にまとめている。
