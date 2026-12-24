import { useState } from 'react'
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, ResponsiveContainer, Cell,
} from 'recharts'
import AppShell from '../components/AppShell'
import {
  useDailyNutrition,
  useMeals,
  useDeleteMeal,
  useWeeklyNutrition,
  todayISO,
} from '../hooks/useApi'
import { Link } from 'react-router-dom'

// ── Helpers ───────────────────────────────────────────────────────────────────

function pct(value: number, target: number) {
  return target ? Math.min(100, Math.round((value / target) * 100)) : 0
}

function RingProgress({ value, max, color, label, sub }: {
  value: number; max: number; color: string; label: string; sub: string
}) {
  const r = 32
  const circ = 2 * Math.PI * r
  const fill = max ? Math.min(1, value / max) : 0
  return (
    <div className="flex flex-col items-center gap-1">
      <svg width={80} height={80} viewBox="0 0 80 80">
        <circle cx={40} cy={40} r={r} fill="none" stroke="#1e293b" strokeWidth={6} />
        <circle
          cx={40} cy={40} r={r} fill="none"
          stroke={color} strokeWidth={6}
          strokeDasharray={circ}
          strokeDashoffset={circ * (1 - fill)}
          strokeLinecap="round"
          transform="rotate(-90 40 40)"
        />
        <text x={40} y={38} textAnchor="middle" fill="#f1f5f9" fontSize={13} fontWeight={700}>{Math.round(value)}</text>
        <text x={40} y={52} textAnchor="middle" fill="#64748b" fontSize={10}>{sub}</text>
      </svg>
      <span className="text-xs" style={{ color: '#94a3b8' }}>{label}</span>
    </div>
  )
}

function MealCard({ meal, onDelete }: { meal: any; onDelete: (id: string) => void }) {
  const [expanded, setExpanded] = useState(false)
  return (
    <div className="rounded-xl" style={{ background: '#1e293b' }}>
      <button
        onClick={() => setExpanded(e => !e)}
        className="w-full flex items-center justify-between px-4 py-3 text-left"
      >
        <div>
          <span className="text-sm font-medium capitalize text-white">{meal.meal_type}</span>
          <span className="ml-2 text-xs" style={{ color: '#64748b' }}>
            {new Date(meal.logged_at).toLocaleTimeString('en', { hour: '2-digit', minute: '2-digit' })}
          </span>
        </div>
        <div className="flex items-center gap-4">
          <span className="text-sm font-semibold" style={{ color: '#38bdf8' }}>
            {Math.round(meal.total_calories)} kcal
          </span>
          <span style={{ color: '#64748b' }}>{expanded ? '▲' : '▼'}</span>
        </div>
      </button>
      {expanded && (
        <div className="border-t px-4 pb-4 space-y-3" style={{ borderColor: '#334155' }}>
          {/* Per-item list */}
          <div className="space-y-1 mt-3">
            {meal.items.map((item: any) => (
              <div key={item.id} className="flex justify-between text-sm">
                <span className="text-white">{item.food_name} <span className="text-xs" style={{ color: '#64748b' }}>({item.quantity_grams}g)</span></span>
                <span style={{ color: '#94a3b8' }}>{Math.round(item.calories)} kcal</span>
              </div>
            ))}
          </div>
          {/* Macro summary */}
          <div className="grid grid-cols-3 gap-2 pt-2 border-t" style={{ borderColor: '#334155' }}>
            {[
              { label: 'Protein', value: meal.total_protein, color: '#a78bfa', unit: 'g' },
              { label: 'Carbs',   value: meal.total_carbs,   color: '#34d399', unit: 'g' },
              { label: 'Fats',    value: meal.total_fats,    color: '#fbbf24', unit: 'g' },
            ].map(({ label, value, color, unit }) => (
              <div key={label} className="text-center">
                <div className="text-sm font-semibold" style={{ color }}>{Math.round(value)}{unit}</div>
                <div className="text-xs" style={{ color: '#64748b' }}>{label}</div>
              </div>
            ))}
          </div>
          <button
            onClick={() => onDelete(meal.id)}
            className="text-xs mt-1 hover:opacity-80"
            style={{ color: '#f87171' }}
          >
            Delete meal
          </button>
        </div>
      )}
    </div>
  )
}

// ── Weekly macro bar chart ────────────────────────────────────────────────────

