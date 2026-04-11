import { useState, useRef, useEffect } from 'react'
import { MessageSquare, Send, Loader2 } from 'lucide-react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { sendChat, fetchStats } from '../../services/api'
import { useAuthStore } from '../../store/authStore'
import toast from 'react-hot-toast'

const QUICK = [
  'How many PDF files are indexed?',
  'What years are covered?',
  'Which companies are available?',
  'How many financial metrics are extracted?',
  'What sections does the 2023 report have?',
]

export default function ChatPage() {
  const { company } = useAuthStore()
  const bottomRef   = useRef(null)

  const [messages, setMessages] = useState([{
    role: 'assistant',
    content: `Hello! I have access to ${company}'s annual reports from 2014–2024. Ask me anything about the data or filings. For deep analysis, use the Trend, Peer, or Pivot tools in the sidebar.`,
  }])
  const [input, setInput] = useState('')

  const { data: stats } = useQuery({
    queryKey: ['stats', company],
    queryFn:  () => fetchStats(company),
    staleTime: Infinity, retry: false,
  })

  const { mutate, isPending } = useMutation({
    mutationFn: () => sendChat(messages, company),
    onSuccess: d => setMessages(prev => [...prev, { role: 'assistant', content: d.reply }]),
    onError:   () => toast.error('Chat failed — is backend running?'),
  })

  const handleSend = text => {
    const msg = text || input.trim()
    if (!msg) return
    setMessages(prev => [...prev, { role: 'user', content: msg }])
    setInput('')
    setTimeout(() => mutate(), 50)
  }

  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages, isPending])

  return (
    <div style={{ padding: 24, maxWidth: 800, margin: '0 auto', display: 'flex', flexDirection: 'column', height: 'calc(100vh - 48px)' }}>

      <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 16, flexShrink: 0 }}>
        <div style={{ width: 36, height: 36, borderRadius: 10, background: '#7c3aed15', color: '#7c3aed', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          <MessageSquare size={18} />
        </div>
        <div>
          <h2 style={{ margin: 0, fontSize: 20, fontFamily: 'Playfair Display, serif', fontWeight: 500 }}>AI assistant</h2>
          <p style={{ margin: 0, fontSize: 12, color: 'var(--text-muted)' }}>Ask anything about {company}'s filings</p>
        </div>
      </div>

      {stats && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3,1fr)', gap: 8, marginBottom: 14, flexShrink: 0 }}>
          {[
            ['Reports indexed', `${stats.total_reports} PDFs`],
            ['Text chunks',     `${((stats.total_chunks || 0) / 1000).toFixed(1)}k`],
            ['Year coverage',   stats.year_range],
          ].map(([l, v]) => (
            <div key={l} className="card" style={{ padding: '8px 12px' }}>
              <div style={{ fontSize: 10, color: 'var(--text-muted)' }}>{l}</div>
              <div style={{ fontSize: 13, fontWeight: 500, color: 'var(--text-primary)' }}>{v}</div>
            </div>
          ))}
        </div>
      )}

      <div className="card" style={{ flex: 1, display: 'flex', flexDirection: 'column', overflow: 'hidden', marginBottom: 12 }}>
        <div style={{ flex: 1, overflowY: 'auto', padding: 16, display: 'flex', flexDirection: 'column', gap: 10 }}>
          {messages.map((msg, i) => (
            <div key={i} style={{ display: 'flex', justifyContent: msg.role === 'user' ? 'flex-end' : 'flex-start' }}>
              <div style={{
                maxWidth: '80%', padding: '10px 14px', fontSize: 13, lineHeight: 1.6,
                borderRadius: msg.role === 'user' ? '18px 18px 4px 18px' : '18px 18px 18px 4px',
                background: msg.role === 'user' ? '#7c3aed' : 'var(--bg-secondary)',
                color:      msg.role === 'user' ? '#fff'    : 'var(--text-primary)',
              }}>
                {msg.content}
              </div>
            </div>
          ))}

          {isPending && (
            <div style={{ display: 'flex', justifyContent: 'flex-start' }}>
              <div style={{ padding: '10px 14px', borderRadius: '18px 18px 18px 4px', background: 'var(--bg-secondary)' }}>
                <div style={{ display: 'flex', gap: 4, alignItems: 'center' }}>
                  {[0,1,2].map(i => (
                    <div key={i} style={{
                      width: 6, height: 6, borderRadius: '50%', background: 'var(--text-muted)',
                      animation: `bounce 0.8s ease-in-out ${i * 0.15}s infinite`,
                    }} />
                  ))}
                </div>
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        <div style={{ padding: 10, borderTop: '1px solid var(--border)', display: 'flex', gap: 8 }}>
          <input value={input} onChange={e => setInput(e.target.value)}
            onKeyDown={e => e.key === 'Enter' && !e.shiftKey && handleSend()}
            placeholder={`Ask about ${company}'s filings…`}
            style={{
              flex: 1, padding: '8px 12px', borderRadius: 20, fontSize: 12,
              border: '1px solid var(--border)', background: 'var(--bg-secondary)',
              color: 'var(--text-primary)', outline: 'none', fontFamily: 'DM Sans, sans-serif',
            }} />
          <button onClick={() => handleSend()} disabled={isPending || !input.trim()} style={{
            width: 36, height: 36, borderRadius: '50%', border: 'none',
            background: '#7c3aed', color: '#fff', display: 'flex', alignItems: 'center',
            justifyContent: 'center', cursor: 'pointer',
            opacity: (isPending || !input.trim()) ? 0.5 : 1,
          }}>
            {isPending ? <Loader2 size={14} style={{ animation: 'spin 1s linear infinite' }} /> : <Send size={14} />}
          </button>
        </div>
      </div>

      <div style={{ flexShrink: 0 }}>
        <p style={{ fontSize: 11, color: 'var(--text-muted)', margin: '0 0 6px' }}>Quick questions</p>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
          {QUICK.map(q => (
            <button key={q} onClick={() => handleSend(q)} style={{
              fontSize: 11, padding: '4px 10px', borderRadius: 20,
              border: '1px solid var(--border)', background: 'var(--bg-secondary)',
              color: 'var(--text-secondary)', cursor: 'pointer',
            }}>{q}</button>
          ))}
        </div>
      </div>

      <style>{`
        @keyframes spin   { to { transform: rotate(360deg) } }
        @keyframes bounce { 0%,100%{transform:translateY(0)} 50%{transform:translateY(-4px)} }
      `}</style>
    </div>
  )
}
