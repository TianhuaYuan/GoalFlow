import { describe, expect, it } from 'vitest'
import { parseThink, feedThinkChunk, type ThinkState } from './ChatBox'

describe('parseThink', () => {
  it('抽离完整的 think 块', () => {
    const { thinking, body } = parseThink('<think>内部推理</think>这是正文')
    expect(thinking).toBe('内部推理')
    expect(body).toBe('这是正文')
  })

  it('无 think 块时全文为正文', () => {
    const { thinking, body } = parseThink('纯正文没有推理')
    expect(thinking).toBe('')
    expect(body).toBe('纯正文没有推理')
  })

  it('未闭合 think 标签时内容归入推理区', () => {
    const { thinking, body } = parseThink('<think>未闭合')
    expect(thinking).toBe('未闭合')
    expect(body).toBe('')
  })

  it('多个 think 块拼接', () => {
    const { thinking, body } = parseThink('<think>A</think>正文1<think>B</think>正文2')
    expect(thinking).toBe('A\n\nB')
    expect(body).toBe('正文1正文2')
  })
})

describe('feedThinkChunk（流式增量）', () => {
  const empty: ThinkState = { pending: '', mode: 'body', thinking: '', body: '' }

  it('增量喂入完整 think 块', () => {
    let s = empty
    for (const chunk of ['<thi', 'nk>推理', '</think>', '正文']) {
      s = feedThinkChunk(s, chunk)
    }
    expect(s.mode).toBe('body')
    expect(s.thinking).toBe('推理')
    expect(s.body).toBe('正文')
  })

  it('未闭合标签保留在缓冲不误入正文', () => {
    let s = empty
    s = feedThinkChunk(s, '前缀<thi')
    expect(s.body).toBe('前缀')
    expect(s.pending).toBe('<thi')
  })

  it('无 think 的普通文本直接归正文', () => {
    let s = empty
    s = feedThinkChunk(s, '普通文本')
    expect(s.mode).toBe('body')
    expect(s.body).toBe('普通文本')
  })
})

describe('useAutoScroll 滚动锁定', () => {
  it('用户上滚时置位 userHasScrolled', async () => {
    const { useAutoScroll } = await import('../hooks/useAutoScroll')
    const { renderHook, act } = await import('@testing-library/react')

    const { result } = renderHook(() => useAutoScroll<HTMLDivElement>())
    // ref 指向 mock 容器
    const container = { scrollHeight: 100, scrollTop: 10, clientHeight: 50 } as HTMLDivElement
    ;(result.current.ref as { current: HTMLDivElement | null }).current = container

    act(() => result.current.handleScroll())
    expect(result.current.userHasScrolled).toBe(true)
  })

  it('滚动到底部不置位', async () => {
    const { useAutoScroll } = await import('../hooks/useAutoScroll')
    const { renderHook, act } = await import('@testing-library/react')

    const { result } = renderHook(() => useAutoScroll<HTMLDivElement>())
    const container = { scrollHeight: 100, scrollTop: 50, clientHeight: 50 } as HTMLDivElement
    ;(result.current.ref as { current: HTMLDivElement | null }).current = container

    act(() => result.current.handleScroll())
    expect(result.current.userHasScrolled).toBe(false)
  })
})
