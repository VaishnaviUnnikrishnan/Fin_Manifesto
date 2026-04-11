import { useState } from 'react'
import { TrendingUp, Search, Loader2 } from 'lucide-react'
import { useMutation } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { fetchTrend } from '../../services/api'
import { useAuthStore } from '../../store/authStore'
import TrendChart  from '../charts/TrendChart'
import MetricCard  from '../charts/MetricCard'
import AiAnswer    from '../chat/AiAnswer'

const METRICS = ['Operating Margin','Revenue','Net Income','EBITDA','Free Cash Flow','Gross Profit','EPS']
const YEARS   = [2014,2015,2016,2017,2018,2019,2020,2021,2022,2023,2024]
const PRESETS = [
  'Trace operating margin from 2020 to 2024 and explain COVID impact',
  'How did revenue grow over the last 10 years?',
  'Show net income trend and explain any major dips',
]

export default function TrendPage() {
  const { company }  = useAuthStore()
  const [query,    setQuery]    = useState('')
  const [metric,   setMetric]   = useState('Operating Margin')
  const [yearFrom, setYearFrom] = useState(2019)
  const [yearTo,   setYearTo]   = useState(2024)
  const [result,   setResult]   = useState(null)

  const { mutate, isPending } = useMutation({
    mutationFn: () => fetchTrend(
      query || `Trace ${metric} from ${yearFrom} to ${yearTo}`,
      company, metric, yearFrom, yearTo
    ),
    onSuccess: d  => setResult(d),
    onError:   () => toast.error('Analysis failed — is the backend running?'),
  })

  return (
    <div style={{ padding: 24, maxWidth: 900, margin: '0 auto' }}>

      {/* Header */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 20 }}>
        <div style={{ width: 36, height: 36, borderRadius: 10, background: '#2563eb15', color: '#2563eb', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          <TrendingUp size={18} />
        </div>
        <div>
          <h2 style={{ margin: 0, fontSize: 20, fontFamily: 'Playfair Display, serif', fontWeight: 500 }}>Trend analysis</h2>
          <p style={{ margin: 0, fontSize: 12, color: 'var(--text-muted)' }}>{company} · Temporal intelligence</p>
        </div>
      </div>

      {/* Controls */}
      <div className="card" style={{ padding: 20, marginBottom: 20 }}>

        {/* Metric chips */}
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 14 }}>
          {METRICS.map(m => (
            <button key={m} onClick={() => setMetric(m)} style={{
              padding: '5px 12px', borderRadius: 20, fontSize: 12, cursor: 'pointer',
              border: '1px solid', transition: 'all .12s',
              background:  metric === m ? '#2563eb'          : 'var(--bg-secondary)',
              color:       metric === m ? '#fff'              : 'var(--text-secondary)',
              borderColor: metric === m ? '#2563eb'           : 'var(--border)',
            }}>{m}</button>
          ))}
        </div>

        {/* Year range */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 5, marginBottom: 14, flexWrap: 'wrap' }}>
          <span style={{ fontSize: 11, color: 'var(--text-muted)', marginRight: 4 }}>Year range:</span>
          {YEARS.map(y => (
            <button key={y} onClick={() => {
              if (y < yearTo)   setYearFrom(y)
              if (y > yearFrom) setYearTo(y)
            }} style={{
              padding: '3px 7px', borderRadius: 6, fontSize: 11, cursor: 'pointer', border: '1px solid var(--border)',
              background: (y >= yearFrom && y <= yearTo) ? 'rgba(37,99,235,0.1)' : 'var(--bg-secondary)',
              color:      (y === yearFrom || y === yearTo) ? '#2563eb'            : 'var(--text-muted)',
              fontWeight: (y === yearFrom || y === yearTo) ? 600                  : 400,
            }}>{y}</button>
          ))}
        </div>

        {/* Query */}
        <div style={{ display: 'flex', gap: 8 }}>
          <div style={{ flex: 1, position: 'relative' }}>
            <Search size={13} style={{ position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)', color: 'var(--text-muted)' }} />
            <input value={query} onChange={e => setQuery(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && mutate()}
              placeholder={`Trace ${metric} from ${yearFrom} to ${yearTo}…`}
              style={{
                width: '100%', padding: '9px 12px 9px 30px', borderRadius: 8, fontSize: 12,
                border: '1px solid var(--border)', background: 'var(--bg-secondary)',
                color: 'var(--text-primary)', outline: 'none', boxSizing: 'border-box',
                fontFamily: 'DM Sans, sans-serif',
              }} />
          </div>
          <button onClick={() => mutate()} disabled={isPending} style={{
            padding: '9px 18px', borderRadius: 8, border: 'none', cursor: isPending ? 'not-allowed' : 'pointer',
            background: '#2563eb', color: '#fff', fontSize: 12, fontWeight: 500,
            display: 'flex', alignItems: 'center', gap: 6, opacity: isPending ? 0.7 : 1,
            fontFamily: 'DM Sans, sans-serif',
          }}>
            {isPending ? <Loader2 size={13} style={{ animation: 'spin 1s linear infinite' }} /> : <TrendingUp size={13} />}
            {isPending ? 'Analysing…' : 'Analyse'}
          </button>
        </div>

        {/* Presets */}
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 10 }}>
          {PRESETS.map(p => (
            <button key={p} onClick={() => { setQuery(p); setTimeout(mutate, 50) }} style={{
              fontSize: 11, padding: '3px 10px', borderRadius: 6,
              border: '1px solid var(--border)', background: 'var(--bg-secondary)',
              color: 'var(--text-muted)', cursor: 'pointer',
            }}>{p}</button>
          ))}
        </div>
      </div>

      {isPending && <Skeleton />}

      {result && !isPending && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4,1fr)', gap: 10 }}>
            {(result.summary_metrics || []).map((m, i) => (
              <MetricCard key={i} label={m.label} value={m.value} delta={m.delta} deltaLabel={m.delta_label} />
            ))}
          </div>

          <div className="card" style={{ padding: 20 }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 16 }}>
              <h3 style={{ margin: 0, fontSize: 13, fontWeight: 500 }}>{metric} — {company} {yearFrom}–{yearTo}</h3>
              <span style={{ fontSize: 11, padding: '2px 8px', borderRadius: 20, background: 'rgba(37,99,235,0.08)', color: '#2563eb' }}>
                {result.data_points?.length} data points
              </span>
            </div>
            <TrendChart data={result.data_points} metric={metric} color="#2563eb" anomalyYears={result.anomaly_years || []} />
          </div>

          <div className="card" style={{ padding: 20 }}>
            <h3 style={{ margin: '0 0 12px', fontSize: 13, fontWeight: 500, display: 'flex', alignItems: 'center', gap: 6 }}>
              <span style={{ width: 6, height: 6, borderRadius: '50%', background: '#2563eb', display: 'inline-block' }} />
              AI narrative
            </h3>
            <AiAnswer text={result.answer} sources={result.sources} />
          </div>
        </div>
      )}

      {!result && !isPending && (
        <div className="card" style={{ padding: 48, textAlign: 'center' }}>
          <TrendingUp size={32} style={{ color: 'var(--text-muted)', margin: '0 auto 12px', display: 'block' }} />
          <p style={{ fontSize: 13, fontWeight: 500, margin: '0 0 6px' }}>Ready to analyse {metric}</p>
          <p style={{ fontSize: 12, color: 'var(--text-muted)', margin: 0 }}>Select a metric, set year range, then click Analyse or choose a preset.</p>
        </div>
      )}

      <style>{`@keyframes spin { to { transform: rotate(360deg) } }`}</style>
    </div>
  )
}

function Skeleton() {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4,1fr)', gap: 10 }}>
        {[1,2,3,4].map(i => (
          <div key={i} className="card" style={{ padding: 16 }}>
            <div className="skeleton" style={{ height: 10, width: '60%', marginBottom: 8 }} />
            <div className="skeleton" style={{ height: 22, width: '100%' }} />
          </div>
        ))}
      </div>
      <div className="card" style={{ padding: 20 }}>
        <div className="skeleton" style={{ height: 10, width: '30%', marginBottom: 16 }} />
        <div className="skeleton" style={{ height: 220, width: '100%', borderRadius: 8 }} />
      </div>
      <div className="card" style={{ padding: 20 }}>
        <div className="skeleton" style={{ height: 10, width: '20%', marginBottom: 12 }} />
        {[1,2,3].map(i => <div key={i} className="skeleton" style={{ height: 10, marginBottom: 8 }} />)}
      </div>
    </div>
  )
}
