---
authors: [seiwan]
created: 2026-12-17
updated: 2026-12-17
---

# 仮想ネットワークと netfilter

1台のマシンの中に仮想的なネットワークを組む仕組みと、パケットを書き換え・振り分ける仕組みを学ぶ。コマンドの使い方ではなく、仕組みを学ぶ。

## 読む順番

本文は未執筆。章立ての予定:

| 順番 | ドキュメント | 内容 |
| --- | --- | --- |
| 1 | （未執筆）`01-…` 仮想ネットワーク機器 | network namespace・veth・bridge・ルーティング |
| 2 | （未執筆）`02-…` netfilter | フック・iptables / nftables・conntrack |
| 3 | （未執筆）`03-…` NAT とポート公開 | SNAT / DNAT・ポートフォワード |

## コンテナとの繋がり

Docker のブリッジネットワークや Kubernetes の Service（kube-proxy）は veth・bridge・netfilter の組み合わせ。全体の対応は [Linux・コンテナ・Kubernetes の繋がり](../../../infra/container/linux-container-k8s/README.md) にまとめている。
