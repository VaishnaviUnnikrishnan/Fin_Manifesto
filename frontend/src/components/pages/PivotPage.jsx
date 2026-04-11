import { useState } from 'react'
import { Compass, Loader2, AlertTriangle } from 'lucide-react'
import { useMutation } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { fetchPivot } from '../../services/api'
import { useAuthStore } from '../../store/authStore'
import AiAnswer from '../chat/AiAnswer'

const PRESETS = [
  'Identify the exact year company shifted primary business focus based on revenue breakdown',
  'When did executive commentary signal a major strategic direction change?',
  'Detect the year R&D investment mix shifted significantly toward new segments',
]

export default function PivotPage() {
  const { company } = useAuthStore()
  const [query,  setQuery]  = useState('')
  const [result, setResult] = useState(null)

  const { mutate, isPending } = useMutation({
    mutationFn: () => fetchPivot(query || PRESETS[0], company),
    onSuccess: d  => setResult(d),
    onError:   () => toast.error('Pivot detection failed — is backend running?'),
  })

  return (
    <div style={{ padding: 24, maxWidth: 900, margin: '0 auto' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 20 }}>
        <div style={{ width: 36, height: 36, borderRadius: 10, background: '#d9770615', color: '#d97706', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          <Compass size={18} />
        </div>
        <div>
          <h2 style={{ margin: 0, fontSize: 20, fontFamily: 'Playfair Display, serif', fontWeight: 500 }}>Strategic pivot detection</h2>
          <p style={{ margin: 0, fontSize: 12, color: 'var(--text-muted)' }}>Find the exact year {company} shifted its primary business focus</p>
        </div>
      </div>

      <div className="card" style={{ padding: 20, marginBottom: 20 }}>
        <div style={{ display: 'flex', gap: 8, marginBottom: 10 }}>
          <input value={query} onChange={e => setQuery(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && mutate()}
            placeholder={PRESETS[0]}
            style={{
              flex: 1, padding: '9px 12px', borderRadius: 8, fontSize: 12,
              border: '1px solid var(--border)', background: 'var(--bg-secondary)',
              color: 'var(--text-primary)', outline: 'none', fontFamily: 'DM Sans, sans-serif',
            }} />
          <button onClick={() => mutate()} disabled={isPending} style={{
            padding: '9px 18px', borderRadius: 8, border: 'none',
            background: '#d97706', color: '#fff', fontSize: 12, fontWeight: 500,
            display: 'flex', alignItems: 'center', gap: 6, cursor: 'pointer',
            opacity: isPending ? 0.7 : 1, fontFamily: 'DM Sans, sans-serif',
          }}>
            {isPending ? <Loader2 size={13} style={{ animation: 'spin 1s linear infinite' }} /> : <Compass size={13} />}
            {isPending ? 'Detecting…' : 'Detect pivot'}
          </button>
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
          {PRESETS.map(p => (
            <button key={p} onClick={() => { setQuery(p); setTimeout(mutate, 50) }} style={{
              fontSize: 11, padding: '3px 10px', borderRadius: 6,
              border: '1px solid var(--border)', background: 'var(--bg-secondary)',
              color: 'var(--text-muted)', cursor: 'pointer',
            }}>{p.slice(0, 55)}…</button>
          ))}
        </div>
      </div>

      {isPending && (
        <div className="card" style={{ padding: 40, textAlign: 'center' }}>
          <Loader2 size={24} style={{ color: '#d97706', animation: 'spin 1s linear infinite', margin: '0 auto 12px', display: 'block' }} />
          <p style={{ fontSize: 13, color: 'var(--text-secondary)', margin: 0 }}>Scanning {company}'s filings for strategic inflection points…</p>
        </div>
      )}

      {result && !isPending && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          {result.pivot_year && (
            <div className="card" style={{ padding: 16, borderLeft: '3px solid #d97706', borderRadius: '0 16px 16px 0' }}>
              <div style={{ display: 'flex', gap: 10 }}>
                <AlertTriangle size={16} style={{ color: '#d97706', flexShrink: 0, marginTop: 2 }} />
                <div>
                  <p style={{ margin: '0 0 4px', fontSize: 13, fontWeight: 500 }}>
                    Strategic pivot detected: <span style={{ color: '#d97706' }}>{result.pivot_year}</span>
                  </p>
                  <p style={{ margin: '0 0 8px', fontSize: 12, color: 'var(--text-secondary)' }}>{result.pivot_summary}</p>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                    {(result.evidence_signals || []).map((s, i) => (
                      <span key={i} style={{ fontSize: 11, padding: '2px 8px', borderRadius: 20, background: 'rgba(217,119,6,0.1)', color: '#d97706' }}>{s}</span>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}

          {result.timeline && (
            <div className="card" style={{ padding: 20 }}>
              <h3 style={{ margin: '0 0 14px', fontSize: 13, fontWeight: 500 }}>Year-by-year timeline</h3>
              <div style={{ display: 'flex', gap: 6, overflowX: 'auto', paddingBottom: 4 }}>
                {result.timeline.map(yr => (
                  <div key={yr.year} style={{ flexShrink: 0, textAlign: 'center', minWidth: 72 }}>
                    <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 4, color: yr.is_pivot ? '#d97706' : 'var(--text-primary)' }}>
                      {yr.year}
                    </div>
                    <div style={{
                      padding: '3px 6px', borderRadius: 6, fontSize: 10,
                      background: yr.is_pivot ? 'rgba(217,119,6,0.12)' : 'var(--bg-secondary)',
                      border: `1px solid ${yr.is_pivot ? 'rgba(217,119,6,0.3)' : 'var(--border)'}`,
                      color: yr.is_pivot ? '#d97706' : 'var(--text-muted)',
                    }}>
                      {yr.primary_focus}
                    </div>
                    {yr.is_pivot && <div style={{ fontSize: 10, color: '#d97706', marginTop: 2 }}>↑ pivot</div>}
                  </div>
                ))}
              </div>
            </div>
          )}

          {result.before_text && result.after_text && (
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
              <div className="card" style={{ padding: 14 }}>
                <p style={{ fontSize: 11, fontWeight: 500, color: 'var(--text-muted)', margin: '0 0 6px' }}>Pre-pivot ({result.pivot_year - 1})</p>
                <p style={{ fontSize: 12, color: 'var(--text-secondary)', margin: 0, lineHeight: 1.6, fontStyle: 'italic' }}>"{result.before_text}"</p>
              </div>
              <div className="card" style={{ padding: 14, borderColor: 'rgba(217,119,6,0.3)' }}>
                <p style={{ fontSize: 11, fontWeight: 500, color: '#d97706', margin: '0 0 6px' }}>Post-pivot ({result.pivot_year})</p>
                <p style={{ fontSize: 12, color: 'var(--text-secondary)', margin: 0, lineHeight: 1.6, fontStyle: 'italic' }}>"{result.after_text}"</p>
              </div>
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
