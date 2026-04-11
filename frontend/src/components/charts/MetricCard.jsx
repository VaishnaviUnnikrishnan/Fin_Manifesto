export default function MetricCard({ label, value, delta, deltaLabel }) {
  const isUp = Number(delta) > 0
  return (
    <div className="card" style={{ padding: '12px 14px' }}>
      <p style={{ fontSize: 11, color: 'var(--text-muted)', margin: '0 0 4px' }}>{label}</p>
      <p style={{ fontSize: 20, fontWeight: 600, fontFamily: 'Playfair Display, serif', color: 'var(--text-primary)', margin: 0 }}>
        {value}
      </p>
      {delta !== undefined && delta !== null && (
        <p style={{ fontSize: 11, margin: '3px 0 0', color: isUp ? '#059669' : '#dc2626' }}>
          {isUp ? '↑' : '↓'} {Math.abs(Number(delta)).toFixed(1)}% {deltaLabel}
        </p>
      )}
    </div>
  )
}
