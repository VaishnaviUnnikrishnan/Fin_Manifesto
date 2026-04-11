import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'
import { login } from '../../services/api'
import { useAuthStore } from '../../store/authStore'

const COMPANIES = ['WALMART', 'AMAZON', 'COSTCO', 'TARGET', 'PEPSI', 'KRAFTHEINZ']

const inputStyle = {
  width: '100%', padding: '9px 12px', borderRadius: 8, fontSize: 13,
  border: '1px solid var(--border)', background: 'var(--bg-secondary)',
  color: 'var(--text-primary)', outline: 'none', fontFamily: 'DM Sans, sans-serif',
  boxSizing: 'border-box',
}

function Field({ label, children }) {
  return (
    <div style={{ marginBottom: 14 }}>
      <label style={{ display: 'block', fontSize: 11, color: 'var(--text-secondary)', marginBottom: 5, fontWeight: 500 }}>
        {label}
      </label>
      {children}
    </div>
  )
}

export default function LoginPage() {
  const navigate = useNavigate()
  const setAuth  = useAuthStore(s => s.setAuth)
  const [form,    setForm]    = useState({ email: '', password: '', company: COMPANIES[0] })
  const [loading, setLoading] = useState(false)

  const handleSubmit = async e => {
    e.preventDefault()
    setLoading(true)
    try {
      const data = await login(form.email, form.password, form.company)
      setAuth(data.token, data.user, data.company, data.allowed_peers)
      toast.success(`Welcome, ${data.user.name}`)
      navigate('/trend')
    } catch {
      toast.error('Invalid credentials — try analyst@walmart.com / demo123')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="mesh-bg" style={{ minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16 }}>
      <div style={{ width: '100%', maxWidth: 360 }}>

        {/* Brand */}
        <div style={{ textAlign: 'center', marginBottom: 32 }}>
          <h1 style={{ fontFamily: 'Playfair Display, serif', fontSize: 40, fontWeight: 600, margin: 0, color: 'var(--text-primary)', letterSpacing: '-0.5px' }}>
            FinManifesto
          </h1>
          <p style={{ fontSize: 13, color: 'var(--text-muted)', marginTop: 8, marginBottom: 0 }}>
            Longitudinal & Comparative Intelligence Engine
          </p>
          <div style={{
            display: 'inline-flex', alignItems: 'center', gap: 6, marginTop: 12,
            padding: '4px 14px', borderRadius: 20, fontSize: 11,
            background: 'rgba(201,148,42,0.1)', color: 'var(--gold)',
          }}>
            <span style={{ width: 6, height: 6, borderRadius: '50%', background: 'currentColor', display: 'inline-block' }} />
            GraphRAG · Neo4j · Qdrant · OpenAI
          </div>
        </div>

        {/* Card */}
        <div className="card" style={{ padding: 28 }}>
          <p style={{ fontSize: 13, color: 'var(--text-secondary)', margin: '0 0 20px' }}>
            Sign in to your workspace
          </p>

          <form onSubmit={handleSubmit}>
            <Field label="Email">
              <input type="email" required value={form.email} placeholder="you@company.com"
                onChange={e => setForm(f => ({ ...f, email: e.target.value }))}
                style={inputStyle} />
            </Field>

            <Field label="Password">
              <input type="password" required value={form.password} placeholder="••••••••"
                onChange={e => setForm(f => ({ ...f, password: e.target.value }))}
                style={inputStyle} />
            </Field>

            <Field label="Company scope">
              <select value={form.company}
                onChange={e => setForm(f => ({ ...f, company: e.target.value }))}
                style={inputStyle}>
                {COMPANIES.map(c => <option key={c}>{c}</option>)}
              </select>
            </Field>

            <div style={{
              background: 'rgba(201,148,42,0.07)', borderRadius: 8,
              padding: '8px 12px', fontSize: 11, color: 'var(--gold)',
              lineHeight: 1.6, marginBottom: 16,
            }}>
              Logging in as <strong>{form.company}</strong> scopes all data and AI answers to your company only.
            </div>

            <button type="submit" disabled={loading} style={{
              width: '100%', padding: '10px 0', borderRadius: 8, border: 'none',
              background: loading ? 'var(--bg-secondary)' : 'var(--text-primary)',
              color: loading ? 'var(--text-muted)' : 'var(--bg-primary)',
              fontSize: 13, fontWeight: 500, cursor: loading ? 'not-allowed' : 'pointer',
              fontFamily: 'DM Sans, sans-serif', transition: 'all .15s',
            }}>
              {loading ? 'Signing in…' : 'Sign in →'}
            </button>
          </form>
        </div>

        <p style={{ textAlign: 'center', fontSize: 11, color: 'var(--text-muted)', marginTop: 16 }}>
          Demo: analyst@walmart.com / demo123
        </p>
      </div>
    </div>
  )
}
