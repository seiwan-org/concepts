import { afterAll, afterEach, describe, expect, test, vi } from 'vitest'

function sleep(ms) {
  return new Promise(resolve => setTimeout(resolve, ms))
}

function createWorker(enabled = true) {
  const queue = new Set()
  const completed = new Set()
  return {
    queue,
    enqueueJob(jobId) {
      if (!enabled) return
      queue.add(jobId)
      setTimeout(() => {
        queue.delete(jobId)
        completed.add(jobId)
      }, 80)
    },
    getStatus(jobId) {
      if (completed.has(jobId)) return 'completed'
      return queue.has(jobId) ? 'queued' : 'missing'
    },
  }
}

function waitForCompletion(worker, jobId, options) {
  return vi.waitFor(() => {
    expect(worker.getStatus(jobId), 'ジョブがまだ完了していない').toBe('completed')
  }, options)
}

describe('01 固定 sleep', () => {
  test.each([['fast', 5], ['slow', 120]])('01.before.%s', async (_speed, jobDelay) => {
    const saveResult = vi.fn()
    const completion = sleep(jobDelay).then(saveResult)
    try {
      await sleep(30)
      expect(saveResult, '固定 sleep の終了時点で未保存').toHaveBeenCalledOnce()
    } finally {
      await completion
    }
  })

  test.each([['fast', 5], ['slow', 120]])('01.after.%s', async (_speed, jobDelay) => {
    const saveResult = vi.fn()
    const completion = sleep(jobDelay).then(saveResult)
    await completion
    expect(saveResult).toHaveBeenCalledOnce()
  })
})

describe('02 Before 復元漏れ', () => {
  afterAll(() => {
    vi.useRealTimers()
  })

  test('02.before.fake', () => {
    vi.useFakeTimers()
    const callback = vi.fn()
    setTimeout(callback, 100)
    vi.advanceTimersByTime(100)
    expect(callback).toHaveBeenCalledOnce()
  })

  test('02.before.next', async () => {
    await sleep(10)
  }, 300)
})

describe('02 After 復元を afterEach に登録', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  test('02.after.fake', () => {
    vi.useFakeTimers()
    const callback = vi.fn()
    setTimeout(callback, 100)
    vi.advanceTimersByTime(100)
    expect(callback).toHaveBeenCalledOnce()
  })

  test('02.after.next', async () => {
    await sleep(10)
    expect(vi.isFakeTimers()).toBe(false)
  })
})

describe('03 タイマーで解決する Promise', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  function finishAfterDelay() {
    return sleep(100).then(() => 'done')
  }

  test('03.before.await', async () => {
    vi.useFakeTimers()
    const result = await finishAfterDelay()
    await vi.advanceTimersByTimeAsync(100)
    expect(result).toBe('done')
  }, 300)

  test('03.after.advance', async () => {
    vi.useFakeTimers()
    const onFinished = vi.fn()
    const completion = finishAfterDelay().then(onFinished)
    await vi.advanceTimersByTimeAsync(99)
    expect(onFinished).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(1)
    expect(onFinished).toHaveBeenCalledExactlyOnceWith('done')
    await completion
  })
})

describe('04 最初から成立する条件', () => {
  test('04.before.false-positive', async () => {
    const worker = createWorker(false)
    worker.enqueueJob('job-1')
    await vi.waitFor(() => expect(worker.queue.size).toBe(0))
    // 再現用の確認。キューのアサーションはジョブがない状態でも通る。
    expect(worker.getStatus('job-1')).toBe('missing')
  })

  test('04.after.detects-broken-worker', async () => {
    const worker = createWorker(false)
    worker.enqueueJob('job-1')
    await expect(waitForCompletion(worker, 'job-1', { timeout: 100 }))
      .rejects.toThrow('ジョブがまだ完了していない')
  })

  test('04.after.completes', async () => {
    const worker = createWorker()
    worker.enqueueJob('job-1')
    await waitForCompletion(worker, 'job-1', { timeout: 2_000 })
  })
})

describe('05 ポーリングの待機時間', () => {
  test('05.before.short', async () => {
    const worker = createWorker()
    worker.enqueueJob('job-1')
    await waitForCompletion(worker, 'job-1', { interval: 50, timeout: 30 })
  })

  test('05.after.enough', async () => {
    const worker = createWorker()
    worker.enqueueJob('job-1')
    await waitForCompletion(worker, 'job-1', { interval: 50, timeout: 2_000 })
  })
})
