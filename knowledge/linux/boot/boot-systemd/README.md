---
authors: [seiwan]
created: 2026-12-17
updated: 2026-12-17
---

# 起動の流れと systemd

電源を入れてからサービスが動き出すまでと、systemd がサービスを管理する仕組みを学ぶ。コマンドの使い方ではなく、仕組みを学ぶ。

## 読む順番

本文は未執筆。章立ての予定:

| 順番 | ドキュメント | 内容 |
| --- | --- | --- |
| 1 | （未執筆）`01-…` 起動の流れ | ファームウェア・ブートローダ・カーネル・initramfs・PID 1 |
| 2 | （未執筆）`02-…` systemd の unit | unit の種類・依存関係と順序・再起動の方針 |
| 3 | （未執筆）`03-…` サービスの管理 | cgroup でのまとめ方・停止とシグナル・journald |

## コンテナとの繋がり

systemd の「cgroup でサービスを管理し、落ちたら再起動する」は、kubelet と Kubernetes が Pod に対して行うことの1台版。全体の対応は [Linux・コンテナ・Kubernetes の繋がり](../../../infra/container/linux-container-k8s/README.md) にまとめている。
