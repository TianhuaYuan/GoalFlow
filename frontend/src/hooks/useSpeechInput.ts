import { useCallback, useEffect, useRef, useState } from 'react'

/* ---------- Web Speech API 语音输入 hook ----------
 * 原生浏览器 Web Speech API（SpeechRecognition），无第三方依赖。
 * 参考 MDN SpeechRecognition 指南：lang=zh-CN、interimResults=true、
 * continuous=false（单段语音，静音后自动结束）；TS 无内置类型，
 * 文件内定义最小 interface 规避 @types/dom-speech-recognition 依赖。
 * Chrome/Edge 走 webkitSpeechRecognition 前缀；Firefox/Safari 不支持时
 * 返回 supported=false，由调用方禁用入口。 */

interface SpeechRecognitionLike {
  lang: string
  continuous: boolean
  interimResults: boolean
  onresult: ((
    event: { results: ArrayLike<{ isFinal: boolean; [i: number]: { transcript: string } }> },
  ) => void) | null
  onerror: ((event: { error?: string }) => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
  abort: () => void
}

type SpeechRecognitionCtor = new () => SpeechRecognitionLike

/** 取浏览器语音识别构造器：标准名优先，Chrome/Edge 回退 webkit 前缀。 */
function getCtor(): SpeechRecognitionCtor | null {
  if (typeof window === 'undefined') return null
  const w = window as unknown as {
    SpeechRecognition?: SpeechRecognitionCtor
    webkitSpeechRecognition?: SpeechRecognitionCtor
  }
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null
}

/** 把 SpeechRecognitionErrorCode 映射为可读中文提示。 */
function errorMessage(code?: string): string {
  switch (code) {
    case 'not-allowed':
    case 'service-not-allowed':
      return '麦克风权限被拒绝，请在浏览器地址栏允许麦克风'
    case 'no-speech':
      return '未检测到语音，请重试'
    case 'audio-capture':
      return '未找到麦克风设备'
    case 'network':
      return '语音识别服务网络错误'
    default:
      return code ? `语音识别失败（${code}）` : '语音识别失败'
  }
}

export interface SpeechInput {
  /** 当前浏览器是否支持 Web Speech API */
  supported: boolean
  /** 是否正在录音 */
  listening: boolean
  /** 最近一次错误（权限/无语音等），无错误为 null */
  error: string | null
  /** 开始录音（浏览器自动请求麦克风权限，清空上次 transcript） */
  start: () => void
  /** 结束录音（finalize 当前结果后由 onend 置 listening=false） */
  stop: () => void
  /** 清空 transcript 与 error */
  reset: () => void
  /** 已识别文本（录音中为实时 interim 预览） */
  transcript: string
}

export function useSpeechInput(): SpeechInput {
  const [supported] = useState(() => getCtor() !== null)
  const [listening, setListening] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [transcript, setTranscript] = useState('')
  const recRef = useRef<SpeechRecognitionLike | null>(null)
  const finalRef = useRef('')
  const mountedRef = useRef(true)

  /** 惰性创建识别实例（只建一次），绑定事件 handler。 */
  const ensureRec = useCallback((): SpeechRecognitionLike | null => {
    const Ctor = getCtor()
    if (!Ctor) return null
    if (!recRef.current) {
      const rec = new Ctor()
      rec.lang = 'zh-CN'
      rec.continuous = false
      rec.interimResults = true
      rec.onresult = (event) => {
        // final 段累积到 finalRef，interim 段仅用于实时预览（不落盘）
        let interim = ''
        for (let i = 0; i < event.results.length; i++) {
          const r = event.results[i]
          if (r.isFinal) {
            finalRef.current += r[0].transcript
          } else {
            interim += r[0].transcript
          }
        }
        if (mountedRef.current) setTranscript(finalRef.current + interim)
      }
      rec.onerror = (event) => {
        if (!mountedRef.current) return
        setError(errorMessage(event.error))
        setListening(false)
      }
      rec.onend = () => {
        if (mountedRef.current) setListening(false)
      }
      recRef.current = rec
    }
    return recRef.current
  }, [])

  const reset = useCallback(() => {
    finalRef.current = ''
    setTranscript('')
    setError(null)
  }, [])

  const start = useCallback(() => {
    const rec = ensureRec()
    if (!rec || listening) return
    reset()
    setListening(true)
    try {
      rec.start()
    } catch {
      if (!mountedRef.current) return
      setListening(false)
      setError('语音识别启动失败，请重试')
    }
  }, [ensureRec, listening, reset])

  const stop = useCallback(() => {
    const rec = recRef.current
    if (!rec || !listening) return
    try {
      // stop() 会 finalize 当前结果并触发 onend（由 onend 统一置 listening=false）
      rec.stop()
    } catch {
      /* 识别已结束/未开始：忽略 */
    }
  }, [listening])

  // 卸载时 abort，避免后台继续占用麦克风
  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
      recRef.current?.abort()
    }
  }, [])

  return { supported, listening, error, start, stop, reset, transcript }
}
