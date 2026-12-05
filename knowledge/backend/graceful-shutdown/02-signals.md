# シグナルとプロセス ― 停止の合図はどう届くか

対象: グレースフルシャットダウンを実装する人。特にコンテナでアプリを動かす人
ゴール: SIGTERM と SIGKILL の違いを説明でき、「コンテナでシグナルがアプリに届かない」問題を見つけて直せるようになる

---

## 1. 停止に使うシグナル

Unix 系 OS では、プロセスを止めるときに **シグナル** を送ります。停止に関わるのは主に次の3つです。

| シグナル | 番号 | 送られる場面 | アプリで捕まえられるか |
| --- | --- | --- | --- |
| SIGTERM | 15 | 基盤（Docker・Kubernetes・ECS・systemd）が止めるとき。`kill <pid>` の既定 | できる |
| SIGINT | 2 | ターミナルで Ctrl+C を押したとき | できる |
| SIGKILL | 9 | 猶予が切れたときの強制終了。`kill -9` | **できない** |

- **SIGTERM が「グレースフルに止まって」の合図** です。アプリはこれを捕まえて 01 章の4段階を始めます。
- 開発中は Ctrl+C（SIGINT）で止めることが多いので、**SIGTERM と SIGINT の両方** を同じ処理につなぐのが定番です。
- SIGKILL はカーネルがプロセスを即座に消すので、アプリには何もできません。基盤は「SIGTERM を送る → 猶予を待つ → まだ生きていれば SIGKILL」という順で止めます。

```mermaid
sequenceDiagram
    participant Base as 基盤
    participant App as アプリ
    Base->>App: SIGTERM
    Note over App: 4段階を実行<br>(猶予期間内に終わらせる)
    alt 猶予内に終了
        App-->>Base: exit 0
    else 猶予切れ
        Base->>App: SIGKILL (後片付けは飛ぶ)
    end
```

猶予の既定値は基盤ごとに違います。

| 基盤 | 既定の猶予 | 設定 |
| --- | --- | --- |
| `docker stop` | 10 秒 | `--timeout`（`-t`） |
| Kubernetes | 30 秒 | `terminationGracePeriodSeconds`（[06 章](./06-kubernetes.md)） |
| Amazon ECS | 30 秒 | `stopTimeout`（[07 章](./07-cloud.md)） |
| Azure Container Apps | 30 秒 | `terminationGracePeriodSeconds`（[07 章](./07-cloud.md)） |
| systemd | 90 秒 | `TimeoutStopSec` |

