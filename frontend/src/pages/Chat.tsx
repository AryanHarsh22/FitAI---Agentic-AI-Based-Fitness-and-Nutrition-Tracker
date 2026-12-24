import { useState, useRef, useEffect } from 'react'
import AppShell from '../components/AppShell'
import { useChatHistory, useSendMessage, todayISO } from '../hooks/useApi'

// ── Types ─────────────────────────────────────────────────────────────────────

interface LocalMessage {
  id: string
  role: 'user' | 'assistant'
  message: string
  agent_used?: string | null
  pending?: boolean
}

// ── Agent badge ───────────────────────────────────────────────────────────────

const AGENT_LABELS: Record<string, string> = {
  nutrition:       '🥗 Nutrition',
  workout:         '🏋️ Workout',
  profile:         '👤 Profile',
  progress:        '📈 Progress',
  recommendation:  '💡 Recommendation',
  general:         '💬 General',
  stub:            '💬 General',
}

function AgentBadge({ agent }: { agent: string | null | undefined }) {
  if (!agent) return null
  const label = AGENT_LABELS[agent] ?? agent
  return (
    <span
      className="text-xs px-2 py-0.5 rounded-full"
      style={{ background: '#1e293b', color: '#64748b' }}
    >
      {label}
    </span>
  )
}

// ── Confirmation card ─────────────────────────────────────────────────────────

function ConfirmationCard({ onConfirm, onCancel }: { onConfirm: () => void; onCancel: () => void }) {
  return (
    <div className="rounded-xl p-4 mt-2 border" style={{ background: '#1e293b', borderColor: '#fbbf24' }}>
      <p className="text-sm text-white mb-3">
        I need a bit more info to log this accurately. Please specify the quantity in grams, or confirm you'd like to proceed with an estimate.
      </p>
      <div className="flex gap-2">
        <button
          onClick={onConfirm}
          className="text-sm px-3 py-1.5 rounded-lg font-medium"
          style={{ background: '#0ea5e9', color: '#fff' }}
        >
          Use estimate
        </button>
        <button
          onClick={onCancel}
          className="text-sm px-3 py-1.5 rounded-lg font-medium"
          style={{ background: '#334155', color: '#94a3b8' }}
        >
          Cancel
        </button>
      </div>
    </div>
  )
}

// ── Message bubble ─────────────────────────────────────────────────────────────

function Bubble({ msg }: { msg: LocalMessage }) {
  const isUser = msg.role === 'user'
  return (
    <div className={`flex flex-col gap-1 ${isUser ? 'items-end' : 'items-start'}`}>
      {!isUser && <AgentBadge agent={msg.agent_used} />}
      <div
        className="max-w-[80%] rounded-2xl px-4 py-3 text-sm leading-relaxed"
        style={isUser
          ? { background: '#0ea5e9', color: '#fff', borderBottomRightRadius: 4 }
          : { background: '#1e293b', color: '#e2e8f0', borderBottomLeftRadius: 4 }
        }
      >
        {msg.pending ? (
          <span className="animate-pulse" style={{ color: '#64748b' }}>Thinking…</span>
        ) : (
          <span style={{ whiteSpace: 'pre-wrap' }}>{msg.message}</span>
        )}
      </div>
    </div>
  )
}

// ── Suggestion chips ──────────────────────────────────────────────────────────

const SUGGESTIONS = [
  'I ate 200g chicken and 2 rotis for lunch',
  'Log bench press 4×8 at 70 kg',
  'How many calories have I had today?',
  'How did I do this week?',
  'Give me recommendations',
]

// ── Page ──────────────────────────────────────────────────────────────────────

