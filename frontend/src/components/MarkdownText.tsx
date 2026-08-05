import { memo } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

/* ---------- Markdown 渲染组件 ----------
 * 精简自 assistant-ui packages/ui/src/components/assistant-ui/markdown-text.tsx（MIT）
 * + CopilotKit react-ui/src/components/chat/Markdown.tsx（MIT）：
 * react-markdown + GFM（表格/删除线/任务列表）+ 代码块 + 链接 + 图片。
 * 零依赖于 assistant-ui/CopilotKit 运行时，只用 react-markdown 生态。 */

interface MarkdownTextProps {
  children: string
  className?: string
}

/** 代码块：高亮 + 复制按钮 */
function CodeBlock({ inline, className, children }: { inline?: boolean; className?: string; children?: React.ReactNode }) {
  const [copied, setCopied] = useState(false)
  const code = String(children ?? '').replace(/\n$/, '')

  if (inline) {
    return (
      <code className={`md-inline ${className ?? ''}`}>{children}</code>
    )
  }

  const handleCopy = async () => {
    await navigator.clipboard.writeText(code)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  return (
    <div className="md-code">
      <div className="md-code__head">
        <span className="md-code__lang">{className?.replace('language-', '') ?? ''}</span>
        <button className="md-code__copy btn btn--sm btn--ghost" onClick={handleCopy} type="button">
          {copied ? '✓' : '复制'}
        </button>
      </div>
      <pre className="md-code__pre">
        <code>{code}</code>
      </pre>
    </div>
  )
}

import { useState } from 'react'

const components: Record<string, React.ComponentType<any>> = {
  code: CodeBlock,
  a: ({ href, children }: { href?: string; children?: React.ReactNode }) => (
    <a href={href} target="_blank" rel="noopener noreferrer" className="md-link">
      {children}
    </a>
  ),
  img: ({ src, alt }: { src?: string; alt?: string }) => (
    <img src={src} alt={alt ?? ''} className="md-img" loading="lazy" />
  ),
  table: ({ children }: { children?: React.ReactNode }) => (
    <div className="md-table-wrap">
      <table className="md-table">{children}</table>
    </div>
  ),
}

export const MarkdownText = memo(function MarkdownText({ children, className }: MarkdownTextProps) {
  return (
    <div className={`md-text ${className ?? ''}`}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {children}
      </ReactMarkdown>
    </div>
  )
})
