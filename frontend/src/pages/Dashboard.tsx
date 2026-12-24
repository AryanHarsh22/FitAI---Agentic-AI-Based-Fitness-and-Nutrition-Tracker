import { Link } from 'react-router-dom'
import {
  RadialBarChart, RadialBar, ResponsiveContainer,
  AreaChart, Area, XAxis, YAxis, Tooltip, CartesianGrid,
} from 'recharts'
import AppShell from '../components/AppShell'
import {
  useDailyNutrition,
  useLatestBodyMetric,
  useWorkouts,
  useWeeklyNutrition,
  useProfile,
  todayISO,
} from '../hooks/useApi'

// ── Helpers ───────────────────────────────────────────────────────────────────

function pct(value: number, target: number) {
  if (!target) return 0
  return Math.min(100, Math.round((value / target) * 100))
}

function MacroBar({ label, value, target, color }: { label: string; value: number; target: number; color: string }) {
  const p = pct(value, target)
  return (
    <div className="space-y-1">
      <div className="flex justify-between text-xs" style={{ color: '#94a3b8' }}>
        <span>{label}</span>
        <span>{Math.round(value)}g / {Math.round(target)}g</span>
      </div>
      <div className="h-2 rounded-full" style={{ background: '#1e293b' }}>
        <div
          className="h-2 rounded-full transition-all"
          style={{ width: `${p}%`, background: color }}
        />
      </div>
    </div>
  )
}

function StatCard({ label, value, sub, accent }: { label: string; value: string; sub?: string; accent?: string }) {
  return (
    <div className="rounded-xl p-4 flex flex-col gap-1" style={{ background: '#1e293b' }}>
      <span className="text-xs font-medium" style={{ color: '#64748b' }}>{label}</span>
      <span className="text-2xl font-bold" style={{ color: accent ?? '#f1f5f9' }}>{value}</span>
      {sub && <span className="text-xs" style={{ color: '#64748b' }}>{sub}</span>}
    </div>
  )
}

// ── Calorie ring (radial bar) ─────────────────────────────────────────────────

function CalorieRing({ consumed, target }: { consumed: number; target: number }) {
  const p = pct(consumed, target)
  const data = [{ value: p, fill: '#0ea5e9' }]
  return (
    <div className="relative flex items-center justify-center" style={{ width: 140, height: 140 }}>
      <ResponsiveContainer width={140} height={140}>
        <RadialBarChart
          innerRadius={50}
          outerRadius={68}
          data={data}
          startAngle={90}
          endAngle={-270}
        >
          <RadialBar dataKey="value" cornerRadius={6} background={{ fill: '#1e293b' }} />
        </RadialBarChart>
      </ResponsiveContainer>
      <div className="absolute text-center pointer-events-none">
        <div className="text-xl font-bold text-white">{Math.round(consumed)}</div>
        <div className="text-xs" style={{ color: '#64748b' }}>/ {Math.round(target)} kcal</div>
      </div>
    </div>
  )
}

// ── Weekly calories area chart ────────────────────────────────────────────────

function WeeklyChart({ days }: { days: { date: string; calories_consumed: number; calorie_target: number }[] }) {
  const formatted = days.map(d => ({
    day: new Date(d.date + 'T00:00:00').toLocaleDateString('en', { weekday: 'short' }),
    consumed: Math.round(d.calories_consumed),
    target: Math.round(d.calorie_target),
  }))
  return (
    <ResponsiveContainer width="100%" height={160}>
      <AreaChart data={formatted} margin={{ top: 4, right: 8, left: -20, bottom: 0 }}>
        <defs>
          <linearGradient id="cGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="#0ea5e9" stopOpacity={0.3} />
            <stop offset="95%" stopColor="#0ea5e9" stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
        <XAxis dataKey="day" tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} />
        <YAxis tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} />
        <Tooltip
          contentStyle={{ background: '#0f172a', border: '1px solid #334155', borderRadius: 8 }}
          labelStyle={{ color: '#94a3b8' }}
          itemStyle={{ color: '#38bdf8' }}
        />
        <Area type="monotone" dataKey="consumed" stroke="#0ea5e9" fill="url(#cGrad)" strokeWidth={2} dot={false} name="Calories" />
        <Area type="monotone" dataKey="target" stroke="#334155" fill="none" strokeWidth={1} strokeDasharray="4 2" dot={false} name="Target" />
      </AreaChart>
    </ResponsiveContainer>
  )
}

// ── Page ──────────────────────────────────────────────────────────────────────

