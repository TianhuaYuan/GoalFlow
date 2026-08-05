import { useState } from 'react'
import type { AgentSSEPayload } from '../../types'

/* ---------- 审批卡（内嵌对话流） ----------
 * 呈现设计精简自 CopilotKit react-core/src/v2/hooks/use-interrupt.tsx（MIT）：
 * 审批卡作为活动消息就地渲染在流内（非弹窗），确认/拒绝序列化回灌 resume。
 * Cortex 后端已具备 plan_gate interrupt + /agent/runs/{id}/approve，本卡只做前端呈现。 */

interface ApprovalCardProps {
  payload: AgentSSEPayload
  submitting?: boolean
  onDecide: (approved: boolean, note: string) => void
}

export function ApprovalCard({ payload, submitting = false, onDecide }: ApprovalCardProps) {
  const [note, setNote] = useState('')

  return (
    <div className="approvalcard">
      <div className="approvalcard__head">
        <span className="approvalcard__badge">🛑 计划待审批</span>
        {payload.plan_id != null && <span className="approvalcard__id">plan #{payload.plan_id}</span>}
      </div>
      {payload.title && <div className="approvalcard__title">{payload.title}</div>}
      {payload.summary && <div className="approvalcard__summary">{payload.summary}</div>}
      <textarea
        className="input textarea"
        placeholder="审批备注（可选）"
        value={note}
        onChange={(e) => setNote(e.target.value)}
        disabled={submitting}
      />
      <div className="action-row">
        <button className="btn btn--sm" onClick={() => onDecide(true, note)} disabled={submitting}>
          ✓ 批准
        </button>
        <button
          className="btn btn--sm btn--danger"
          onClick={() => onDecide(false, note)}
          disabled={submitting}
        >
          ✕ 拒绝
        </button>
      </div>
    </div>
  )
}
