import { useState } from 'react'

export default function Export() {
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState<string | null>(null)

  const downloadBlob = async (path: string, method: string, filename: string) => {
    setBusy(path)
    setMsg('')
    try {
      const resp = await fetch(path, { method })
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

  return (
    <div className="page">
      <h2 className="page__title">数据主权 · 导出</h2>
      <div className="muted">所有数据都在本地，可以一键带走。Obsidian 库生成后可直接拖进 Obsidian 查看双链图谱。</div>
      {msg && <div className="callout">{msg}</div>}

      <div className="card">
        <h3>Obsidian 库</h3>
        <p className="muted">生成 MOC + 主题笔记 + 盲区笔记，含双链与 frontmatter。</p>
        <button
          className="btn"
          disabled={busy !== null}
          onClick={() => downloadBlob('/api/export/obsidian', 'POST', `cortex-vault-${new Date().toISOString().slice(0, 10)}.zip`)}
        >
          {busy === '/api/export/obsidian' ? '生成中…' : '生成并下载 Obsidian 库'}
        </button>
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