export default function Dashboard() {
  const today = todayISO()
  const { data: nutrition, isLoading: loadN } = useDailyNutrition(today)
  const { data: weekly, isLoading: loadW } = useWeeklyNutrition()
  const { data: latestMetric } = useLatestBodyMetric()
  const { data: profileData } = useProfile()

  // last 7 days of workouts
  const sevenDaysAgo = new Date(Date.now() - 7 * 86400_000).toISOString().slice(0, 10)
  const { data: workouts } = useWorkouts(sevenDaysAgo, today)

  const workoutCount = workouts?.length ?? 0
  const targetDays = profileData?.profile?.workout_days_per_week ?? 4

  return (
    <AppShell>
      <div className="max-w-5xl mx-auto space-y-6">
        {/* Header */}
        <div>
          <h1 className="text-2xl font-bold text-white">Dashboard</h1>
          <p className="text-sm mt-1" style={{ color: '#64748b' }}>
            {new Date().toLocaleDateString('en', { weekday: 'long', month: 'long', day: 'numeric' })}
          </p>
        </div>

        {/* Top stats row */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <StatCard
            label="Current Weight"
            value={latestMetric ? `${latestMetric.weight_kg} kg` : '—'}
            sub={latestMetric ? new Date(latestMetric.measured_at).toLocaleDateString() : 'No data yet'}
          />
          <StatCard
            label="Workouts this week"
            value={`${workoutCount} / ${targetDays}`}
            sub="sessions completed"
            accent={workoutCount >= targetDays ? '#4ade80' : '#f1f5f9'}
          />
          <StatCard
            label="Calories remaining"
            value={nutrition ? `${Math.round(nutrition.calories_remaining)}` : '—'}
            sub="kcal left today"
            accent={
              nutrition && nutrition.calories_remaining < 0 ? '#f87171' :
              nutrition && nutrition.calories_remaining < 200 ? '#fbbf24' : '#4ade80'
            }
          />
          <StatCard
            label="Protein today"
            value={nutrition ? `${Math.round(nutrition.protein_g)}g` : '—'}
            sub={nutrition ? `target ${Math.round(nutrition.protein_target_g)}g` : ''}
            accent="#a78bfa"
          />
        </div>

        {/* Middle: calorie ring + macros | weekly chart */}
        <div className="grid md:grid-cols-2 gap-4">
          {/* Today's nutrition card */}
          <div className="rounded-xl p-5 space-y-5" style={{ background: '#1e293b' }}>
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white">Today's Nutrition</h2>
              <Link to="/nutrition" className="text-xs" style={{ color: '#0ea5e9' }}>Log meal →</Link>
            </div>
            {loadN ? (
              <p className="text-sm" style={{ color: '#64748b' }}>Loading…</p>
            ) : nutrition ? (
              <>
                <div className="flex items-center gap-6">
                  <CalorieRing consumed={nutrition.calories_consumed} target={nutrition.calorie_target} />
                  <div className="flex-1 space-y-3">
                    <MacroBar label="Protein" value={nutrition.protein_g} target={nutrition.protein_target_g} color="#a78bfa" />
                    <MacroBar label="Carbs"   value={nutrition.carbs_g}   target={nutrition.carbs_target_g}   color="#34d399" />
                    <MacroBar label="Fats"    value={nutrition.fats_g}    target={nutrition.fats_target_g}    color="#fbbf24" />
                  </div>
                </div>
              </>
            ) : (
              <p className="text-sm" style={{ color: '#64748b' }}>No meals logged yet today.</p>
            )}
          </div>

          {/* Weekly calories chart */}
          <div className="rounded-xl p-5" style={{ background: '#1e293b' }}>
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-sm font-semibold text-white">Calories — last 7 days</h2>
              <Link to="/nutrition" className="text-xs" style={{ color: '#0ea5e9' }}>Details →</Link>
            </div>
            {loadW ? (
              <p className="text-sm" style={{ color: '#64748b' }}>Loading…</p>
            ) : weekly?.days ? (
              <WeeklyChart days={weekly.days} />
            ) : (
              <p className="text-sm" style={{ color: '#64748b' }}>No data yet.</p>
            )}
          </div>
        </div>

        {/* Recent workouts */}
        <div className="rounded-xl p-5" style={{ background: '#1e293b' }}>
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold text-white">Recent Workouts</h2>
            <Link to="/workouts" className="text-xs" style={{ color: '#0ea5e9' }}>All workouts →</Link>
          </div>
          {!workouts || workouts.length === 0 ? (
            <p className="text-sm" style={{ color: '#64748b' }}>No workouts logged this week. <Link to="/chat" style={{ color: '#0ea5e9' }}>Log one with AI →</Link></p>
          ) : (
            <div className="space-y-2">
              {workouts.slice(0, 4).map(w => (
                <div key={w.id} className="flex items-center justify-between rounded-lg px-4 py-3" style={{ background: '#0f172a' }}>
                  <div>
                    <p className="text-sm font-medium text-white">
                      {w.muscle_groups.length ? w.muscle_groups.join(', ') : 'Workout'}
                    </p>
                    <p className="text-xs" style={{ color: '#64748b' }}>
                      {new Date(w.workout_date + 'T00:00:00').toLocaleDateString('en', { weekday: 'short', month: 'short', day: 'numeric' })}
                      {' · '}{w.exercises.length} exercise{w.exercises.length !== 1 ? 's' : ''}
                    </p>
                  </div>
                  <div className="text-right">
                    <p className="text-sm font-semibold" style={{ color: '#38bdf8' }}>{Math.round(w.total_volume_kg)} kg</p>
                    <p className="text-xs" style={{ color: '#64748b' }}>volume</p>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Quick actions */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {[
            { to: '/chat', emoji: '🍗', label: 'Log Meal' },
            { to: '/chat', emoji: '🏋️', label: 'Log Workout' },
            { to: '/nutrition', emoji: '📊', label: 'View Nutrition' },
            { to: '/progress', emoji: '📈', label: 'Weekly Progress' },
          ].map(({ to, emoji, label }) => (
            <Link
              key={label}
              to={to}
              className="rounded-xl p-4 flex flex-col items-center gap-2 text-center transition-colors hover:opacity-90"
              style={{ background: '#1e293b' }}
            >
              <span className="text-2xl">{emoji}</span>
              <span className="text-xs font-medium" style={{ color: '#94a3b8' }}>{label}</span>
            </Link>
          ))}
        </div>
      </div>
    </AppShell>
  )
}