出典: [docker container stop](https://docs.docker.com/reference/cli/docker/container/stop/)、[systemd.service](https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html)

### 終了コード

- 正常に後片付けを終えたら **0** で抜けます。
- シグナルで殺されたプロセスは `128 + シグナル番号` の終了コードとして報告されるのが慣例です（SIGTERM なら 143、SIGKILL なら 137）。ログやコンテナの状態に 137 が並んでいたら「猶予内に終わらず SIGKILL された」か「OOM Kill された」のどちらかを疑います。

## 2. アプリでのシグナルの受け取り方

言語ごとに書き方は違いますが、形は同じです。「シグナルを待つ → 来たら停止処理を始める」。

```go
// Go
ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGTERM, os.Interrupt)
defer stop()
<-ctx.Done() // シグナルが来るまで待つ
shutdown()
```

```js
// Node.js
for (const sig of ["SIGTERM", "SIGINT"]) {
  process.once(sig, () => shutdown());
}
```

```python
# Python (asyncio)
loop = asyncio.get_running_loop()
for sig in (signal.SIGTERM, signal.SIGINT):
    loop.add_signal_handler(sig, lambda: stop_event.set())
```

注意点:

- **シグナルハンドラの中で重い処理をしない**。ハンドラではフラグを立てる・チャネルに送る程度にとどめ、本体の処理は通常のコードで行います（C などでは、ハンドラ内で安全に呼べる関数が限られるため）。
- **2回目のシグナル** の扱いを決めておく。1回目でグレースフルに止め始め、2回目の Ctrl+C なら即座に終了する、という作りにすると開発中に便利です。
- Web フレームワークやアプリケーションサーバーの多くは、SIGTERM を受けてグレースフルに止まる仕組みを **最初から持っています**（Spring Boot、ASP.NET Core、uvicorn、gunicorn、Puma など）。自分でハンドラを書く前に、使っている基盤の設定を確かめます（[03 章](./03-http-server.md)）。

## 3. コンテナの落とし穴: PID 1 問題

コンテナの中で最初に起動したプロセスは **PID 1** になります。PID 1 は Linux で特別扱いされるため、いくつかの問題が起きます。

### 問題1: シェルが PID 1 になってシグナルを転送しない

Dockerfile の `CMD` / `ENTRYPOINT` には2つの書き方があります。

```dockerfile
# shell 形式: /bin/sh -c "node server.js" として起動される
CMD node server.js

# exec 形式: node が直接起動される
CMD ["node", "server.js"]
```

shell 形式では **`/bin/sh` が PID 1** になり、アプリはその子プロセスになります。`docker stop` の SIGTERM は PID 1 のシェルに届きますが、シェルは子プロセスに転送しません。結果、アプリは SIGTERM を知らないまま猶予が切れ、SIGKILL で殺されます。

```mermaid
flowchart TB
    subgraph bad["shell 形式"]
        b1["PID 1: /bin/sh"] -->|"転送しない"| b2["PID 7: node"]
    end
    subgraph good["exec 形式"]
        g1["PID 1: node"]
    end
    sig1["SIGTERM"] --> b1
    sig2["SIGTERM"] --> g1
```

**対策**: exec 形式で書く。起動スクリプトが必要なら、最後の行で `exec` を使ってアプリにプロセスを置き換えます。

```sh
#!/bin/sh
# 準備処理 …
exec node server.js   # シェルが node に置き換わり、node が PID 1 になる
```

`npm start` などのパッケージマネージャー経由の起動も、間にプロセスが挟まりシグナルの扱いが分かりにくくなるため、本番のコンテナでは避けてランタイムを直接起動するのが無難です。

出典: [Dockerfile reference — Shell and exec form](https://docs.docker.com/reference/dockerfile/#shell-and-exec-form)

### 問題2: PID 1 にはシグナルの既定動作がない

普通のプロセスは、SIGTERM のハンドラを登録していなければ既定動作で終了します。ところが **PID 1 は、ハンドラを登録していないシグナルを無視** します。つまり、ハンドラを書いていないアプリを PID 1 で動かすと、SIGTERM で止まらず、毎回猶予いっぱい待ってから SIGKILL されます（デプロイが毎回30秒遅い、という症状で気づくことが多い）。

### 問題3: ゾンビプロセスが回収されない

PID 1 は、親を失った孫プロセス（孤児）を引き取り、終了したら回収（`wait`）する役目を持ちます。アプリがその役目を果たさないと、子プロセスを起動する作りのアプリでゾンビプロセスが溜まります。

### 対策: 小さな init を PID 1 に置く

問題2と3は、シグナルの転送とゾンビの回収だけを行う小さな init プロセスを PID 1 に置けば解決します。

| 方法 | 書き方 |
| --- | --- |
| Docker の `--init` | `docker run --init ...`（Docker が tini を PID 1 に挟む） |
| tini を同梱 | `ENTRYPOINT ["/sbin/tini", "--"]` + `CMD ["node", "server.js"]` |
| dumb-init を同梱 | `ENTRYPOINT ["dumb-init", "--"]` |

Kubernetes では `docker run --init` に当たる設定が無いので、必要ならイメージに tini などを入れます。

出典: [krallin/tini](https://github.com/krallin/tini)

## 4. 停止シグナルを変える

アプリによっては SIGTERM 以外のシグナルでグレースフルに止まるものがあります（例: nginx は SIGQUIT でグレースフル停止、SIGTERM では即停止）。その場合は送るシグナルを変えます。

- Dockerfile の `STOPSIGNAL SIGQUIT`
- Kubernetes では v1.33 でコンテナごとに停止シグナルを指定する機能がアルファとして入った（`lifecycle.stopSignal`）

出典: [nginx — Controlling nginx](https://nginx.org/en/docs/control.html)、[Kubernetes — Container Lifecycle Hooks](https://kubernetes.io/docs/concepts/containers/container-lifecycle-hooks/)

## 5. 確かめ方

- コンテナの中で `ps -o pid,comm` を見て、PID 1 がアプリ（または tini）になっているか確かめる。
- `docker stop` にかかった時間を測る。猶予（既定10秒）ぴったりかかるなら、SIGTERM が効いていない。
- `docker inspect -f '{{.State.ExitCode}}' <container>` で終了コードを見る。0 なら自分で抜けている、137 なら SIGKILL された。
