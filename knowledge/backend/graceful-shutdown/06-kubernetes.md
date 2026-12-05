# Kubernetes の終了シーケンス ― Endpoints から外れるのを待つ

対象: Kubernetes にアプリをデプロイする人
ゴール: Pod が削除されてから消えるまでの流れを説明でき、「ローリングアップデートのたびに 502 が出る」原因と対策（preStop・terminationGracePeriodSeconds）を設定できるようになる

---

## 1. Pod が削除されるときの流れ

ローリングアップデート・スケールイン・`kubectl delete pod` などで Pod が削除されると、次のことが起きます。

```mermaid
sequenceDiagram
    participant API as API サーバー
    participant EP as EndpointSlice<br>コントローラー
    participant KP as kube-proxy / LB
    participant KL as kubelet
    participant C as コンテナ
    API->>API: Pod に削除の印を付ける<br>(猶予期間のカウント開始)
    par 振り分け先から外す経路
        API->>EP: Pod が終了中になった
        EP->>KP: EndpointSlice を更新
        KP->>KP: iptables などを書き換え
    and コンテナを止める経路
        API->>KL: Pod が終了中になった
        KL->>C: preStop フックを実行
        KL->>C: SIGTERM
    end
    Note over KL,C: 猶予期間を過ぎたら
    KL->>C: SIGKILL
```

ポイントは、**「振り分け先から外す」と「コンテナを止める」が別々の経路で並行して進む** ことです。両者の間に順序の保証はありません。

1. API サーバーが Pod に削除の印を付け、猶予期間（`terminationGracePeriodSeconds`、既定 30 秒）のカウントが始まる。
2. EndpointSlice コントローラーが、その Pod を Service の振り分け先から外す（EndpointSlice 上で `ready: false`・`terminating: true` になる）。各ノードの kube-proxy がそれを見てルールを書き換える。Ingress コントローラーや外部の LB も、それぞれの方法で振り分け先を更新する。
3. 並行して kubelet が preStop フックを実行し、終わったら SIGTERM を送る。
4. 猶予期間が過ぎてもコンテナが残っていれば SIGKILL を送る。

