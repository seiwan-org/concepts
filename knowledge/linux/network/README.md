# linux/network

[Linux](../README.md)の単元「ネットワーク」。上から順に読む。

<!-- 一覧は curriculum.yaml（生成コピー）から `just index` で生成する。手で編集しない -->
<!-- topics:start -->
| 順 | トピック | 内容 | 前提 |
| --- | --- | --- | --- |
| 1 | [socket-stack](socket-stack/README.md) | ソケットとネットワークスタック（ソケットと fd・TCP の状態とバックログ・カーネル内のパケットの通り道・ポートと bind・ループバック） | `concepts/linux/filesystem/file-descriptor` |
| 2 | [virtual-network](virtual-network/README.md) | 仮想ネットワークと netfilter（network namespace・veth・bridge・ルーティング・netfilter / iptables / nftables・NAT・コンテナ間通信の実体） | `concepts/linux/isolation/namespace` |
<!-- topics:end -->
