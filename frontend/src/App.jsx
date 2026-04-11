import { Routes, Route, Navigate } from 'react-router-dom'
import { useAuthStore } from './store/authStore'
import LoginPage       from './components/pages/LoginPage'
import DashboardLayout from './components/layout/DashboardLayout'
import TrendPage       from './components/pages/TrendPage'
import PeerPage        from './components/pages/PeerPage'
import PivotPage       from './components/pages/PivotPage'
import ChatPage        from './components/pages/ChatPage'
import GraphPage       from './components/pages/GraphPage'

function PrivateRoute({ children }) {
  const { token } = useAuthStore()
  return token ? children : <Navigate to="/login" replace />
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/" element={
        <PrivateRoute>
          <DashboardLayout />
        </PrivateRoute>
      }>
        <Route index        element={<Navigate to="/trend" replace />} />
        <Route path="trend" element={<TrendPage />} />
        <Route path="peer"  element={<PeerPage />} />
        <Route path="pivot" element={<PivotPage />} />
        <Route path="chat"  element={<ChatPage />} />
        <Route path="graph" element={<GraphPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
