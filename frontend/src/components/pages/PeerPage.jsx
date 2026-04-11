import { useState } from 'react'
import { BarChart3, Loader2, Plus, X } from 'lucide-react'
import { useMutation } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { fetchPeer } from '../../services/api'
import { useAuthStore } from '../../store/authStore'
import AiAnswer from '../chat/AiAnswer'
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend } from 'recharts'

const ALL_COS  = ['WALMART','AMAZON','COSTCO','TARGET','PEPSI','KRAFTHEINZ']
const COLORS   = ['#2563eb','#059669','#d97706','#7c3aed','#dc2626']
const METRICS  = ['Operating Margin','Revenue','Net Income','R&D Spend','Free Cash Flow','EPS']

export default function PeerPage() {
  const { company, peers } = useAuthStore()
  const allowed  = peers?.length ? peers : ALL_COS.filter(c => c !== company)
  const [selected, setSelected] = useState([company, allowed[0]].filter(Boolean))
  const [metric,   setMetric]   = useState('Operating Margin')
  const [result,   setResult]   = useState(null)

  const { mutate, isPending } = useMutation({
    mutationFn: () => fetchPeer(`Compare ${metric} between ${selected.join(' and ')}`, selected, metric),
    onSuccess: d  => setResult(d),
    onError:   () => toast.error('Comparison failed — is backend running?'),
  })

  const toggle = c => {
    if (c === company) return
    setSelected(s => s.includes(c) ? s.filter(x => x !== c) : [...s, c])
  }

  return (
    <div style={{ padding: 24, maxWidth: 900, margin: '0 auto' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 20 }}>
        <div style={{ width: 36, height: 36, borderRadius: 10, background: '#05996915', color: '#059669', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          <BarChart3 size={18} />
        </div>
        <div>
          <h2 style={{ margin: 0, fontSize: 20, fontFamily: 'Playfair Display, serif', fontWeight: 500 }}>Peer benchmark</h2>
          <p style={{ margin: 0, fontSize: 12, color: 'var(--text-muted)' }}>Cross-entity comparison · {company} scoped</p>
        </div>
      </div>

      <div className="card" style={{ padding: 20, marginBottom: 20 }}>
        <p style={{ fontSize: 11, fontWeight: 500, color: 'var(--text-muted)', margin: '0 0 8px' }}>Companies</p>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 14 }}>
          {[company, ...allowed].map((c) => {
            const idx = selected.indexOf(c)
            const isSelected = idx !== -1
            const color = isSelected ? COLORS[idx] : undefined
            return (
              <button key={c} onClick={() => toggle(c)} style={{
                padding: '5px 10px', borderRadius: 20, fontSize: 12, cursor: 'pointer',
                display: 'flex', alignItems: 'center', gap: 5,
                border:     `1px solid ${isSelected ? color : 'var(--border)'}`,
                background: isSelected ? `${color}12` : 'var(--bg-secondary)',
                color:      isSelected ? color         : 'var(--text-secondary)',
              }}>
                {c}
                {c !== company && isSelected  && <X    size={10} />}
                {!isSelected                  && <Plus size={10} />}
              </button>
            )
          })}
        </div>

        <p style={{ fontSize: 11, fontWeight: 500, color: 'var(--text-muted)', margin: '0 0 8px' }}>Metric</p>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 14 }}>
          {METRICS.map(m => (
            <button key={m} onClick={() => setMetric(m)} style={{
              padding: '5px 12px', borderRadius: 20, fontSize: 12, cursor: 'pointer', border: '1px solid',
              background:  metric === m ? '#059669' : 'var(--bg-secondary)',
              color:       metric === m ? '#fff'    : 'var(--text-secondary)',
              borderColor: metric === m ? '#059669' : 'var(--border)',
            }}>{m}</button>
          ))}
        </div>

        <button onClick={() => mutate()} disabled={isPending || selected.length < 2} style={{
          padding: '9px 18px', borderRadius: 8, border: 'none',
          background: '#059669', color: '#fff', fontSize: 12, fontWeight: 500,
          display: 'flex', alignItems: 'center', gap: 6, cursor: 'pointer',
          opacity: (isPending || selected.length < 2) ? 0.6 : 1, fontFamily: 'DM Sans, sans-serif',
        }}>
          {isPending ? <Loader2 size={13} style={{ animation: 'spin 1s linear infinite' }} /> : <BarChart3 size={13} />}
          {isPending ? 'Comparing…' : `Compare ${selected.length} companies`}
        </button>
      </div>

      {result && !isPending && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className="card" style={{ padding: 20 }}>
            <h3 style={{ margin: '0 0 16px', fontSize: 13, fontWeight: 500 }}>{metric} — 5-year trend</h3>
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={result.chart_data} margin={{ top: 5, right: 16, bottom: 0, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                <XAxis dataKey="year" tick={{ fontSize: 11, fill: 'var(--text-muted)' }} axisLine={false} tickLine={false} />
                <YAxis  tick={{ fontSize: 11, fill: 'var(--text-muted)' }} axisLine={false} tickLine={false} />
                <Tooltip contentStyle={{ fontFamily: 'DM Sans,sans-serif', fontSize: 12, background: 'var(--bg-card)', border: '1px solid var(--border)', borderRadius: 8 }} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                {selected.map((c, i) => <Bar key={c} dataKey={c} fill={COLORS[i]} radius={[3,3,0,0]} />)}
              </BarChart>
            </ResponsiveContainer>
          </div>

          {result.table && (
            <div className="card" style={{ overflow: 'hidden' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
                <thead>
                  <tr style={{ background: 'var(--bg-secondary)', borderBottom: '1px solid var(--border)' }}>
                    <th style={{ padding: '8px 14px', textAlign: 'left', fontWeight: 500, color: 'var(--text-secondary)' }}>Metric</th>
                    {selected.map((c, i) => (
                      <th key={c} style={{ padding: '8px 14px', textAlign: 'right', fontWeight: 500, color: COLORS[i] }}>{c}</th>
                    ))}
                    <th style={{ padding: '8px 14px', textAlign: 'right', fontWeight: 500, color: 'var(--text-muted)' }}>Leader</th>
                  </tr>
                </thead>
                <tbody>
                  {result.table.map((row, i) => (
                    <tr key={i} style={{ borderBottom: '1px solid var(--border)' }}>
                      <td style={{ padding: '8px 14px', fontWeight: 500, color: 'var(--text-primary)' }}>{row.metric}</td>
                      {selected.map(c => (
                        <td key={c} style={{ padding: '8px 14px', textAlign: 'right', color: row.winner === c ? '#059669' : 'var(--text-secondary)', fontWeight: row.winner === c ? 600 : 400 }}>
                          {row[c] ?? '—'}
                        </td>
                      ))}
                      <td style={{ padding: '8px 14px', textAlign: 'right' }}>
                        <span style={{ fontSize: 10, padding: '2px 7px', borderRadius: 20, background: '#05996912', color: '#059669' }}>{row.winner}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="card" style={{ padding: 20 }}>
            <h3 style={{ margin: '0 0 12px', fontSize: 13, fontWeight: 500 }}>AI analysis</h3>
            <AiAnswer text={result.answer} sources={result.sources} />
          </div>
        </div>
      )}
      <style>{`@keyframes spin { to { transform: rotate(360deg) } }`}</style>
    </div>
  )
}
