import { useState } from 'react'
import { PageHeader } from '../components/layout/PageHeader'

interface VaultPreview {
  diff_stat: string
  diff: string
  tier: string
  generated: boolean
  git_available: boolean
  message?: string
}

export default function Export() {
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState<string | null>(null)
  const [preview, setPreview] = useState<VaultPreview | null>(null)

  const downloadBlob = async (path: string, method: string, filename: string) => {
    setBusy(path)
    setMsg('')
    try {
      const resp = await fetch(path, { method })
      if (!resp.ok) {
        const body = await resp.json().catch(() => ({}))
        throw new Error((body as { message?: string }).message || `请求失败 (${resp.status})`)
      }
      const blob = await resp.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = filename
      a.click()
      URL.revokeObjectURL(url)
      setMsg(`已导出 ${filename}`)
    } catch (e) {
      setMsg(`导出失败：${(e as Error).message}`)
    } finally {
      setBusy(null)
    }
  }

  const generatePreview = async () => {
    setBusy('preview')
    setMsg('')
    setPreview(null)
    try {
      const resp = await fetch('/api/export/obsidian/preview', { method: 'POST' })
      if (!resp.ok) {
        const body = await resp.json().catch(() => ({}))
        throw new Error((body as { message?: string }).message || `预览失败 (${resp.status})`)
      }
      setPreview((await resp.json()) as VaultPreview)
    } catch (e) {
      setMsg(`生成预览失败：${(e as Error).message}`)
    } finally {
      setBusy(null)
    }
  }

  const hasDiff = Boolean(preview?.diff && preview.diff.trim())
  const zipName = `cortex-vault-${new Date().toISOString().slice(0, 10)}.zip`
  const committing = busy === '/api/export/obsidian?commit=true'
  const discarding = busy === '/api/export/obsidian?commit=false'

  return (
    <div className="page product-page product-page--export">
      <PageHeader eyebrow="DATA OWNERSHIP" title="数据主权与导出" description="数据留在本地。先预览变更，再决定导出、备份或回滚。" />
      {msg && <div className="callout">{msg}</div>}

      <div className="card">
        <h3>Obsidian 库</h3>
        <p className="muted">
          生成 MOC + 主题笔记 + 盲区笔记，含双链与 frontmatter。先「生成预览」审阅 diff，批准后落盘导出；放弃则还原到上一版本。
        </p>

        <div className="action-row">
          <button className="btn" disabled={busy !== null} onClick={generatePreview}>
            {busy === 'preview' ? '生成预览中…' : '生成预览'}
          </button>
          {preview && (
            <>
              <button
                className="btn"
                disabled={busy !== null}
                onClick={() => downloadBlob('/api/export/obsidian?commit=true', 'POST', zipName)}
              >
                {committing ? '导出中…' : '✓ 批准并导出'}
              </button>
              <button
                className="btn btn--ghost"
                disabled={busy !== null}
                onClick={() => downloadBlob('/api/export/obsidian?commit=false', 'POST', zipName)}
              >
                {discarding ? '还原中…' : '✕ 放弃（还原）'}
              </button>
            </>
          )}
        </div>

        {preview && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10, marginTop: 14 }}>
            <div className="callout">
              {preview.git_available === false
                ? (preview.message ?? 'git 不可用，已直接生成；可直接批准导出（无法展示 diff）。')
                : hasDiff
                  ? `已生成（tier: ${preview.tier}），检测到变更，请审阅后批准或放弃：`
                  : '无变更（与基线一致），可直接批准导出。'}
            </div>

            {preview.git_available !== false && hasDiff && (
              <details className="toolcard">
                <summary className="toolcard__summary">
                  <span className="toolcard__glyph toolcard__glyph--complete">⇄</span>
                  <span className="toolcard__name">Diff 预览</span>
                  <span className="toolcard__pct">--cached</span>
                  <span className="toolcard__chev">▸</span>
                </summary>
                <div className="toolcard__body">
                  <div className="toolcard__block-label">变更统计（diff --stat）</div>
                  <pre className="toolcard__block">{preview.diff_stat}</pre>
                  {preview.diff && (
                    <>
                      <div className="toolcard__block-label">Diff 全文（截断 ~8000 字符）</div>
                      <pre className="toolcard__block">{preview.diff}</pre>
                    </>
                  )}
                </div>
              </details>
            )}
          </div>
        )}
      </div>

      <div className="card">
        <h3>完整备份</h3>
        <p className="muted">一键备份整个数据目录（配置/数据库/知识库/向量索引/导出）。</p>
        <button
          className="btn"
          disabled={busy !== null}
          onClick={() => downloadBlob('/api/export/backup', 'POST', `cortex-backup-${new Date().toISOString().slice(0, 10)}.zip`)}
        >
          {busy === '/api/export/backup' ? '打包中…' : '一键备份'}
        </button>
      </div>

      <div className="card">
        <h3>掌握度报告</h3>
        <p className="muted">当前各知识点掌握度，可导出 CSV（表格）或 PDF。</p>
        <div className="action-row">
          <button className="btn btn--ghost" disabled={busy !== null} onClick={() => downloadBlob('/api/export/mastery.csv', 'GET', 'mastery.csv')}>
            下载 CSV
          </button>
          <button className="btn btn--ghost" disabled={busy !== null} onClick={() => downloadBlob('/api/export/mastery.pdf', 'GET', 'mastery.pdf')}>
            下载 PDF
          </button>
        </div>
      </div>
    </div>
  )
}
