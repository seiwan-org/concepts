# linux/memory

[Linux](../README.md)の単元「メモリ」。上から順に読む。

<!-- 一覧は curriculum.yaml（生成コピー）から `just index` で生成する。手で編集しない -->
<!-- topics:start -->
| 順 | トピック | 内容 | 前提 |
| --- | --- | --- | --- |
| 1 | [virtual-memory](virtual-memory/README.md) | 仮想メモリ（アドレス空間・ページとページテーブル・ページフォルト・mmap・共有ライブラリ・Copy-on-Write・RSS / VSZ の意味） | `concepts/linux/kernel/process` |
| 2 | [page-cache-oom](page-cache-oom/README.md) | ページキャッシュとメモリ不足（ページキャッシュ・回収（reclaim）・swap・「空きメモリ」の読み方・OOM killer の選び方） | — |
<!-- topics:end -->
