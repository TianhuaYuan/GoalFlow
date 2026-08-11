import { useState } from 'react'
import { ArrowRight, KeyRound, ShieldCheck } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { api, saveAccessToken } from '../api'

export default function AuthPage() {
  const navigate = useNavigate()
  const [mode, setMode] = useState<'login' | 'bootstrap'>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [message, setMessage] = useState('')
  const submit = async () => {
    setMessage('')
    try {
      const result = await api.post<{ access_token: string }>(mode === 'login' ? '/auth/login' : '/auth/bootstrap', { email, password })
      saveAccessToken(result.access_token); navigate('/dashboard')
    } catch (error) { setMessage((error as Error).message || '无法完成身份验证') }
  }
  return <main className="auth-page"><section className="auth-card"><div className="auth-card__mark"><ShieldCheck size={22} /></div><span className="ow-eyebrow">CORTEX / PRIVATE WORKSPACE</span><h1>{mode === 'login' ? '进入你的学习空间' : '创建第一个工作区'}</h1><p>账号只负责身份和 workspace 边界，学习资料与事件仍由你控制。</p><label htmlFor="auth-email">邮箱</label><input id="auth-email" className="input" type="email" value={email} onChange={(event) => setEmail(event.target.value)} autoComplete="email" /><label htmlFor="auth-password">密码</label><input id="auth-password" className="input" type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete={mode === 'login' ? 'current-password' : 'new-password'} /><button className="btn" onClick={submit} disabled={!email || password.length < 8}>{mode === 'login' ? '登录' : '创建并进入'}<ArrowRight size={14} /></button>{message && <div className="product-error" role="alert"><KeyRound size={15} />{message}</div>}<button className="auth-card__switch" onClick={() => setMode(mode === 'login' ? 'bootstrap' : 'login')}>{mode === 'login' ? '第一次使用？创建本地工作区' : '已有账号？返回登录'}</button></section></main>
}
