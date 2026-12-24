import { useState } from 'react'
import {
  LineChart, Line, BarChart, Bar, Cell,
  XAxis, YAxis, Tooltip, CartesianGrid, ResponsiveContainer,
} from 'recharts'
import AppShell from '../components/AppShell'
import { useWeeklyNutrition, useWorkouts, useBodyMetrics, useProfile, todayISO } from '../hooks/useApi'
import { Link } from 'react-router-dom'

// ── Helpers ───────────────────────────────────────────────────────────────────

function daysAgo(n: number) {
  return new Date(Date.now() - n * 86400_000).toISOString().slice(0, 10)
}

function avg(arr: number[]) {
  return arr.length ? arr.reduce((a, b) => a + b, 0) / arr.length : 0
}

// ── Weight trend chart ────────────────────────────────────────────────────────

function WeightChart({ metrics }: { metrics: any[] }) {
  const data = metrics.map(m => ({
    date: new Date(m.measured_at).toLocaleDateString('en', { month: 'short', day: 'numeric' }),
    weight: Number(m.weight_kg.toFixed(1)),
  }))
  return (
    <ResponsiveContainer width="100%" height={160}>
      <LineChart data={data} margin={{ top: 4, right: 8, left: -20, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
        <XAxis dataKey="date" tick={{ fill: '#64748b', fontSize: 10 }} axisLine={false} tickLine={false} />
        <YAxis
          tick={{ fill: '#64748b', fontSize: 10 }}
          axisLine={false}
          tickLine={false}
          domain={['dataMin - 1', 'dataMax + 1']}
        />
        <Tooltip
          contentStyle={{ background: '#0f172a', border: '1px solid #334155', borderRadius: 8 }}
          labelStyle={{ color: '#94a3b8' }}
          formatter={(v: number) => [`${v} kg`, 'Weight']}
        />
        <Line type="monotone" dataKey="weight" stroke="#0ea5e9" strokeWidth={2} dot={{ fill: '#0ea5e9', r: 3 }} />
      </LineChart>
    </ResponsiveContainer>
  )
}

// ── Calorie adherence chart ───────────────────────────────────────────────────

function CalorieAdherenceChart({ days }: { days: any[] }) {
  const data = days.map(d => {
    const target = d.calorie_target || 0
    const consumed = d.calories_consumed || 0
    const pct = target ? Math.round((consumed / target) * 100) : 0
    return {
      day: new Date(d.date + 'T00:00:00').toLocaleDateString('en', { weekday: 'short' }),
      adherence: pct,
      fill: pct >= 90 && pct <= 110 ? '#4ade80' : pct < 70 ? '#f87171' : '#fbbf24',
    }
  })
  return (
    <ResponsiveContainer width="100%" height={140}>
      <BarChart data={data} margin={{ top: 4, right: 8, left: -20, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
        <XAxis dataKey="day" tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} />
        <YAxis tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} domain={[0, 120]} />
        <Tooltip
          contentStyle={{ background: '#0f172a', border: '1px solid #334155', borderRadius: 8 }}
          labelStyle={{ color: '#94a3b8' }}
          formatter={(v: number) => [`${v}%`, 'Calorie target']}
        />
        <Bar dataKey="adherence" radius={[4, 4, 0, 0]}>
          {data.map((entry, i) => (
            <Cell key={i} fill={entry.fill} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}

// ── Insight card ──────────────────────────────────────────────────────────────

function InsightCard({ emoji, label, value, sub, accent }: {
  emoji: string; label: string; value: string; sub?: string; accent?: string
}) {
  return (
    <div className="rounded-xl p-4 flex items-start gap-3" style={{ background: '#1e293b' }}>
      <span className="text-2xl">{emoji}</span>
      <div>
        <div className="text-xs" style={{ color: '#64748b' }}>{label}</div>
        <div className="text-lg font-bold" style={{ color: accent ?? '#f1f5f9' }}>{value}</div>
        {sub && <div className="text-xs mt-0.5" style={{ color: '#64748b' }}>{sub}</div>}
      </div>
    </div>
  )
}

// ── Page ──────────────────────────────────────────────────────────────────────

type Range = '7d' | '30d'

export default function Progress() {
  const [range, setRange] = useState<Range>('7d')
  const metricDays = range === '7d' ? 7 : 30
  const workoutDays = range === '7d' ? 7 : 30

  const { data: weekly } = useWeeklyNutrition()
  const { data: metrics } = useBodyMetrics(metricDays)
  const { data: workouts } = useWorkouts(daysAgo(workoutDays), todayISO())
  const { data: profileData } = useProfile()

  // Weight trend
  const hasWeightData = metrics && metrics.length >= 2
  const weightChange = hasWeightData
    ? Number((metrics[metrics.length - 1].weight_kg - metrics[0].weight_kg).toFixed(1))
    : null

  // Workout stats
  const sessionCount = workouts?.length ?? 0
  const targetSessions = (profileData?.profile?.workout_days_per_week ?? 4) * (workoutDays / 7)
  const prCount = workouts?.flatMap(w => w.exercises).filter(e => e.is_pr).length ?? 0
  const totalVolume = workouts?.reduce((s, w) => s + w.total_volume_kg, 0) ?? 0

  // Nutrition adherence
  const days = weekly?.days ?? []
  const daysWithData = days.filter(d => d.calories_consumed > 0)
  const avgCalories = avg(daysWithData.map(d => d.calories_consumed))
  const calorieTarget = days[0]?.calorie_target ?? 0
  const nutritionDaysOnTarget = daysWithData.filter(d => {
    const p = calorieTarget ? d.calories_consumed / calorieTarget : 0
    return p >= 0.9 && p <= 1.1
  }).length
  const avgProtein = avg(daysWithData.map(d => d.protein_g))

  return (
    <AppShell>
      <div className="max-w-4xl mx-auto space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-white">Progress</h1>
            <p className="text-sm mt-1" style={{ color: '#64748b' }}>
              Your fitness journey at a glance
            </p>
          </div>
          <Link
            to="/chat"
            className="text-sm px-4 py-2 rounded-lg font-medium hover:opacity-90"
            style={{ background: '#0ea5e9', color: '#fff' }}
          >
            💡 Get AI recommendations
          </Link>
        </div>

        {/* Range toggle */}
        <div className="flex gap-2">
          {(['7d', '30d'] as Range[]).map(r => (
            <button
              key={r}
              onClick={() => setRange(r)}
              className="text-sm px-3 py-1.5 rounded-lg transition-colors"
              style={{
                background: range === r ? '#0ea5e9' : '#1e293b',
                color: range === r ? '#fff' : '#94a3b8',
              }}
            >
              {r === '7d' ? 'Last 7 days' : 'Last 30 days'}
            </button>
          ))}
        </div>

        {/* Key insight cards */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <InsightCard
            emoji="🏋️"
            label="Workouts completed"
            value={`${sessionCount} / ${Math.round(targetSessions)}`}
            sub="vs target"
            accent={sessionCount >= targetSessions ? '#4ade80' : '#fbbf24'}
          />
          <InsightCard
            emoji="🏆"
            label="Personal records"
            value={String(prCount)}
            sub="this period"
            accent={prCount > 0 ? '#fbbf24' : '#f1f5f9'}
          />
          <InsightCard
            emoji="🔥"
            label="Avg daily calories"
            value={daysWithData.length ? `${Math.round(avgCalories)}` : '—'}
            sub={calorieTarget ? `target ${Math.round(calorieTarget)} kcal` : 'no target set'}
          />
          <InsightCard
            emoji="💪"
            label="Avg daily protein"
            value={daysWithData.length ? `${Math.round(avgProtein)}g` : '—'}
            sub={profileData?.nutrition_targets ? `target ${Math.round(profileData.nutrition_targets.protein_target_g)}g` : ''}
          />
        </div>

        {/* Body weight trend */}
        <div className="rounded-xl p-5" style={{ background: '#1e293b' }}>
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold text-white">Body Weight</h2>
            {weightChange !== null && (
              <span
                className="text-sm font-semibold"
                style={{ color: weightChange < 0 ? '#4ade80' : weightChange > 0 ? '#f87171' : '#94a3b8' }}
              >
                {weightChange > 0 ? '+' : ''}{weightChange} kg
              </span>
            )}
          </div>
          {!metrics || metrics.length === 0 ? (
            <p className="text-sm" style={{ color: '#64748b' }}>
              No weight entries yet.{' '}
              <Link to="/chat" style={{ color: '#0ea5e9' }}>Log your weight →</Link>
            </p>
          ) : metrics.length === 1 ? (
            <p className="text-sm" style={{ color: '#64748b' }}>
              Only one entry recorded — log more to see a trend.
            </p>
          ) : (
            <WeightChart metrics={metrics} />
          )}
        </div>

        {/* Calorie adherence */}
        {days.length > 0 && (
          <div className="rounded-xl p-5" style={{ background: '#1e293b' }}>
            <div className="flex items-center justify-between mb-1">
              <h2 className="text-sm font-semibold text-white">Calorie Target Adherence (7 days)</h2>
              <span className="text-xs" style={{ color: '#64748b' }}>
                {nutritionDaysOnTarget} / {daysWithData.length} days on target
              </span>
            </div>
            <p className="text-xs mb-4" style={{ color: '#64748b' }}>
              Green = within 10% of target · Yellow = off by 10–30% · Red = off by &gt;30%
            </p>
            <CalorieAdherenceChart days={days} />
          </div>
        )}

        {/* Workout volume breakdown */}
        {workouts && workouts.length > 0 && (
          <div className="rounded-xl p-5" style={{ background: '#1e293b' }}>
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-sm font-semibold text-white">Total Volume Lifted</h2>
              <span className="text-sm font-semibold" style={{ color: '#38bdf8' }}>
                {Math.round(totalVolume / 1000)}k kg
              </span>
            </div>
            {/* Muscle group breakdown */}
            {(() => {
              const mgCount: Record<string, number> = {}
              workouts.forEach(w => w.muscle_groups.forEach(mg => {
                mgCount[mg] = (mgCount[mg] ?? 0) + 1
              }))
              const sorted = Object.entries(mgCount).sort(([, a], [, b]) => b - a)
              return (
                <div className="space-y-2">
                  {sorted.slice(0, 6).map(([mg, count]) => (
                    <div key={mg} className="space-y-1">
                      <div className="flex justify-between text-xs">
                        <span className="capitalize text-white">{mg}</span>
                        <span style={{ color: '#64748b' }}>{count} session{count !== 1 ? 's' : ''}</span>
                      </div>
                      <div className="h-2 rounded-full" style={{ background: '#0f172a' }}>
                        <div
                          className="h-2 rounded-full"
                          style={{
                            width: `${Math.round((count / sessionCount) * 100)}%`,
                            background: '#0ea5e9',
                          }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              )
            })()}
          </div>
        )}

        {/* PRs this period */}
        {prCount > 0 && (
          <div className="rounded-xl p-5" style={{ background: '#1e293b' }}>
            <h2 className="text-sm font-semibold text-white mb-3">🏆 Personal Records</h2>
            <div className="space-y-2">
              {workouts
                ?.flatMap(w =>
                  w.exercises
                    .filter(e => e.is_pr)
                    .map(e => ({
                      date: w.workout_date,
                      name: e.exercise_name,
                      volume: e.total_volume_kg,
                    }))
                )
                .map((pr, i) => (
                  <div key={i} className="flex justify-between items-center rounded-lg px-3 py-2" style={{ background: '#0f172a' }}>
                    <div>
                      <span className="text-sm text-white font-medium">{pr.name}</span>
                      <span className="ml-2 text-xs" style={{ color: '#64748b' }}>
                        {new Date(pr.date + 'T00:00:00').toLocaleDateString('en', { month: 'short', day: 'numeric' })}
                      </span>
                    </div>
                    <span className="text-sm font-semibold" style={{ color: '#fbbf24' }}>
                      {Math.round(pr.volume)} kg vol
                    </span>
                  </div>
                ))}
            </div>
          </div>
        )}

        {/* CTA if no data */}
        {sessionCount === 0 && daysWithData.length === 0 && (
          <div className="rounded-xl p-8 text-center" style={{ background: '#1e293b' }}>
            <div className="text-4xl mb-3">📊</div>
            <h2 className="text-lg font-semibold text-white">Nothing to show yet</h2>
            <p className="text-sm mt-1 mb-4" style={{ color: '#64748b' }}>
              Log some meals and workouts to start seeing your progress here.
            </p>
            <Link
              to="/chat"
              className="text-sm px-4 py-2 rounded-lg font-medium"
              style={{ background: '#0ea5e9', color: '#fff' }}
            >
              Start with AI Chat →
            </Link>
          </div>
        )}
      </div>
    </AppShell>
  )
}
