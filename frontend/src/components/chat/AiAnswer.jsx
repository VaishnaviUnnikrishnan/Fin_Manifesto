export default function AiAnswer({ text = '', sources = [] }) {
  if (!text) return null

  const highlighted = text.replace(/\[([^\]]+)\]/g, '<span class="citation">[$1]</span>')

  return (
    <div className="ai-answer">
      <div dangerouslySetInnerHTML={{
        __html: highlighted.split('\n').filter(Boolean).map(l => `<p>${l}</p>`).join('')
      }} />
      {sources?.length > 0 && (
        <div style={{ marginTop: 14, paddingTop: 10, borderTop: '1px solid var(--border)' }}>
          <p style={{ fontSize: 11, color: 'var(--text-muted)', margin: '0 0 6px', fontWeight: 500 }}>
            Sources ({sources.length})
          </p>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
            {sources.slice(0, 8).map((s, i) => (
              <span key={i} style={{
                fontSize: 11, padding: '2px 8px', borderRadius: 20,
                background: 'rgba(201,148,42,0.08)', color: 'var(--gold)', fontFamily: 'monospace',
              }}>
                {s.company} {s.year} · {s.section}
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
