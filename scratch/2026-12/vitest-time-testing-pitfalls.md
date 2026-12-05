---
author: Se4ki6
date: 2026-12-05
status: done
---

# Vitest と Node.js で時間を扱うテストの落とし穴

CI でだけ落ちる、後続のテストが止まる、処理が壊れてもテストが通る。こうした症状を、何が処理の完了を知らせるか、どの時計がタイマーを動かすか、どの状態を確認するかで調べた。以下の `waitFor` は Vitest の `vi.waitFor` を指す。

各コード例の `-` は変更前、`+` は変更後。

[5 ケースを Node.js と Vitest で実行する CI 再現例](../../examples/vitest-time-ci/README.md)

GitHub Actions では 15 テストを実行し、想定どおり 4 件が失敗、11 件が成功した。固定 sleep は処理に 5 ms をかけたケースで通り、120 ms のケースで落ちた。キューが最初から空の例では、ワーカーを無効にしても Before が通ることを確認した。After は全件成功した。 [CI の実行概要](https://github.com/seiwan-org/concepts/actions/runs/47484000393)

| テストしたいこと | 確認方法 |
| --- | --- |
| 非同期処理の完了 | 完了を表す Promise やイベントを待つ |
| デバウンス、リトライ間隔、期限切れ | fake timers を進め、境界の前後を確認する |
| 別プロセスにある状態が反映されること | 実タイマーで、対象を絞ったアサーションをポーリングする |

## 1. 固定の sleep を挟むと CI でだけ落ちる

**ユースケース**　非同期ジョブが処理結果を保存することを確かめる。

**What（起きること）**　ローカルでは結果が読めるが、CI では保存前に `readResult(jobId)` を呼んでしまうことがある。

**Why（原因）**　`sleep(100)` が終わる時点と、ジョブの I/O が終わる時点は別々に決まる。Node.js のタイマーでも、コールバックの正確な実行時刻や順序は保証されない。 [Node.js の `setTimeout`](https://nodejs.org/api/timers.html#settimeoutcallback-delay-args)

**How（対策）**　結果の保存後に解決する `startJob(jobId)` を `await` してから、結果を読む。受付時に解決する Promise しかない場合は、処理を開始する前に完了イベントを購読するか、ジョブ ID を指定して完了状態をポーリングする。

```diff
 test('ジョブの結果が保存される', async () => {
-  void startJob(jobId)
-  await sleep(100)
+  await startJob(jobId)
   expect(await readResult(jobId)).toEqual({ status: 'completed' })
 })
```

（メモ）
ここで言いたいのは、**「100 ms 待った」ことは「ジョブが終わった」ことを意味しない**ということです。

```js
startJob()       // 時間のかかる処理を開始する
await sleep(100) // 約100 ms後まで待つ
expect(result).toBeDefined()
```

`startJob()` が結果を保存するまで300 msかかると、`sleep(100)` が終わった時点ではジョブがまだ動いています。逆に、ジョブが40 msで終わるなら、100 ms待った時点ではすでに完了しています。sleep の時間とジョブの所要時間は、互いに連動していません。

さらに Node.js のタイマーは「指定した時間ちょうどに必ず実行する」という予約ではありません。指定時間を経過したあと、イベントループがタイマーのコールバックを実行できるタイミングで呼ばれます。処理が立て込んでいれば、実行は遅れることがあります。[Node.js のタイマー仕様](https://nodejs.org/api/timers.html#scheduling-timers)

ジョブの完了を確かめたいテストでは、固定時間を待つ代わりに、ジョブの完了で解決する Promise を待ちます。

```js
await startJob()
expect(result).toBeDefined()
```

この例は `startJob()` が処理完了後に解決する場合です。受付だけで解決する関数なら、完了イベントやジョブの状態を待ちます。


## 2. fake timers の復元漏れで後続テストが止まる

**ユースケース**　遅延コールバックのテストでは fake timers を使い、同じファイルにある別のテストでは実タイマーを使う。

**What（起きること）**　後続のテストは単体では通るが、先行テストの失敗後に続けて実行すると、タイマーを待ったまま止まることがある。

**Why（原因）**　アサーションが例外を投げると、テスト末尾の `vi.useRealTimers()` に届かない。手動で進める fake timers が残り、後続の `setTimeout` や `setInterval` も仮想時計に登録される。Vitest は既定でファイル間を隔離するため、別ファイルまで影響する場合は `isolate: false` など、実行環境を共有する設定を確認する。 [Vitest の `isolate`](https://vitest.dev/config/isolate)

**How（対策）**　fake timers を使うファイルや `describe` の `afterEach` で `vi.useRealTimers()` を呼ぶ。未実行の仮想タイマーは復元時に破棄されるため、確認したいコールバックはテスト本体で時計を進めて検証する。 [Vitest の `afterEach`](https://vitest.dev/api/hooks.html#aftereach) · [`vi.useRealTimers`](https://vitest.dev/api/vi.html#vi-userealtimers)

```diff
-import { expect, test, vi } from 'vitest'
+import { afterEach, expect, test, vi } from 'vitest'
+
+afterEach(() => {
+  vi.useRealTimers()
+})

 test('100 ms 後にコールバックを呼ぶ', () => {
   vi.useFakeTimers()
   const callback = vi.fn()
   setTimeout(callback, 100)

   vi.advanceTimersByTime(100)
   expect(callback).toHaveBeenCalledTimes(1)
-  vi.useRealTimers()
 })
```

（メモ）
（この例で fake timers を使うのは、100 msの実時間を待たずに、コールバックが呼ばれる前後を確認できるから）
- vi.useFakeTimers() は、`setTimeout` などを仮想タイマーに切り替えます。
- vi.useRealTimers() は、元の実タイマーに戻します。
この例ではテスト中に仮想タイマーを使い、終わったら afterEach で実タイマーへ戻しています。テスト本体で後片付けすると、途中のアサーションが失敗したときに戻す行まで実行されないことがあるため、後片付けをフックに任せています。


## 3. fake timers の中で Promise が解決しない

**ユースケース**　100 ms の遅延後に解決する Promise を、実時間の経過を待たずに検証する。

**What（起きること）**　テストが `await finishAfterDelay()` で止まり、その次のアサーションまで進まない。

**Why（原因）**　Promise を解決するのは `setTimeout` のコールバック。手動モードでは時計を進めるまでそのコールバックが動かず、先に `await` すると時計を進める行にも届かない。`Promise.resolve()` のようにタイマーを経由せず解決する処理は続行できる。

**How（対策）**　処理を開始して Promise を保持する。時計を 99 ms 進めた時点では未完了、さらに 1 ms 進めた時点では完了と確認し、そのあとで Promise を `await` する。

```diff
 import { afterEach, expect, test, vi } from 'vitest'

 afterEach(() => {
   vi.useRealTimers()
 })

 function finishAfterDelay() {
   return new Promise(resolve => setTimeout(() => resolve('done'), 100))
 }

 test('100 ms 経過してから完了する', async () => {
   vi.useFakeTimers()
-  const result = await finishAfterDelay()
-  await vi.advanceTimersByTimeAsync(100)
-  expect(result).toBe('done')
+  const onFinished = vi.fn()
+  const completion = finishAfterDelay().then(onFinished)
+
+  await vi.advanceTimersByTimeAsync(99)
+  expect(onFinished).not.toHaveBeenCalled()
+
+  await vi.advanceTimersByTimeAsync(1)
+  expect(onFinished).toHaveBeenCalledExactlyOnceWith('done')
+  await completion
 })
```

（メモ）
この変更では、**Promise が解決するまで待つ順序**と、**100 msの境界で完了するか**を確認しています。

変更前は次の順序です。

1. `finishAfterDelay()` がタイマーを予約する。
2. `await` が、そのタイマーで解決する Promise を待つ。
3. しかし fake timer の時計は自動では進まない。
4. 時計を進める行までたどり着けず、Promise が保留されてテストがタイムアウトする。

変更後は Promise をすぐ `await` せず、`completion` として保持します。これでテストが先へ進み、fake timer の時計を操作できます。

- 99 ms進めると、`onFinished` はまだ呼ばれていない。
- さらに1 ms進めると100 msに達し、タイマーが発火する。`advanceTimersByTimeAsync` が Promise の継続処理も進めるので、`onFinished('done')` が呼ばれる。
- 最後に `await completion` して、`onFinished` を含む Promise の連鎖が終わるのを待つ。

つまり、変更後は「最終的に完了する」だけでなく、「99 msでは未完了で、100 msで完了する」ことを確かめています。

`advanceTimersByTimeAsync` は、Promise の継続処理でタイマーを登録する処理にも使える。実際のネットワークや DB の応答は別途待つ必要がある。`node:timers/promises` から import したタイマーを使う場合はモックの対象範囲も確認する。Vitest 5.1 以降には、Node 組み込みタイマーを対象に含める `fakeTimers.fakeNodeBuiltins` があり、既定は `false`。 [`vi.advanceTimersByTimeAsync`](https://vitest.dev/api/vi.html#vi-advancetimersbytimeasync) · [`fakeTimers.fakeNodeBuiltins`](https://vitest.dev/config/faketimers#faketimers-fakenodebuiltins)

## 4. waitFor の条件が最初から真で、処理を消しても通る

**ユースケース**　キューに投入した特定のジョブが、バックグラウンドのワーカーで完了することを確かめる。

**What（起きること）**　ジョブが完了していなくても、キューが空なら初回の `waitFor` でテストが通る。

**Why（原因）**　`queue.size === 0` は、投入前やワーカーがジョブを取り出した直後にも成立する。さらに、`vi.waitFor(() => queue.size === 0)` のように真偽値を返すと、`vi.waitFor` は `false` も成功として扱う。再試行するのはコールバックが例外を投げるか Promise が reject したとき。 [`vi.waitFor` と `vi.waitUntil`](https://vitest.dev/api/vi.html#vi-waitfor)

**How（対策）**　ジョブはポーリングの外で一度だけ投入し、`expect` でそのジョブ ID の状態が `completed` になるまで待つ。真偽値を返して待つ場合は `vi.waitUntil` を使う。状態遷移を検証するなら、開始前と完了後の期待値を両方書く。処理を一時的に無効にするとテストが失敗するか確かめれば、最初から成立する条件を見つけやすい。

```diff
 await enqueueJob(jobId)

-await vi.waitFor(() => {
-  expect(queue.size).toBe(0)
+await vi.waitFor(async () => {
+  expect(await getStatus(jobId)).toBe('completed')
 })
```

（メモ）
>vi.waitFor(() => queue.size === 0)` のように真偽値を返すと、`vi.waitFor` は `false` も成功として扱う。
vi.waitFor は、コールバックの戻り値が true になるまで待つ API ではなく、コールバックがエラーなく実行できるまで待つ APIだからです。
```js
await vi.waitFor(() => queue.size === 0)
```
このコールバックは、条件がまだ満たされていなくても false を返すだけで、エラーは投げません。`vi.waitFor` はそれを「確認に成功した」とみなし、`false` を返して終了します。戻り値が false でも、待機処理そのものは成功として完了する、という意味です。

## 5. waitFor のタイムアウトが短すぎる

**ユースケース**　別プロセスのワーカーが更新するジョブの状態を、結合テストでポーリングして確かめる。

**What（起きること）**　ジョブが正常に完了しても、次の確認をする前に `waitFor` の期限が来ることがある。

**Why（原因）**　初回の確認で失敗すると、`interval: 50` に対する `timeout: 30` では通常、次の定期チェックより先に期限が来る。完了を観測できる時刻は、ポーリング間隔やイベントループの負荷の分だけ実際の完了より遅れうる。既定値は間隔 50 ms、タイムアウト 1,000 ms。 [`vi.waitFor` のオプション](https://vitest.dev/api/vi.html#vi-waitfor) · [Node.js のタイマー](https://nodejs.org/api/timers.html#settimeoutcallback-delay-args)

**How（対策）**　CI で観測した完了時間と許容できる遅延を踏まえ、複数回確認できる待機時間を取る。この例では確認間隔を 50 ms に設定し、`getStatus(jobId)` が `completed` を返すまで最大 2 秒待つ。

```diff
 await vi.waitFor(
   async () => {
     expect(await getStatus(jobId)).toBe('completed')
   },
-  { interval: 50, timeout: 30 },
+  { interval: 50, timeout: 2_000 },
 )
```

`waitFor` の期限とは別に、テスト全体に `testTimeout` がある。Node.js 環境での既定は 5 秒で、待機を始める前の準備や、その後の検証にも時間が必要になる。失敗時は、最後に観測した状態やエラーを見て、処理が遅いのか、対象の状態に到達していないのかを確認する。 [Vitest の `testTimeout`](https://vitest.dev/config/testtimeout)

（メモ）
この修正は、完了を確認するまで待てる時間を30 msから2,000 msに延ばすものです。`interval: 50` はそのままなので、確認は最大50 ms間隔です。

この例のワーカーは約80 ms後にジョブを完了します。`vi.waitFor` は最初にすぐ状態を確認し、その後50 msごとに再確認します。
時刻の目安	起きること
0 ms	初回確認。状態はまだ queued
30 ms	Before の待ち時間が切れる
50 ms	次の確認予定
80 ms	ワーカーがジョブを完了
100 ms	次の確認で completed を見つける


Before は次の確認が来る前にタイムアウトします。After は完了状態を確認できるまで待てるので成功します。2,000 msは待つ長さを固定する値ではなく、完了を待つ上限です。

## 待機 API を調べるときのメモ

`vi.waitFor` は fake timers が有効な場合、確認のたびに仮想時計を `interval` 分進める。デバウンスなどの境界を確認するテストでは、上の例のように時計を明示的に進めると、どの時点で検証したかが分かる。Testing Library にも同名の `waitFor` があり、値を返すだけでは再試行されない点は共通する。fake timers と組み合わせる場合は、import 元と採用バージョンの挙動を確認する。 [Vitest の `vi.waitFor`](https://vitest.dev/api/vi.html#vi-waitfor) · [Testing Library の `waitFor`](https://testing-library.com/docs/dom-testing-library/api-async/#waitfor)
