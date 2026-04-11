import {
  ResponsiveContainer, ComposedChart, Line, Bar,
  XAxis, YAxis, CartesianGrid, Tooltip, ReferenceLine,
} from 'recharts'

const CustomTooltip = ({ active, payload, label }) => {
  if (!active || !payload?.length) return null
  return (
    <div style={{
      background: 'var(--bg-card)', border: '1px solid var(--border)',
      borderRadius: 8, padding: '8px 12px', fontSize: 12,
      boxShadow: '0 4px 16px rgba(0,0,0,0.08)',
    }}>
      <p style={{ fontWeight: 500, color: 'var(--text-primary)', margin: '0 0 4px' }}>{label}</p>
      {payload.map((p, i) => (
        <p key={i} style={{ color: p.color, margin: 0 }}>
          {p.name}: <strong>{typeof p.value === 'number' ? p.value.toFixed(2) : p.value}</strong>
        </p>
      ))}
    </div>
  )
}

export default function TrendChart({ data = [], metric = '', color = '#2563eb', anomalyYears = [] }) {
  return (
    <ResponsiveContainer width="100%" height={220}>
      <ComposedChart data={data} margin={{ top: 10, right: 16, bottom: 0, left: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
        <XAxis dataKey="year" tick={{ fontSize: 11, fill: 'var(--text-muted)' }} axisLine={false} tickLine={false} />
        <YAxis tick={{ fontSize: 11, fill: 'var(--text-muted)' }} axisLine={false} tickLine={false} width={40} />
        <Tooltip content={<CustomTooltip />} />
        {anomalyYears.map(yr => (
          <ReferenceLine key={yr} x={yr} stroke="#f97316" strokeDasharray="4 2"
            label={{ value: String(yr), position: 'top', fontSize: 10, fill: '#f97316' }} />
        ))}
        <Bar  dataKey="value" name={metric} fill={`${color}20`} radius={[3, 3, 0, 0]} />
        <Line dataKey="value" name={metric} stroke={color} strokeWidth={2.5}
          dot={{ r: 3, fill: color }} activeDot={{ r: 5 }} type="monotone" />
      </ComposedChart>
    </ResponsiveContainer>
  )
}