出典: [Kubernetes — Pod Lifecycle: Termination of Pods](https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/#pod-termination)

## 2. 何が問題になるか: 振り分け先から外れる前に止まる

2 の「外す経路」は、EndpointSlice の更新 → 全ノードの kube-proxy への伝播 → ルールの書き換え、と何段も経由するため、数秒かかることがあります。Ingress コントローラーやクラウドの LB が間に入ると、さらに遅れます。

一方、3 の SIGTERM はすぐ届きます。アプリが SIGTERM を受けて即座にリスナーを閉じると、

> まだ古いルールのまま振り分けてくるリクエストが、閉じたリスナーに届いて接続拒否される

という隙間ができます。これが「ローリングアップデートのたびに 502 / 接続エラーが少し出る」典型的な原因です。

```mermaid
gantt
    title SIGTERM で即座に受付を止めた場合
    dateFormat ss
    axisFormat %S秒
    tickInterval 1second
    section 振り分け
    まだ古いルールで振り分けてくる :r1, 00, 5s
    section アプリ
    受付停止・処理中を待つ :a1, 00, 3s
    終了 :a2, after a1, 1s
    section 結果
    受付停止後に届いたリクエストが落ちる :crit, x1, 00, 5s
```

0〜5 秒の間に届いたリクエストのうち、アプリが受付を止めた後のものが落ちます。

## 3. 対策: preStop で少し待つ

外れるのを待ついちばん簡単な方法は、**SIGTERM の前に数秒待つ** ことです。preStop フックは SIGTERM の前に実行されるので、ここで待ちます。

```yaml
spec:
  terminationGracePeriodSeconds: 45
  containers:
    - name: app
      lifecycle:
        preStop:
          sleep:
            seconds: 10   # 振り分け先から外れるのを待つ
```

- `sleep` アクションは Kubernetes v1.29 で入り、v1.30 からベータで既定で有効、v1.34 で GA になりました。それより古いクラスターでは `exec: {command: ["sleep", "10"]}` と書きます（イメージに `sleep` コマンドが必要。distroless などには入っていない）。
- アプリ側で「SIGTERM を受けたら数秒待ってからリスナーを閉じる」と実装しても同じ効果があります。preStop はアプリを変えずに設定だけで済むのが利点です。
- 待つ秒数は、使っている経路で外れるまでにかかる時間で決めます。kube-proxy だけなら数秒、クラウドの LB が Pod を直接ターゲットにしている場合（AWS Load Balancer Controller の IP モードなど）は LB 側の登録解除にもっとかかるので長めにします。

出典: [Kubernetes — Container Lifecycle Hooks](https://kubernetes.io/docs/concepts/containers/container-lifecycle-hooks/)、[KEP-3960 Pod lifecycle sleep action](https://github.com/kubernetes/enhancements/tree/master/keps/sig-node/3960-pod-lifecycle-sleep-action)、[Feature Gates](https://kubernetes.io/docs/reference/command-line-tools-reference/feature-gates/)

## 4. terminationGracePeriodSeconds

猶予期間は **preStop の時間も含みます**。SIGTERM を受けてからの時間ではありません。

```text
terminationGracePeriodSeconds  ≥  preStop の待ち  +  アプリの停止処理の期限  +  余裕
例:          45 秒             ≥       10 秒      +          30 秒             +  5 秒
```

- preStop が猶予期間を使い切ってもまだ終わらない場合、kubelet は 1 回だけ 2 秒の延長をしてから SIGTERM を送ります。とはいえ、その後すぐ SIGKILL が来るので、アプリには実質時間が残りません。
- 既定の 30 秒のまま preStop に 10 秒使うと、アプリに残るのは 20 秒です。アプリ側の期限（[03 章](./03-http-server.md) の Spring Boot や ASP.NET Core は既定 30 秒）と噛み合っているか確かめます。

## 5. readiness probe は止めなくてよいのか

[03 章](./03-http-server.md) で触れた「停止が始まったら readiness を失敗させる」は、Kubernetes の Service に対しては必須ではありません。Pod が削除された時点で、readiness の結果と関係なく振り分け先から外す処理が始まるからです。

ただし次の場合は意味があります。

- Kubernetes の外にある LB が、Pod のヘルスチェックを見て振り分けを決めている。
- サービスメッシュやライブラリ側のクライアント負荷分散が、ヘルスチェックを見ている。

## 6. サイドカーとの順番

Pod にサイドカー（サービスメッシュのプロキシ、ログ転送など）がいる場合、**サイドカーが先に止まる** と、アプリの停止処理（DB への最後の書き込み、ログの送信）がネットワークに出られなくなります。

- ネイティブサイドカー（`initContainers` に `restartPolicy: Always` を付けたもの。v1.29 から既定で有効、v1.33 で GA）は、メインのコンテナが止まった **後** に止まります。
- それより前の、普通のコンテナとして並べたサイドカーは、メインのコンテナと同時に SIGTERM を受けます。サイドカー側で「メインが終わるまで待つ」設定（Istio の `EXIT_ON_ZERO_ACTIVE_CONNECTIONS` など）が必要になります。

出典: [Kubernetes — Sidecar Containers](https://kubernetes.io/docs/concepts/workloads/pods/sidecar-containers/)

## 7. ローリングアップデートの設定

止め方と合わせて、新しい Pod の立ち上げ方も整えると、デプロイ中のエラーがなくなります。

- **readinessProbe を設定する**: 新しい Pod が本当に受け付けられるようになってから振り分け先に入れる。これがないと、起動途中の Pod にリクエストが来る。
- **maxUnavailable / maxSurge**: 古い Pod を止める前に新しい Pod を立てる（`maxSurge: 1, maxUnavailable: 0`）と、台数が減る時間がなくなる。
- **PodDisruptionBudget**: ノードのメンテナンス（`kubectl drain`）で一度に止まる Pod の数を制限する。

## 8. 確かめ方

- 負荷をかけながら（`hey`・`k6`・`vegeta` など）`kubectl rollout restart deployment/<名前>` を実行し、エラー率が 0 か見る。
- `kubectl get pod <名前> -o jsonpath='{.status.containerStatuses[*].lastState}'` で前回の終了理由と終了コードを見る。137 なら SIGKILL されている。
- `kubectl get endpointslices -l kubernetes.io/service-name=<Service名> -w` で、Pod を消したときに `terminating` になるまでの時間を見る。
