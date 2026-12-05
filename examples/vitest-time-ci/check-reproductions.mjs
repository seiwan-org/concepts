import { appendFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { startVitest } from 'vitest/node'

const expectedFailures = new Map([
  ['01.before.slow', '固定 sleep の終了時点で未保存'],
  ['02.before.next', 'Test timed out'],
  ['03.before.await', 'Test timed out'],
  ['05.before.short', 'ジョブがまだ完了していない'],
])

const expectedPasses = [
  '01.before.fast', '01.after.fast', '01.after.slow',
  '02.before.fake', '02.after.fake', '02.after.next',
  '03.after.advance',
  '04.before.false-positive', '04.after.detects-broken-worker', '04.after.completes',
  '05.after.enough',
]

let results = []
let unhandledErrors = []
const vitest = await startVitest('test', ['timing.test.js'], {
  root: fileURLToPath(new URL('.', import.meta.url)),
  watch: false,
  reporters: ['default', {
    onTestRunEnd(modules, errors) {
      results = modules.flatMap(module => [...module.children.allTests()])
      unhandledErrors = errors
    },
  }],
})

try {
  if (unhandledErrors.length > 0) {
    throw new Error('テスト外で未処理のエラーが発生しました。')
  }

  const byTitle = new Map(results.map(test => [test.name, test.result()]))

  if (results.length !== expectedFailures.size + expectedPasses.length || byTitle.size !== results.length) {
    throw new Error('テスト件数またはテスト名が想定と異なります。')
  }

  for (const [title, message] of expectedFailures) {
    const result = byTitle.get(title)
    if (result?.state !== 'failed' || result.errors.length !== 1 || !result.errors[0].message.includes(message)) {
      throw new Error(`${title} が想定した理由で失敗していません。`)
    }
  }
  for (const title of expectedPasses) {
    if (byTitle.get(title)?.state !== 'passed') {
      throw new Error(`${title} が成功していません。`)
    }
  }

  const summary = [
    '## Vitest の時間テスト再現結果',
    '',
    '| ケース | Before | After |',
    '| --- | --- | --- |',
    '| 01 固定 sleep | 5 ms の処理は成功。120 ms の処理は保存前の検証で失敗 | 両方成功 |',
    '| 02 復元漏れ | 次のテストがタイムアウト | 復元後、次のテストが成功 |',
    '| 03 Promise の待ち順 | Promise が保留されたままタイムアウト | 99 ms と 100 ms の境界を検証 |',
    '| 04 最初から真 | ワーカー無効でも成功（偽陽性） | ワーカー無効を検出し、有効なら成功 |',
    '| 05 短いタイムアウト | 30 ms で失敗 | 最大 2,000 ms の待機で成功 |',
    '',
    `失敗 ${expectedFailures.size} 件はすべて想定どおり。成功 ${expectedPasses.length} 件。`,
    '',
  ].join('\n')

  console.log(summary)
  if (process.env.GITHUB_STEP_SUMMARY) {
    appendFileSync(process.env.GITHUB_STEP_SUMMARY, summary)
  }
  process.exitCode = 0
} finally {
  await vitest.close()
}
