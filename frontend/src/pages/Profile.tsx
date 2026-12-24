import { useState } from 'react'
import AppShell from '../components/AppShell'
import { useProfile, useBodyMetrics, todayISO } from '../hooks/useApi'
import api from '../lib/axios'
import { useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'

// ── Log weight form ───────────────────────────────────────────────────────────

function LogWeightForm() {
  const qc = useQueryClient()
  const [weight, setWeight] = useState('')
  const [saving, setSaving] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!weight) return
    setSaving(true)
    setMsg(null)
    try {
      await api.post('/body-metrics', {
        weight_kg: parseFloat(weight),
        measured_at: new Date().toISOString(),
      })
      qc.invalidateQueries({ queryKey: ['body-metrics'] })
      qc.invalidateQueries({ queryKey: ['profile'] })
      setMsg('Weight logged ✓')
      setWeight('')
    } catch {
      setMsg('Failed to save. Try again.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="flex items-center gap-3 mt-3">
      <input
        type="number"
        step="0.1"
        min="20"
        max="300"
        value={weight}
        onChange={e => setWeight(e.target.value)}
        placeholder="e.g. 74.5"
        className="w-28 rounded-lg px-3 py-2 text-sm text-white"
        style={{ background: '#0f172a', border: '1px solid #334155' }}
        required
      />
      <span className="text-sm" style={{ color: '#64748b' }}>kg</span>
      <button
        type="submit"
        disabled={saving}
        className="text-sm px-4 py-2 rounded-lg font-medium disabled:opacity-50"
        style={{ background: '#0ea5e9', color: '#fff' }}
      >
        {saving ? 'Saving…' : 'Log weight'}
      </button>
      {msg && <span className="text-xs" style={{ color: msg.includes('✓') ? '#4ade80' : '#f87171' }}>{msg}</span>}
    </form>
  )
}

// ── Page ──────────────────────────────────────────────────────────────────────

export default function Profile() {
  const { data, isLoading, error } = useProfile()
  const { data: metrics } = useBodyMetrics(90)

  if (isLoading) {
    return (
      <AppShell>
        <div className="flex items-center justify-center h-40">
          <p className="text-sm" style={{ color: '#64748b' }}>Loading profile…</p>
        </div>
      </AppShell>
    )
  }

  if (error || !data?.profile) {
    return (
      <AppShell>
        <div className="max-w-lg mx-auto text-center py-16">
          <p className="text-white mb-4">No profile found. Complete onboarding first.</p>
          <Link
            to="/onboarding"
            className="text-sm px-4 py-2 rounded-lg"
            style={{ background: '#0ea5e9', color: '#fff' }}
          >
            Go to Onboarding
          </Link>
        </div>
      </AppShell>
    )
  }

  const { profile, goal, nutrition_targets } = data

  const ACTIVITY_LABELS: Record<string, string> = {
    sedentary: 'Sedentary (desk job)',
    lightly_active: 'Lightly active (1–3 days/week)',
    moderately_active: 'Moderately active (3–5 days/week)',
    very_active: 'Very active (6–7 days/week)',
    extra_active: 'Extra active (physical job + gym)',
  }

  const GOAL_LABELS: Record<string, string> = {
    fat_loss: 'Fat Loss',
    muscle_building: 'Muscle Building',
    strength: 'Strength',
    recomposition: 'Body Recomposition',
    general_fitness: 'General Fitness',
    maintenance: 'Maintenance',
  }

  // Weight history (last 5 entries, newest first)
  const recentMetrics = metrics ? [...metrics].reverse().slice(0, 5) : []

  return (
    <AppShell>
      <div className="max-w-3xl mx-auto space-y-6">
        {/* Header */}
        <div>
          <h1 className="text-2xl font-bold text-white">Profile</h1>
          <p className="text-sm mt-1" style={{ color: '#64748b' }}>Your fitness profile and targets</p>
        </div>

        {/* Profile stats */}
        <div className="rounded-xl p-5" style={{ background: '#1e293b' }}>
          <h2 className="text-sm font-semibold text-white mb-4">Body Stats</h2>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            {[
              { label: 'Age', value: `${profile.age} yrs` },
              { label: 'Height', value: `${profile.height_cm} cm` },
              { label: 'Current weight', value: `${profile.current_weight_kg} kg` },
              { label: 'Sex', value: profile.sex.charAt(0).toUpperCase() + profile.sex.slice(1) },
            ].map(({ label, value }) => (
              <div key={label} className="rounded-lg p-3" style={{ background: '#0f172a' }}>
                <div className="text-xs" style={{ color: '#64748b' }}>{label}</div>
                <div className="text-base font-semibold text-white mt-1">{value}</div>
              </div>
            ))}
          </div>
          <div className="mt-3 grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="rounded-lg p-3" style={{ background: '#0f172a' }}>
              <div className="text-xs" style={{ color: '#64748b' }}>Activity level</div>
              <div className="text-sm text-white mt-1">
                {ACTIVITY_LABELS[profile.activity_level] ?? profile.activity_level}
              </div>
            </div>
            <div className="rounded-lg p-3" style={{ background: '#0f172a' }}>
              <div className="text-xs" style={{ color: '#64748b' }}>Workout days / week</div>
              <div className="text-base font-semibold text-white mt-1">{profile.workout_days_per_week}</div>
            </div>
          </div>
        </div>

        {/* Goal */}
        {goal && (
          <div className="rounded-xl p-5" style={{ background: '#1e293b' }}>
            <h2 className="text-sm font-semibold text-white mb-3">Active Goal</h2>
            <div className="rounded-lg p-3 flex items-center gap-3" style={{ background: '#0f172a' }}>
              <span className="text-2xl">🎯</span>
              <div>
                <div className="text-sm font-semibold text-white">
                  {GOAL_LABELS[goal.goal_type] ?? goal.goal_type}
                </div>
                {goal.target_weight_kg && (
                  <div className="text-xs mt-0.5" style={{ color: '#64748b' }}>
                    Target: {goal.target_weight_kg} kg
                  </div>
                )}
              </div>
            </div>
          </div>
        )}

        {/* Nutrition targets */}
        {nutrition_targets && (
          <div className="rounded-xl p-5" style={{ background: '#1e293b' }}>
            <h2 className="text-sm font-semibold text-white mb-4">Daily Nutrition Targets</h2>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              {[
                { label: 'Calories', value: `${Math.round(nutrition_targets.daily_calorie_target)} kcal`, color: '#38bdf8' },
                { label: 'Protein',  value: `${Math.round(nutrition_targets.protein_target_g)}g`,         color: '#a78bfa' },
                { label: 'Carbs',    value: `${Math.round(nutrition_targets.carbs_target_g)}g`,           color: '#34d399' },
                { label: 'Fats',     value: `${Math.round(nutrition_targets.fats_target_g)}g`,            color: '#fbbf24' },
              ].map(({ label, value, color }) => (
                <div key={label} className="rounded-lg p-3 text-center" style={{ background: '#0f172a' }}>
                  <div className="text-lg font-bold" style={{ color }}>{value}</div>
                  <div className="text-xs mt-1" style={{ color: '#64748b' }}>{label}</div>
                </div>
              ))}
            </div>
            <p className="text-xs mt-3" style={{ color: '#64748b' }}>
              Targets are calculated from your profile using Mifflin-St Jeor BMR and your activity level.
              Update your profile via <Link to="/onboarding" style={{ color: '#0ea5e9' }}>onboarding</Link> to recalculate.
            </p>
          </div>
        )}

        {/* Log weight */}
        <div className="rounded-xl p-5" style={{ background: '#1e293b' }}>
          <h2 className="text-sm font-semibold text-white">Log Today's Weight</h2>
          <LogWeightForm />
        </div>

        {/* Recent weight entries */}
        {recentMetrics.length > 0 && (
          <div className="rounded-xl p-5" style={{ background: '#1e293b' }}>
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-sm font-semibold text-white">Recent Weight Entries</h2>
              <Link to="/progress" className="text-xs" style={{ color: '#0ea5e9' }}>Full trend →</Link>
            </div>
            <div className="space-y-2">
              {recentMetrics.map(m => (
                <div key={m.id} className="flex justify-between items-center rounded-lg px-3 py-2" style={{ background: '#0f172a' }}>
                  <span className="text-sm" style={{ color: '#94a3b8' }}>
                    {new Date(m.measured_at).toLocaleDateString('en', { weekday: 'short', month: 'short', day: 'numeric' })}
                  </span>
                  <span className="text-sm font-semibold text-white">{m.weight_kg} kg</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </AppShell>
  )
}
