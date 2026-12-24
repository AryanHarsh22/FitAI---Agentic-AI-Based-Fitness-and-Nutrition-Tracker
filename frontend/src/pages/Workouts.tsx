import { useState } from 'react'
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, ResponsiveContainer,
} from 'recharts'
import AppShell from '../components/AppShell'
import { useWorkouts, useDeleteWorkout, todayISO } from '../hooks/useApi'
import { Link } from 'react-router-dom'

// ── Helpers ───────────────────────────────────────────────────────────────────

function daysAgo(n: number) {
  return new Date(Date.now() - n * 86400_000).toISOString().slice(0, 10)
}

const RANGES = [
  { label: '7 days',  days: 7  },
  { label: '30 days', days: 30 },
  { label: '90 days', days: 90 },
]

// ── Volume chart ──────────────────────────────────────────────────────────────

function VolumeChart({ sessions }: { sessions: any[] }) {
  // Group by date, sum volume
  const byDate: Record<string, number> = {}
  sessions.forEach(s => {
    byDate[s.workout_date] = (byDate[s.workout_date] ?? 0) + s.total_volume_kg
  })
  const data = Object.entries(byDate)
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([date, vol]) => ({
      date: new Date(date + 'T00:00:00').toLocaleDateString('en', { month: 'short', day: 'numeric' }),
      volume: Math.round(vol),
    }))
  if (data.length === 0) return null
  return (
    <ResponsiveContainer width="100%" height={160}>
      <BarChart data={data} margin={{ top: 4, right: 8, left: -20, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
        <XAxis dataKey="date" tick={{ fill: '#64748b', fontSize: 10 }} axisLine={false} tickLine={false} />
        <YAxis tick={{ fill: '#64748b', fontSize: 10 }} axisLine={false} tickLine={false} />
        <Tooltip
          contentStyle={{ background: '#0f172a', border: '1px solid #334155', borderRadius: 8 }}
          labelStyle={{ color: '#94a3b8' }}
          formatter={(v: number) => [`${v} kg`, 'Volume']}
        />
        <Bar dataKey="volume" fill="#0ea5e9" radius={[4, 4, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  )
}

// ── Session card ──────────────────────────────────────────────────────────────

function SessionCard({ session, onDelete }: { session: any; onDelete: (id: string) => void }) {
  const [expanded, setExpanded] = useState(false)
  const prs = session.exercises.filter((e: any) => e.is_pr)
  return (
    <div className="rounded-xl" style={{ background: '#1e293b' }}>
      <button
        onClick={() => setExpanded(e => !e)}
        className="w-full flex items-center justify-between px-4 py-3 text-left"
      >
        <div>
          <div className="flex items-center gap-2">
            <span className="text-sm font-medium text-white capitalize">
              {session.muscle_groups.length ? session.muscle_groups.join(', ') : 'Workout'}
            </span>
            {prs.length > 0 && (
              <span className="text-xs px-2 py-0.5 rounded-full font-medium" style={{ background: '#fbbf24', color: '#0f172a' }}>
                🏆 {prs.length} PR{prs.length > 1 ? 's' : ''}
              </span>
            )}
          </div>
          <span className="text-xs" style={{ color: '#64748b' }}>
            {new Date(session.workout_date + 'T00:00:00').toLocaleDateString('en', {
              weekday: 'short', month: 'short', day: 'numeric',
            })}
            {' · '}{session.exercises.length} exercise{session.exercises.length !== 1 ? 's' : ''}
          </span>
        </div>
        <div className="flex items-center gap-4">
          <div className="text-right">
            <div className="text-sm font-semibold" style={{ color: '#38bdf8' }}>
              {Math.round(session.total_volume_kg)} kg
            </div>
            <div className="text-xs" style={{ color: '#64748b' }}>volume</div>
          </div>
          <span style={{ color: '#64748b' }}>{expanded ? '▲' : '▼'}</span>
        </div>
      </button>

      {expanded && (
        <div className="border-t px-4 pb-4" style={{ borderColor: '#334155' }}>
          <div className="mt-3 space-y-2">
            {session.exercises.map((ex: any) => (
              <div key={ex.log_id} className="rounded-lg p-3" style={{ background: '#0f172a' }}>
                <div className="flex items-center justify-between">
                  <div>
                    <span className="text-sm font-medium text-white">{ex.exercise_name}</span>
                    {ex.is_pr && <span className="ml-2 text-xs" style={{ color: '#fbbf24' }}>🏆 PR</span>}
                  </div>
                  <span className="text-xs" style={{ color: '#64748b' }}>{Math.round(ex.total_volume_kg)} kg vol</span>
                </div>
                {/* Sets detail */}
                {Array.isArray(ex.sets) && ex.sets.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-2">
                    {ex.sets.map((s: any, i: number) => (
                      <span key={i} className="text-xs px-2 py-1 rounded" style={{ background: '#1e293b', color: '#94a3b8' }}>
                        {s.reps ?? s} × {s.weight_kg ?? '—'}kg
                      </span>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
          {session.notes && (
            <p className="mt-3 text-xs italic" style={{ color: '#64748b' }}>📝 {session.notes}</p>
          )}
          <button
            onClick={() => onDelete(session.id)}
            className="mt-3 text-xs hover:opacity-80"
            style={{ color: '#f87171' }}
          >
            Delete session
          </button>
        </div>
      )}
    </div>
  )
}

// ── Page ──────────────────────────────────────────────────────────────────────

export default function Workouts() {
  const [rangeDays, setRangeDays] = useState(30)
  const startDate = daysAgo(rangeDays)
  const endDate = todayISO()
  const { data: sessions, isLoading } = useWorkouts(startDate, endDate)
  const { mutate: deleteWorkout } = useDeleteWorkout()

  const totalVolume = sessions?.reduce((s, w) => s + w.total_volume_kg, 0) ?? 0
  const prCount = sessions?.flatMap(w => w.exercises).filter(e => e.is_pr).length ?? 0

  return (
    <AppShell>
      <div className="max-w-4xl mx-auto space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <h1 className="text-2xl font-bold text-white">Workouts</h1>
          <Link
            to="/chat"
            className="text-sm px-4 py-2 rounded-lg font-medium hover:opacity-90"
            style={{ background: '#0ea5e9', color: '#fff' }}
          >
            + Log workout with AI
          </Link>
        </div>

        {/* Range selector */}
        <div className="flex gap-2">
          {RANGES.map(({ label, days }) => (
            <button
              key={days}
              onClick={() => setRangeDays(days)}
              className="text-sm px-3 py-1.5 rounded-lg transition-colors"
              style={{
                background: rangeDays === days ? '#0ea5e9' : '#1e293b',
                color: rangeDays === days ? '#fff' : '#94a3b8',
              }}
            >
              {label}
            </button>
          ))}
        </div>

        {/* Summary stats */}
        <div className="grid grid-cols-3 gap-4">
          {[
            { label: 'Sessions',     value: String(sessions?.length ?? 0) },
            { label: 'Total volume', value: `${Math.round(totalVolume / 1000)}k kg` },
            { label: 'Personal records', value: String(prCount), accent: '#fbbf24' },
          ].map(({ label, value, accent }) => (
            <div key={label} className="rounded-xl p-4" style={{ background: '#1e293b' }}>
              <div className="text-xs" style={{ color: '#64748b' }}>{label}</div>
              <div className="text-2xl font-bold mt-1" style={{ color: accent ?? '#f1f5f9' }}>{value}</div>
            </div>
          ))}
        </div>

        {/* Volume chart */}
        {sessions && sessions.length > 0 && (
          <div className="rounded-xl p-5" style={{ background: '#1e293b' }}>
            <h2 className="text-sm font-semibold text-white mb-4">Volume per session</h2>
            <VolumeChart sessions={sessions} />
          </div>
        )}

        {/* Session list */}
        <div>
          <h2 className="text-sm font-semibold text-white mb-3">Sessions</h2>
          {isLoading ? (
            <p className="text-sm" style={{ color: '#64748b' }}>Loading…</p>
          ) : !sessions || sessions.length === 0 ? (
            <div className="rounded-xl p-6 text-center" style={{ background: '#1e293b' }}>
              <p className="text-sm" style={{ color: '#64748b' }}>No workouts logged in this period.</p>
              <Link to="/chat" className="text-sm mt-2 inline-block" style={{ color: '#0ea5e9' }}>
                Log a workout with AI →
              </Link>
            </div>
          ) : (
            <div className="space-y-2">
              {sessions.map(session => (
                <SessionCard key={session.id} session={session} onDelete={deleteWorkout} />
              ))}
            </div>
          )}
        </div>
      </div>
    </AppShell>
  )
}
