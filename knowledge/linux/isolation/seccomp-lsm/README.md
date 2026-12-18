---
authors: [seiwan]
created: 2026-12-17
updated: 2026-12-17
---

# seccomp と LSM

namespace・cgroup・capabilities に重ねて、プロセスが「できる操作」を絞る仕組みを学ぶ。コマンドの使い方ではなく、仕組みを学ぶ。

## 読む順番

本文は未執筆。章立ての予定:

| 順番 | ドキュメント | 内容 |
| --- | --- | --- |
| 1 | （未執筆）`01-…` seccomp | システムコールの許可・拒否・no_new_privs |
| 2 | （未執筆）`02-…` LSM | AppArmor / SELinux・強制アクセス制御 |
| 3 | （未執筆）`03-…` 多層防御 | 各仕組みが防ぐもの・防げないもの |

## コンテナとの繋がり

コンテナランタイムは既定の seccomp プロファイルを当てる。Kubernetes では `seccompProfile`・`appArmorProfile` で指定する。全体の対応は [Linux・コンテナ・Kubernetes の繋がり](../../../infra/container/linux-container-k8s/README.md) にまとめている。