function WeeklyMacroChart({ days }: { days: any[] }) {
  const data = days.map(d => ({
    day: new Date(d.date + 'T00:00:00').toLocaleDateString('en', { weekday: 'short' }),
    Protein: Math.round(d.protein_g),
    Carbs: Math.round(d.carbs_g),
    Fats: Math.round(d.fats_g),
  }))
  return (
    <ResponsiveContainer width="100%" height={160}>
      <BarChart data={data} margin={{ top: 4, right: 8, left: -20, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
        <XAxis dataKey="day" tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} />
        <YAxis tick={{ fill: '#64748b', fontSize: 11 }} axisLine={false} tickLine={false} />
        <Tooltip
          contentStyle={{ background: '#0f172a', border: '1px solid #334155', borderRadius: 8 }}
          labelStyle={{ color: '#94a3b8' }}
        />
        <Bar dataKey="Protein" stackId="a" fill="#a78bfa" radius={[0,0,0,0]} />
        <Bar dataKey="Carbs"   stackId="a" fill="#34d399" radius={[0,0,0,0]} />
        <Bar dataKey="Fats"    stackId="a" fill="#fbbf24" radius={[4,4,0,0]} />
      </BarChart>
    </ResponsiveContainer>
  )
}

// ── Page ──────────────────────────────────────────────────────────────────────

export default function Nutrition() {
  const [date, setDate] = useState(todayISO())
  const { data: nutrition, isLoading: loadN } = useDailyNutrition(date)
  const { data: meals, isLoading: loadM } = useMeals(date)
  const { data: weekly } = useWeeklyNutrition()
  const { mutate: deleteMeal } = useDeleteMeal()

  return (
    <AppShell>
      <div className="max-w-4xl mx-auto space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <h1 className="text-2xl font-bold text-white">Nutrition</h1>
          <Link
            to="/chat"
            className="text-sm px-4 py-2 rounded-lg font-medium transition-opacity hover:opacity-90"
            style={{ background: '#0ea5e9', color: '#fff' }}
          >
            + Log meal with AI
          </Link>
        </div>

        {/* Date picker */}
        <div className="flex items-center gap-3">
          <button
            onClick={() => setDate(d => { const dt = new Date(d); dt.setDate(dt.getDate() - 1); return dt.toISOString().slice(0, 10) })}
            className="rounded-lg px-3 py-2 text-sm transition-colors hover:bg-slate-700"
            style={{ background: '#1e293b', color: '#94a3b8' }}
          >
            ‹
          </button>
          <input
            type="date"
            value={date}
            max={todayISO()}
            onChange={e => setDate(e.target.value)}
            className="rounded-lg px-3 py-2 text-sm text-white"
            style={{ background: '#1e293b', border: '1px solid #334155' }}
          />
          <button
            onClick={() => setDate(d => { const dt = new Date(d); dt.setDate(dt.getDate() + 1); return dt.toISOString().slice(0, 10) })}
            disabled={date >= todayISO()}
            className="rounded-lg px-3 py-2 text-sm transition-colors hover:bg-slate-700 disabled:opacity-30"
            style={{ background: '#1e293b', color: '#94a3b8' }}
          >
            ›
          </button>
        </div>

        {/* Daily totals */}
        {loadN ? (
          <p className="text-sm" style={{ color: '#64748b' }}>Loading…</p>
        ) : nutrition ? (
          <div className="rounded-xl p-5" style={{ background: '#1e293b' }}>
            <h2 className="text-sm font-semibold text-white mb-4">Daily Summary</h2>
            <div className="flex flex-wrap gap-6 justify-around">
              <RingProgress value={nutrition.calories_consumed} max={nutrition.calorie_target} color="#0ea5e9" label="Calories" sub="kcal" />
              <RingProgress value={nutrition.protein_g} max={nutrition.protein_target_g} color="#a78bfa" label="Protein" sub="g" />
              <RingProgress value={nutrition.carbs_g}   max={nutrition.carbs_target_g}   color="#34d399" label="Carbs"   sub="g" />
              <RingProgress value={nutrition.fats_g}    max={nutrition.fats_target_g}    color="#fbbf24" label="Fats"    sub="g" />
            </div>
            {/* Remaining row */}
            <div className="mt-5 grid grid-cols-2 md:grid-cols-4 gap-3 pt-4 border-t" style={{ borderColor: '#334155' }}>
              {[
                { label: 'Calories left', value: `${Math.round(nutrition.calories_remaining)} kcal` },
                { label: 'Protein left',  value: `${Math.round(nutrition.protein_remaining_g)}g` },
                { label: 'Carbs left',    value: `${Math.round(nutrition.carbs_remaining_g)}g` },
                { label: 'Fats left',     value: `${Math.round(nutrition.fats_remaining_g)}g` },
              ].map(({ label, value }) => (
                <div key={label} className="text-center">
                  <div className="text-sm font-semibold text-white">{value}</div>
                  <div className="text-xs" style={{ color: '#64748b' }}>{label}</div>
                </div>
              ))}
            </div>
          </div>
        ) : (
          <p className="text-sm" style={{ color: '#64748b' }}>No nutrition data for this date.</p>
        )}

        {/* Meals list */}
        <div>
          <h2 className="text-sm font-semibold text-white mb-3">Meals</h2>
          {loadM ? (
            <p className="text-sm" style={{ color: '#64748b' }}>Loading…</p>
          ) : !meals || meals.length === 0 ? (
            <div className="rounded-xl p-6 text-center" style={{ background: '#1e293b' }}>
              <p className="text-sm" style={{ color: '#64748b' }}>No meals logged for this day.</p>
              <Link to="/chat" className="text-sm mt-2 inline-block" style={{ color: '#0ea5e9' }}>
                Log a meal with AI →
              </Link>
            </div>
          ) : (
            <div className="space-y-2">
              {meals.map(meal => (
                <MealCard key={meal.id} meal={meal} onDelete={deleteMeal} />
              ))}
            </div>
          )}
        </div>

        {/* Weekly macro breakdown */}
        {weekly?.days && (
          <div className="rounded-xl p-5" style={{ background: '#1e293b' }}>
            <h2 className="text-sm font-semibold text-white mb-4">7-Day Macro Breakdown</h2>
            <WeeklyMacroChart days={weekly.days} />
            <div className="flex gap-4 mt-3 text-xs justify-center">
              {[
                { label: 'Protein', color: '#a78bfa' },
                { label: 'Carbs',   color: '#34d399' },
                { label: 'Fats',    color: '#fbbf24' },
              ].map(({ label, color }) => (
                <div key={label} className="flex items-center gap-1">
                  <div className="w-3 h-3 rounded-sm" style={{ background: color }} />
                  <span style={{ color: '#94a3b8' }}>{label}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </AppShell>
  )
}
