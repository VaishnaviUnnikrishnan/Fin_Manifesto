import { useState } from 'react'
import { GitBranch, RefreshCw, Loader2 } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { fetchGraph } from '../../services/api'
import { useAuthStore } from '../../store/authStore'

export default function GraphPage() {
  const { company } = useAuthStore()
  const [enabled, setEnabled] = useState(false)

  const { data, isLoading, refetch } = useQuery({
    queryKey: ['graph', company],
    queryFn:  () => fetchGraph(company),
    enabled,
    staleTime: 60000,
    retry: false,
  })

  return (
    <div style={{ padding: 24, maxWidth: 900, margin: '0 auto' }}>

      {/* Header */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 20 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <div style={{ width: 36, height: 36, borderRadius: 10, background: '#64748b15', color: '#64748b', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            <GitBranch size={18} />
          </div>
          <div>
            <h2 style={{ margin: 0, fontSize: 20, fontFamily: 'Playfair Display, serif', fontWeight: 500 }}>Knowledge graph</h2>
            <p style={{ margin: 0, fontSize: 12, color: 'var(--text-muted)' }}>Neo4j subgraph — {company} entity relationships</p>
          </div>
        </div>
        <button onClick={() => { setEnabled(true); if (enabled) refetch() }} disabled={isLoading} style={{
          padding: '8px 16px', borderRadius: 8, border: 'none',
          background: '#64748b', color: '#fff', fontSize: 12, fontWeight: 500,
          display: 'flex', alignItems: 'center', gap: 6, cursor: 'pointer',
          opacity: isLoading ? 0.7 : 1, fontFamily: 'DM Sans, sans-serif',
        }}>
          {isLoading
            ? <Loader2 size={13} style={{ animation: 'spin 1s linear infinite' }} />
            : <RefreshCw size={13} />}
          {isLoading ? 'Loading…' : enabled ? 'Refresh' : 'Load graph'}
        </button>
      </div>

      {/* Legend */}
      <div className="card" style={{ padding: 14, marginBottom: 16 }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 20 }}>
          <div>
            <p style={{ fontSize: 10, fontWeight: 500, color: 'var(--text-muted)', margin: '0 0 6px', letterSpacing: '0.05em' }}>NODE TYPES</p>
            <div style={{ display: 'flex', gap: 12 }}>
              {[['Company','#2563eb'],['Filing','#059669'],['Metric','#7c3aed'],['Concept','#d97706']].map(([label, color]) => (
                <div key={label} style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 11, color: 'var(--text-secondary)' }}>
                  <div style={{ width: 10, height: 10, borderRadius: '50%', background: `${color}20`, border: `2px solid ${color}` }} />
                  {label}
                </div>
              ))}
            </div>
          </div>
          <div>
            <p style={{ fontSize: 10, fontWeight: 500, color: 'var(--text-muted)', margin: '0 0 6px', letterSpacing: '0.05em' }}>EDGE TYPES</p>
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              {['FILED','NEXT_YEAR','HAS_METRIC','CONTAINS','PEER_OF'].map(e => (
                <span key={e} style={{ fontSize: 10, padding: '1px 7px', borderRadius: 20, background: 'var(--bg-secondary)', color: 'var(--text-muted)', fontFamily: 'monospace' }}>{e}</span>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Graph viewer */}
      <div className="card" style={{ height: 500, overflow: 'hidden', position: 'relative' }}>

        {/* Not loaded yet */}
        {!enabled && (
          <div style={{ width: '100%', height: '100%', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', background: 'var(--bg-secondary)' }}>
            <GitBranch size={32} style={{ color: 'var(--text-muted)', marginBottom: 12 }} />
            <p style={{ fontSize: 13, fontWeight: 500, margin: '0 0 6px', color: 'var(--text-primary)' }}>Knowledge graph not loaded</p>
            <p style={{ fontSize: 12, color: 'var(--text-muted)', margin: '0 0 16px' }}>Click "Load graph" to fetch {company}'s Neo4j subgraph</p>
            <button onClick={() => setEnabled(true)} style={{
              padding: '8px 18px', borderRadius: 8, border: 'none',
              background: '#64748b', color: '#fff', fontSize: 12, cursor: 'pointer', fontFamily: 'DM Sans, sans-serif',
            }}>Load graph →</button>
          </div>
        )}

        {/* Loading */}
        {isLoading && (
          <div style={{ width: '100%', height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', background: 'var(--bg-secondary)' }}>
            <div style={{ textAlign: 'center' }}>
              <Loader2 size={28} style={{ color: '#64748b', animation: 'spin 1s linear infinite', margin: '0 auto 12px', display: 'block' }} />
              <p style={{ fontSize: 13, color: 'var(--text-secondary)', margin: 0 }}>Traversing Neo4j knowledge graph…</p>
              <p style={{ fontSize: 11, color: 'var(--text-muted)', margin: '4px 0 0' }}>This may take a few seconds</p>
            </div>
          </div>
        )}

        {/* Graph iframe */}
        {data?.graph_url && !isLoading && (
          <iframe
            src={data.graph_url}
            title="Knowledge Graph"
            style={{ width: '100%', height: '100%', border: 'none' }}
            sandbox="allow-scripts allow-same-origin"
          />
        )}

        {/* No graph generated yet */}
        {data && !data.graph_url && !isLoading && (
          <div style={{ width: '100%', height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', background: 'var(--bg-secondary)' }}>
            <div style={{ textAlign: 'center' }}>
              <GitBranch size={28} style={{ color: 'var(--text-muted)', marginBottom: 10, display: 'block', margin: '0 auto 10px' }} />
              <p style={{ fontSize: 13, color: 'var(--text-secondary)', margin: '0 0 6px' }}>Graph HTML not generated yet</p>
              <p style={{ fontSize: 11, color: 'var(--text-muted)', margin: 0 }}>Run the ingestion pipeline first: <code style={{ fontFamily: 'monospace', background: 'var(--bg-secondary)', padding: '1px 5px', borderRadius: 4 }}>python -m backend.ingest</code></p>
            </div>
          </div>
        )}

        {/* Stats overlay */}
        {data?.stats && !isLoading && (
          <div style={{ position: 'absolute', bottom: 12, left: 12, display: 'flex', gap: 8 }}>
            {[['Nodes', data.stats.nodes], ['Edges', data.stats.edges], ['Filings', data.stats.filings]].map(([l, v]) => (
              <div key={l} style={{
                padding: '4px 10px', borderRadius: 8, fontSize: 11,
                background: 'rgba(250,249,246,0.92)', backdropFilter: 'blur(8px)',
                border: '1px solid var(--border)', display: 'flex', gap: 5, alignItems: 'center',
              }}>
                <span style={{ color: 'var(--text-muted)' }}>{l}</span>
                <span style={{ fontWeight: 500, color: 'var(--text-primary)' }}>{v}</span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Info cards */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12, marginTop: 16 }}>
        <div className="card" style={{ padding: 14 }}>
          <h4 style={{ fontSize: 12, fontWeight: 500, margin: '0 0 6px', color: 'var(--text-primary)' }}>What you're seeing</h4>
          <p style={{ fontSize: 12, color: 'var(--text-secondary)', margin: 0, lineHeight: 1.6 }}>
            Live Neo4j subgraph showing all nodes and relationships connected to {company}.
            Each node is a real entity extracted from the annual reports during ingestion.
          </p>
        </div>
        <div className="card" style={{ padding: 14 }}>
          <h4 style={{ fontSize: 12, fontWeight: 500, margin: '0 0 6px', color: 'var(--text-primary)' }}>How to use it</h4>
          <p style={{ fontSize: 12, color: 'var(--text-secondary)', margin: 0, lineHeight: 1.6 }}>
            Blue = Company, Green = Filing (yearly), Purple = Metric values, Orange = Text concepts from MD&A and Risk Factors sections.
          </p>
        </div>
      </div>

      <style>{`@keyframes spin { to { transform: rotate(360deg) } }`}</style>
    </div>
  )
}
