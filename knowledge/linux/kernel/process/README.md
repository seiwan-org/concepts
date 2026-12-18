---
authors: [seiwan]
created: 2026-12-17
updated: 2026-12-17
---

# プロセスとスレッド

実行中のプログラムをカーネルがどう表し、どう生み出し、どう片付けるかを学ぶ。コマンドの使い方ではなく、仕組みを学ぶ。

## 読む順番

| 順番 | ドキュメント | 内容 |
| --- | --- | --- |
| 01 | [プロセスとは](./01-what-is-process.md) | task_struct・PID・アドレス空間・fd 表などプロセスが持つもの・/proc での見方 |
| 02 | [fork と exec](./02-fork-exec.md) | プロセスの生まれ方・fork で引き継ぐもの・exec で残るもの・Copy-on-Write・posix_spawn / clone |
| 03 | [終了と回収](./03-exit-and-reap.md) | 状態遷移（R / S / D / Z）・wait・ゾンビと孤児・subreaper・PID 1 の役目とコンテナの init |
| 04 | [スレッド](./04-thread.md) | clone のフラグから見たプロセスとスレッドの違い・PID と TID・シグナルと fork / exec の落とし穴・使い分け |

## コンテナとの繋がり

コンテナの最初のプロセスは PID namespace の中で PID 1 になり、ゾンビの回収とシグナルの扱いを引き受ける。全体の対応は [Linux・コンテナ・Kubernetes の繋がり](../../../infra/container/linux-container-k8s/README.md) にまとめている。
