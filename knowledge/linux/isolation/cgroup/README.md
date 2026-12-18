---
authors: [seiwan]
created: 2026-12-17
updated: 2026-12-17
---

# cgroup

プロセスの集まりに対して「使える量」を制限・計測するカーネルの機能を学ぶ。コマンドの使い方ではなく、仕組みを学ぶ。

## 読む順番

本文は未執筆。章立ての予定:

| 順番 | ドキュメント | 内容 |
| --- | --- | --- |
| 1 | （未執筆）`01-…` cgroup v2 の木 | 階層・コントローラ・プロセスの所属 |
| 2 | （未執筆）`02-…` CPU とメモリの制御 | cpu.weight / cpu.max・memory.max / memory.high・OOM |
| 3 | （未執筆）`03-…` そのほかの制御と管理 | io・pids・systemd による cgroup の管理 |

## コンテナとの繋がり

Kubernetes の requests / limits と QoS クラスは cgroup の設定に変換される。全体の対応は [Linux・コンテナ・Kubernetes の繋がり](../../../infra/container/linux-container-k8s/README.md) にまとめている。
