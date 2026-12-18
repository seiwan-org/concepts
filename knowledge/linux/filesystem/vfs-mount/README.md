---
authors: [seiwan]
created: 2026-12-17
updated: 2026-12-17
---

# VFS とマウント

ディスク上の形式が違っても同じ操作でファイルを扱える仕組みと、マウントでファイルの木を組み立てる仕組みを学ぶ。コマンドの使い方ではなく、仕組みを学ぶ。

## 読む順番

本文は未執筆。章立ての予定:

| 順番 | ドキュメント | 内容 |
| --- | --- | --- |
| 1 | （未執筆）`01-…` VFS | inode・dentry・ファイルシステムの差を吸収する層・リンク |
| 2 | （未執筆）`02-…` マウント | マウントの木・bind mount・tmpfs・伝播 |
| 3 | （未執筆）`03-…` ルートの差し替えと重ね合わせ | chroot / pivot_root・overlayfs |

## コンテナとの繋がり

コンテナのルートファイルシステムはイメージ層を overlayfs で重ね、pivot_root で差し替えたもの。ボリュームは bind mount。全体の対応は [Linux・コンテナ・Kubernetes の繋がり](../../../infra/container/linux-container-k8s/README.md) にまとめている。
