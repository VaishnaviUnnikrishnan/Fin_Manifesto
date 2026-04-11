import { Outlet, NavLink, useNavigate } from 'react-router-dom'
import { TrendingUp, BarChart3, Compass, MessageSquare, GitBranch, LogOut } from 'lucide-react'
import { useAuthStore } from '../../store/authStore'
import { useQuery } from '@tanstack/react-query'
import { fetchStats } from '../../services/api'

const NAV = [
  { to: '/trend', icon: TrendingUp,    label: 'Trend analysis',  color: '#2563eb' },
  { to: '/peer',  icon: BarChart3,     label: 'Peer benchmark',  color: '#059669' },
  { to: '/pivot', icon: Compass,       label: 'Strategic pivot', color: '#d97706' },
  { to: '/chat',  icon: MessageSquare, label: 'AI assistant',    color: '#7c3aed' },
  { to: '/graph', icon: GitBranch,     label: 'Knowledge graph', color: '#64748b' },
]

export default function DashboardLayout() {
  const { user, company, logout } = useAuthStore()
  const navigate = useNavigate()

  const { data: stats } = useQuery({
    queryKey: ['stats', company],
    queryFn:  () => fetchStats(company),
    staleTime: Infinity,
    retry: false,
  })

  const handleLogout = () => { logout(); navigate('/login') }

  return (
    <div style={{ display: 'flex', height: '100vh', overflow: 'hidden', background: 'var(--bg-primary)' }}>

      {/* Sidebar */}
      <aside style={{
        width: 220, flexShrink: 0, display: 'flex', flexDirection: 'column',
        background: 'rgba(250,249,246,0.97)',
        borderRight: '1px solid var(--border)',
      }}>
        {/* Logo */}
        <div style={{ padding: '18px 16px 12px', borderBottom: '1px solid var(--border)' }}>
          <div style={{ fontSize: 18, fontWeight: 600, fontFamily: 'Playfair Display, serif', color: 'var(--text-primary)' }}>
            FinManifesto
          </div>
          <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 2 }}>Intelligence Engine</div>
        </div>

        {/* User */}
        <div style={{ padding: '10px 14px', borderBottom: '1px solid var(--border)', display: 'flex', alignItems: 'center', gap: 8 }}>
          <div style={{
            width: 28, height: 28, borderRadius: '50%',
            background: 'rgba(201,148,42,0.15)', color: 'var(--gold)',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            fontSize: 11, fontWeight: 600, flexShrink: 0,
          }}>
            {user?.name?.[0] ?? 'U'}
          </div>
          <div style={{ minWidth: 0 }}>
            <div style={{ fontSize: 12, fontWeight: 500, color: 'var(--text-primary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              {user?.name ?? 'Analyst'}
            </div>
            <span style={{
              fontSize: 10, padding: '1px 6px', borderRadius: 8,
              background: 'rgba(201,148,42,0.1)', color: 'var(--gold)', display: 'inline-block', marginTop: 1,
            }}>
              {company}
            </span>
          </div>
        </div>

        {/* Nav */}
        <nav style={{ flex: 1, padding: '10px 8px', overflowY: 'auto' }}>
          <div style={{ fontSize: 9, color: 'var(--text-muted)', padding: '6px 8px 4px', letterSpacing: '0.06em', fontWeight: 500 }}>
            INTELLIGENCE
          </div>
          {NAV.map(({ to, icon: Icon, label, color }) => (
            <NavLink key={to} to={to} style={({ isActive }) => ({
              display: 'flex', alignItems: 'center', gap: 8,
              padding: '7px 10px', borderRadius: 8, marginBottom: 1,
              fontSize: 12, textDecoration: 'none', transition: 'all .12s',
              color:      isActive ? color         : 'var(--text-secondary)',
              background: isActive ? `${color}12`  : 'transparent',
              fontWeight: isActive ? 500            : 400,
            })}>
              <Icon size={14} />
              {label}
            </NavLink>
          ))}
        </nav>

        {/* Footer */}
        <div style={{ padding: '10px 14px', borderTop: '1px solid var(--border)' }}>
          {stats ? (
            <div style={{ fontSize: 10, color: 'var(--text-muted)', lineHeight: 1.9 }}>
              {[
                ['Reports',  `${stats.total_reports} PDFs`],
                ['Years',    stats.year_range],
                ['Chunks',   `${((stats.total_chunks || 0) / 1000).toFixed(1)}k`],
              ].map(([l, v]) => (
                <div key={l} style={{ display: 'flex', justifyContent: 'space-between' }}>
                  <span>{l}</span>
                  <span style={{ color: 'var(--text-secondary)' }}>{v}</span>
                </div>
              ))}
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
              {[1, 2, 3].map(i => <div key={i} className="skeleton" style={{ height: 10 }} />)}
            </div>
          )}
          <button onClick={handleLogout} style={{
            marginTop: 8, display: 'flex', alignItems: 'center', gap: 6,
            fontSize: 11, color: 'var(--text-muted)', background: 'none',
            border: 'none', cursor: 'pointer', padding: '4px 0', width: '100%',
          }}>
            <LogOut size={11} /> Sign out
          </button>
        </div>
      </aside>

      {/* Main */}
      <main style={{ flex: 1, overflowY: 'auto' }}>
        <Outlet />
      </main>
    </div>
  )
}
