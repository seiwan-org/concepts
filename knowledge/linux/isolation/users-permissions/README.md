---
authors: [seiwan]
created: 2026-12-17
updated: 2026-12-17
---

# ユーザーと権限

Linux が「誰が何をしてよいか」を決める仕組みと、root の特別扱いを分割する仕組みを学ぶ。コマンドの使い方ではなく、仕組みを学ぶ。

## 読む順番

本文は未執筆。章立ての予定:

| 順番 | ドキュメント | 内容 |
| --- | --- | --- |
| 1 | （未執筆）`01-…` UID / GID とパーミッション | プロセスの資格情報・ファイルの権限の判定 |
| 2 | （未執筆）`02-…` setuid と権限の昇格 | setuid / setgid・sudo の仕組み |
| 3 | （未執筆）`03-…` capabilities | root の権限を細かく分ける仕組み |

## コンテナとの繋がり

コンテナの root は既定で capabilities を絞った root。`runAsNonRoot`・`capabilities.drop` はこの仕組みの設定。全体の対応は [Linux・コンテナ・Kubernetes の繋がり](../../../infra/container/linux-container-k8s/README.md) にまとめている。