export default function Chat() {
  const { data: history, isLoading } = useChatHistory()
  const { mutate: sendMessage, isPending } = useSendMessage()

  const [messages, setMessages] = useState<LocalMessage[]>([])
  const [input, setInput] = useState('')
  const [needsConfirmation, setNeedsConfirmation] = useState(false)
  const [pendingMessage, setPendingMessage] = useState<string | null>(null)
  const bottomRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)

  // Seed from server history once loaded
  const seeded = useRef(false)
  useEffect(() => {
    if (history && !seeded.current) {
      seeded.current = true
      setMessages(
        history.map(h => ({
          id: h.id,
          role: h.role,
          message: h.message,
          agent_used: h.agent_used,
        }))
      )
    }
  }, [history])

  // Scroll to bottom on new message
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  function submit(text: string) {
    if (!text.trim() || isPending) return
    const userMsg: LocalMessage = {
      id: `local-${Date.now()}`,
      role: 'user',
      message: text.trim(),
    }
    const thinkingMsg: LocalMessage = {
      id: `thinking-${Date.now()}`,
      role: 'assistant',
      message: '',
      pending: true,
    }
    setMessages(prev => [...prev, userMsg, thinkingMsg])
    setInput('')
    setPendingMessage(text.trim())

    sendMessage(
      { message: text.trim(), active_date: todayISO() },
      {
        onSuccess(data) {
          setMessages(prev =>
            prev
              .filter(m => !m.pending)
              .concat({
                id: `reply-${Date.now()}`,
                role: 'assistant',
                message: data.response,
                agent_used: data.agent_used,
              })
          )
          if (data.needs_confirmation) {
            setNeedsConfirmation(true)
          }
          setPendingMessage(null)
        },
        onError() {
          setMessages(prev =>
            prev
              .filter(m => !m.pending)
              .concat({
                id: `err-${Date.now()}`,
                role: 'assistant',
                message: 'Something went wrong. Please try again.',
              })
          )
          setPendingMessage(null)
        },
      }
    )
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      submit(input)
    }
  }

  function handleConfirm() {
    setNeedsConfirmation(false)
    if (pendingMessage) {
      submit(pendingMessage + ' — please use a standard serving size estimate')
    }
  }

  function handleCancel() {
    setNeedsConfirmation(false)
    setPendingMessage(null)
  }

  const showSuggestions = messages.length === 0 && !isLoading

  return (
    <AppShell>
      <div className="flex flex-col h-full max-w-3xl mx-auto" style={{ maxHeight: 'calc(100vh - 7rem)' }}>
        {/* Header */}
        <div className="mb-4 shrink-0">
          <h1 className="text-2xl font-bold text-white">AI Chat</h1>
          <p className="text-sm mt-1" style={{ color: '#64748b' }}>
            Log meals, workouts, or ask anything about your fitness.
          </p>
        </div>

        {/* Message area */}
        <div className="flex-1 overflow-y-auto space-y-4 pr-1 pb-2">
          {isLoading && (
            <p className="text-sm text-center" style={{ color: '#64748b' }}>Loading history…</p>
          )}

          {/* Greeting / suggestions */}
          {showSuggestions && (
            <div className="space-y-4 py-8">
              <div className="text-center">
                <div className="text-4xl mb-3">🤖</div>
                <h2 className="text-lg font-semibold text-white">Hi! I'm your FitAI assistant.</h2>
                <p className="text-sm mt-1" style={{ color: '#64748b' }}>
                  Describe what you ate, log a workout, or ask how you're doing.
                </p>
              </div>
              <div className="flex flex-wrap gap-2 justify-center">
                {SUGGESTIONS.map(s => (
                  <button
                    key={s}
                    onClick={() => submit(s)}
                    className="text-sm px-3 py-2 rounded-xl transition-colors hover:opacity-80"
                    style={{ background: '#1e293b', color: '#94a3b8', border: '1px solid #334155' }}
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map(msg => (
            <Bubble key={msg.id} msg={msg} />
          ))}

          {/* Confirmation prompt */}
          {needsConfirmation && (
            <ConfirmationCard onConfirm={handleConfirm} onCancel={handleCancel} />
          )}

          <div ref={bottomRef} />
        </div>

        {/* Input */}
        <div
          className="shrink-0 mt-3 rounded-2xl flex items-end gap-2 px-4 py-3"
          style={{ background: '#1e293b', border: '1px solid #334155' }}
        >
          <textarea
            ref={inputRef}
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Message FitAI… (Enter to send, Shift+Enter for newline)"
            rows={1}
            className="flex-1 resize-none bg-transparent text-sm text-white placeholder:text-slate-500 outline-none"
            style={{ maxHeight: 120, overflowY: 'auto' }}
          />
          <button
            onClick={() => submit(input)}
            disabled={!input.trim() || isPending}
            className="shrink-0 w-9 h-9 rounded-xl flex items-center justify-center transition-opacity disabled:opacity-30"
            style={{ background: '#0ea5e9' }}
          >
            <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
              <path d="M14 8L2 2l2.5 6L2 14l12-6z" fill="white" />
            </svg>
          </button>
        </div>
      </div>
    </AppShell>
  )
}
