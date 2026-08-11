import { lazy, Suspense } from 'react'
import { Route, Routes, useLocation } from 'react-router-dom'
import './App.css'
import { AppShell } from './components/layout/AppShell'

const AgentStudio = lazy(() => import('./pages/AgentStudio'))
const ChatPage = lazy(() => import('./pages/ChatPage'))
const Dashboard = lazy(() => import('./pages/Dashboard'))
const Export = lazy(() => import('./pages/Export'))
const Feynman = lazy(() => import('./pages/Feynman'))
const Insights = lazy(() => import('./pages/Insights'))
const Interview = lazy(() => import('./pages/Interview'))
const Materials = lazy(() => import('./pages/Materials'))
const Quiz = lazy(() => import('./pages/Quiz'))
const Revision = lazy(() => import('./pages/Revision'))
const Roadmap = lazy(() => import('./pages/Roadmap'))
const Settings = lazy(() => import('./pages/Settings'))
const SkillGraph = lazy(() => import('./pages/SkillGraph'))
const Tasks = lazy(() => import('./pages/Tasks'))
const AuthPage = lazy(() => import('./pages/AuthPage'))

function PageLoading() {
  return <div className="page-loading" role="status" aria-live="polite"><span className="page-loading__dot" />正在打开工作区…</div>
}

export default function App() {
  const location = useLocation()
  const routes = (
    <Suspense fallback={<PageLoading />}>
      <Routes>
        <Route path="/login" element={<AuthPage />} />
        <Route path="/" element={<ChatPage />} />
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/agent" element={<AgentStudio />} />
        <Route path="/roadmap" element={<Roadmap />} />
        <Route path="/tasks" element={<Tasks />} />
        <Route path="/quiz" element={<Quiz />} />
        <Route path="/revision" element={<Revision />} />
        <Route path="/feynman" element={<Feynman />} />
        <Route path="/materials" element={<Materials />} />
        <Route path="/skills" element={<SkillGraph />} />
        <Route path="/insights" element={<Insights />} />
        <Route path="/interview" element={<Interview />} />
        <Route path="/export" element={<Export />} />
        <Route path="/settings" element={<Settings />} />
      </Routes>
    </Suspense>
  )
  return location.pathname === '/login' ? routes : (
    <AppShell>
      {routes}
    </AppShell>
  )
}
