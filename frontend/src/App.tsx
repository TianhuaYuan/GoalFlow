import { Route, Routes } from 'react-router-dom'
import './App.css'
import { AppShell } from './components/layout/AppShell'
import AgentStudio from './pages/AgentStudio'
import ChatPage from './pages/ChatPage'
import Dashboard from './pages/Dashboard'
import Export from './pages/Export'
import Feynman from './pages/Feynman'
import Insights from './pages/Insights'
import Materials from './pages/Materials'
import Quiz from './pages/Quiz'
import Revision from './pages/Revision'
import Roadmap from './pages/Roadmap'
import Settings from './pages/Settings'
import SkillGraph from './pages/SkillGraph'
import Tasks from './pages/Tasks'

export default function App() {
  return (
    <AppShell>
      <Routes>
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
        <Route path="/export" element={<Export />} />
        <Route path="/settings" element={<Settings />} />
      </Routes>
    </AppShell>
  )
}
