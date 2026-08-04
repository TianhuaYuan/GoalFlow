import { useCallback, useEffect, useState } from 'react'
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts'
import { api } from '../api'
import type { Profile, Provider, UsageSummary } from '../types'

const USAGE_COLORS = ['#2563eb', '#22c55e', '#d97706', '#ef4444', '#7c3aed', '#06b6d4', '#14b8a6']

interface Policy {
  version: number
  content: Record<string, number>
  rationale: string
  status: string
}

const PRESET_LABEL: Record<string, string> = {
  deepseek: 'DeepSeek',
  openai: 'OpenAI',
  qwen: '通义千问',
  ollama: 'Ollama 本地',
}

export default function Settings() {
  const [profile, setProfile] = useState<Profile | null>(null)
  const [providers, setProviders] = useState<Provider[]>([])
  const [onboarding, setOnboarding] = useState<{ done: boolean; has_provider: boolean; has_target: boolean } | null>(null)

  const [goal, setGoal] = useState('')
  const [nickname, setNickname] = useState('')

  // 新建 provider 表单
  const [form, setForm] = useState({
    name: '',
    provider_type: 'deepseek',
    base_url: '',
    api_key: '',
    model: 'deepseek-v4-flash',
    is_active: true,
  })
  const [testing, setTesting] = useState<number | null>(null)
  const [msg, setMsg] = useState('')
  const [usage, setUsage] = useState<UsageSummary | null>(null)
  const [policy, setPolicy] = useState<Policy | null>(null)

  const load = useCallback(async () => {
    try {
      setProfile(await api.get<Profile>('/profile'))
      setProviders((await api.get<{ providers: Provider[] }>('/llm/providers')).providers)
      setOnboarding(await api.get('/onboarding/status'))
      setUsage(await api.get<UsageSummary>('/usage/summary'))
      setPolicy((await api.get<{ policy: Policy | null }>('/policies/active')).policy)
    } catch { /* noop */ }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const completeOnboarding = async () => {
    try {
      await api.post('/onboarding/complete', { goal, nickname })
      setMsg('引导完成 ✅')
      load()
    } catch (e) {
      setMsg(`失败：${(e as Error).message}`)
    }
  }

  const addProvider = async () => {
    try {
      await api.post<Provider>('/llm/providers', form)
      setMsg('Provider 已添加')
      setForm({ ...form, name: '', api_key: '' })
      load()
    } catch (e) {
      setMsg(`失败：${(e as Error).message}`)
    }
  }

  const activateProvider = async (id: number) => {
    try {
      await api.put<Provider>(`/llm/providers/${id}`, { is_active: true })
      load()
    } catch (e) {
      setMsg(`失败：${(e as Error).message}`)
    }
  }

  const deleteProvider = async (id: number) => {
    await api.del(`/llm/providers/${id}`)
    load()
  }

  const testProvider = async (id: number) => {
    setTesting(id)
    try {
      const r = await api.post<{ ok: boolean; message: string; usage?: unknown }>(`/llm/providers/${id}/test`)
      setMsg(r.ok ? `连接成功：${r.message}` : `连接失败：${r.message}`)
    } catch (e) {
      setMsg(`连接失败：${(e as Error).message}`)
    } finally {
      setTesting(null)
    }
  }

  return (
    <div className="page">
      <h2 className="page__title">设置</h2>
      {msg && <div className="callout">{msg}</div>}

      {usage && usage.total_tokens > 0 && (
        <div className="card">
          <h3>token 用量（透明）</h3>
          <div className="row">
            <div style={{ width: 220, height: 180 }}>
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={usage.by_feature} dataKey="total_tokens" nameKey="feature" outerRadius="80%" label>
                    {usage.by_feature.map((_, i) => (
                      <Cell key={i} fill={USAGE_COLORS[i % USAGE_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>
            <div style={{ flex: 1 }}>
              <div className="muted">总计 {usage.total_tokens.toLocaleString()} tokens</div>
              {usage.by_feature.map((f, i) => (
                <div key={f.feature} style={{ fontSize: 13, padding: '2px 0' }}>
                  <span style={{ color: USAGE_COLORS[i % USAGE_COLORS.length] }}>■</span>{' '}
                  {f.feature}：{f.total_tokens.toLocaleString()}（{f.percentage}% · {f.calls} 次）
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {policy && (
        <div className="card">
          <h3>Meta-Coach 策略（v{policy.version}）</h3>
          <div className="muted">由周报触发的自我进化产生，可回滚。</div>
          <div style={{ fontSize: 13, marginTop: 6 }}>
            每日任务 {policy.content.task_volume_per_day} · 复习频率 {policy.content.review_frequency} ·
            加密倍率 {policy.content.strengthen_multiplier} · 每周自测 {policy.content.quiz_per_week}
          </div>
          {policy.rationale && <div className="muted">调整原因：{policy.rationale}</div>}
        </div>
      )}

      {onboarding && !onboarding.done && (
        <div className="card">
          <h3>首次引导</h3>
          <p className="muted">设定学习目标（本地保存，可随时改）。</p>
          <input
            className="input"
            placeholder="你的学习目标，如：半年入门 Python AI Agent 开发"
            value={goal}
            onChange={(e) => setGoal(e.target.value)}
          />
          <input
            className="input"
            placeholder="昵称（可选）"
            value={nickname}
            onChange={(e) => setNickname(e.target.value)}
          />
          <button className="btn" onClick={completeOnboarding} disabled={!goal.trim()}>
            完成引导
          </button>
        </div>
      )}

      <div className="card">
        <h3>LLM Provider（BYOK）</h3>
        <p className="muted">数据不出本机。填写你自己的 API Key。</p>

        <div className="form-grid">
          <input
            className="input"
            placeholder="名称，如：我的 DeepSeek"
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
          />
          <select
            className="select"
            value={form.provider_type}
            onChange={(e) => {
              const t = e.target.value
              const presets: Record<string, { base_url: string; model: string }> = {
                deepseek: { base_url: 'https://api.deepseek.com/v1', model: 'deepseek-v4-flash' },
                openai: { base_url: 'https://api.openai.com/v1', model: 'gpt-4o-mini' },
                qwen: { base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1', model: 'qwen-plus' },
                ollama: { base_url: 'http://localhost:11434/v1', model: 'llama3.1' },
              }
              setForm({ ...form, provider_type: t, base_url: presets[t]?.base_url ?? '', model: presets[t]?.model ?? '' })
            }}
          >
            {Object.entries(PRESET_LABEL).map(([k, v]) => (
              <option key={k} value={k}>{v}</option>
            ))}
          </select>
          <input
            className="input"
            placeholder="Base URL（预设已填，可改）"
            value={form.base_url}
            onChange={(e) => setForm({ ...form, base_url: e.target.value })}
          />
          <input
            className="input"
            placeholder="模型名"
            value={form.model}
            onChange={(e) => setForm({ ...form, model: e.target.value })}
          />
          <input
            className="input"
            placeholder="API Key（Ollama 可留空）"
            type="password"
            value={form.api_key}
            onChange={(e) => setForm({ ...form, api_key: e.target.value })}
          />
          <button className="btn" onClick={addProvider} disabled={!form.name || !form.model}>
            添加
          </button>
        </div>

        <div className="list">
          {providers.map((p) => (
            <div key={p.id} className={`list-item${p.is_active ? ' list-item--active' : ''}`}>
              <div>
                <strong>{p.name}</strong>
                <span className="muted">
                  {' '}
                  · {PRESET_LABEL[p.provider_type] ?? p.provider_type} · {p.model}
                  {p.masked_api_key ? ` · key ${p.masked_api_key}` : ' · 未填 key'}
                </span>
                {p.is_active && <span className="badge">激活中</span>}
              </div>
              <div className="row">
                <button className="btn btn--sm" onClick={() => testProvider(p.id)} disabled={testing === p.id}>
                  {testing === p.id ? '测试中…' : '测试'}
                </button>
                {!p.is_active && (
                  <button className="btn btn--sm btn--ghost" onClick={() => activateProvider(p.id)}>
                    激活
                  </button>
                )}
                <button className="btn btn--sm btn--danger" onClick={() => deleteProvider(p.id)}>
                  删除
                </button>
              </div>
            </div>
          ))}
          {providers.length === 0 && <div className="muted">还没有 Provider，先添加一个。</div>}
        </div>
      </div>

      {profile && (
        <div className="card">
          <h3>学习画像</h3>
          <p className="muted">{profile.nickname || '未命名'} · {profile.background || '无背景信息'} · 引导{profile.onboarding_done ? '已完成' : '未完成'}</p>
          <div className="muted">画像会在「有上下文问答」中注入，让 AI 了解你的背景与目标。</div>
        </div>
      )}
    </div>
  )
}
