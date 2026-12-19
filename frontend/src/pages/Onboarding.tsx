import { useState, FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import api from '../lib/axios'

type Step = 1 | 2 | 3

interface FormData {
  // Step 1 — personal info
  age: string
  height_cm: string
  weight_kg: string
  sex: string
  workout_days_per_week: string
  // Step 2 — goal
  activity_level: string
  goal_type: string
  target_weight_kg: string
  // Step 3 — dietary preferences
  dietary_preferences: string[]
}

const ACTIVITY_OPTIONS = [
  { value: 'sedentary',         label: 'Sedentary (desk job, little exercise)' },
  { value: 'lightly_active',    label: 'Lightly active (1–3 days/week)' },
  { value: 'moderately_active', label: 'Moderately active (3–5 days/week)' },
  { value: 'very_active',       label: 'Very active (6–7 days/week)' },
]

const GOAL_OPTIONS = [
  { value: 'fat_loss',        label: '🔥 Fat Loss' },
  { value: 'muscle_building', label: '💪 Muscle Building' },
  { value: 'recomposition',   label: '⚖️ Body Recomposition' },
  { value: 'strength',        label: '🏋️ Strength' },
  { value: 'general_fitness', label: '🏃 General Fitness' },
]

const DIETARY_OPTIONS = [
  'Vegetarian', 'Vegan', 'Non-vegetarian', 'Pescatarian',
  'Gluten-free', 'Dairy-free', 'Keto', 'High-protein',
]

const STEP_TITLES: Record<Step, string> = {
  1: 'Personal info',
  2: 'Your goal',
  3: 'Dietary preferences',
}

export default function Onboarding() {
  const navigate = useNavigate()
  const [step, setStep] = useState<Step>(1)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [form, setForm] = useState<FormData>({
    age: '',
    height_cm: '',
    weight_kg: '',
    sex: 'male',
    workout_days_per_week: '3',
    activity_level: 'moderately_active',
    goal_type: 'general_fitness',
    target_weight_kg: '',
    dietary_preferences: [],
  })

  const set = (key: keyof FormData, value: string) =>
    setForm((f) => ({ ...f, [key]: value }))

  const toggleDiet = (pref: string) =>
    setForm((f) => ({
      ...f,
      dietary_preferences: f.dietary_preferences.includes(pref)
        ? f.dietary_preferences.filter((p) => p !== pref)
        : [...f.dietary_preferences, pref],
    }))

  const nextStep = (e: FormEvent) => {
    e.preventDefault()
    setStep((s) => (s < 3 ? ((s + 1) as Step) : s))
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      await api.post('/profile', {
        age: parseInt(form.age),
        height_cm: parseFloat(form.height_cm),
        weight_kg: parseFloat(form.weight_kg),
        sex: form.sex,
        activity_level: form.activity_level,
        goal_type: form.goal_type,
        target_weight_kg: form.target_weight_kg ? parseFloat(form.target_weight_kg) : undefined,
        dietary_preferences: form.dietary_preferences.map((p) => p.toLowerCase()),
        workout_days_per_week: parseInt(form.workout_days_per_week),
      })
      navigate('/dashboard')
    } catch (err: any) {
      const msg = err.response?.data?.detail ?? 'Failed to save profile. Please try again.'
      setError(typeof msg === 'string' ? msg : JSON.stringify(msg))
    } finally {
      setLoading(false)
    }
  }

  const inputCls = 'w-full bg-gray-800 border border-gray-700 rounded-lg px-4 py-2.5 text-white placeholder-gray-500 focus:outline-none focus:ring-2 focus:ring-indigo-500'
  const labelCls = 'block text-sm text-gray-300 mb-1'

  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-950 px-4 py-10">
      <div className="w-full max-w-lg bg-gray-900 rounded-2xl p-8 shadow-xl">
        {/* Progress indicator */}
        <div className="flex items-center gap-2 mb-6">
          {([1, 2, 3] as Step[]).map((s) => (
            <div key={s} className="flex-1 flex flex-col items-center gap-1">
              <div className={`w-8 h-8 rounded-full flex items-center justify-center text-sm font-bold transition-colors
                ${s === step ? 'bg-indigo-600 text-white' : s < step ? 'bg-indigo-900 text-indigo-300' : 'bg-gray-800 text-gray-500'}`}>
                {s < step ? '✓' : s}
              </div>
              <span className={`text-xs ${s === step ? 'text-indigo-400' : 'text-gray-500'}`}>
                {STEP_TITLES[s]}
              </span>
            </div>
          ))}
        </div>

        <h1 className="text-2xl font-bold text-white mb-1">Set up your profile</h1>
        <p className="text-gray-400 text-sm mb-6">
          {step === 1 && 'Tell us about yourself so we can calculate your targets.'}
          {step === 2 && 'What are you training for?'}
          {step === 3 && 'Any dietary preferences? (optional)'}
        </p>

        {error && (
          <div className="bg-red-500/10 border border-red-500/30 text-red-400 text-sm rounded-lg px-4 py-3 mb-4">
            {error}
          </div>
        )}

        {/* ── Step 1 ── */}
        {step === 1 && (
          <form onSubmit={nextStep} className="space-y-4">
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className={labelCls}>Age</label>
                <input type="number" required min={10} max={120} value={form.age}
                  onChange={(e) => set('age', e.target.value)}
                  className={inputCls} placeholder="25" />
              </div>
              <div>
                <label className={labelCls}>Sex</label>
                <select value={form.sex} onChange={(e) => set('sex', e.target.value)} className={inputCls}>
                  <option value="male">Male</option>
                  <option value="female">Female</option>
                  <option value="other">Other</option>
                </select>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className={labelCls}>Height (cm)</label>
                <input type="number" required min={50} max={300} step="0.1" value={form.height_cm}
                  onChange={(e) => set('height_cm', e.target.value)}
                  className={inputCls} placeholder="175" />
              </div>
              <div>
                <label className={labelCls}>Weight (kg)</label>
                <input type="number" required min={20} max={500} step="0.1" value={form.weight_kg}
                  onChange={(e) => set('weight_kg', e.target.value)}
                  className={inputCls} placeholder="80" />
              </div>
            </div>
            <div>
              <label className={labelCls}>Workout days per week</label>
              <input type="number" required min={1} max={7} value={form.workout_days_per_week}
                onChange={(e) => set('workout_days_per_week', e.target.value)}
                className={inputCls} />
            </div>
            <button type="submit" className="w-full bg-indigo-600 hover:bg-indigo-500 text-white font-semibold py-2.5 rounded-lg transition-colors">
              Next →
            </button>
          </form>
        )}

        {/* ── Step 2 ── */}
        {step === 2 && (
          <form onSubmit={nextStep} className="space-y-4">
            <div>
              <label className={labelCls}>Activity level</label>
              <select value={form.activity_level} onChange={(e) => set('activity_level', e.target.value)} className={inputCls}>
                {ACTIVITY_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>{o.label}</option>
                ))}
              </select>
            </div>
            <div>
              <label className={labelCls}>Primary goal</label>
              <div className="grid grid-cols-1 gap-2">
                {GOAL_OPTIONS.map((o) => (
                  <button
                    key={o.value} type="button"
                    onClick={() => set('goal_type', o.value)}
                    className={`w-full text-left px-4 py-3 rounded-lg border transition-colors text-sm
                      ${form.goal_type === o.value
                        ? 'border-indigo-500 bg-indigo-500/10 text-white'
                        : 'border-gray-700 bg-gray-800 text-gray-300 hover:border-gray-500'}`}
                  >
                    {o.label}
                  </button>
                ))}
              </div>
            </div>
            {(form.goal_type === 'fat_loss' || form.goal_type === 'muscle_building') && (
              <div>
                <label className={labelCls}>Target weight (kg) — optional</label>
                <input type="number" min={20} max={500} step="0.1" value={form.target_weight_kg}
                  onChange={(e) => set('target_weight_kg', e.target.value)}
                  className={inputCls} placeholder="72" />
              </div>
            )}
            <div className="flex gap-3">
              <button type="button" onClick={() => setStep(1)}
                className="flex-1 bg-gray-800 hover:bg-gray-700 text-white font-semibold py-2.5 rounded-lg transition-colors">
                ← Back
              </button>
              <button type="submit"
                className="flex-1 bg-indigo-600 hover:bg-indigo-500 text-white font-semibold py-2.5 rounded-lg transition-colors">
                Next →
              </button>
            </div>
          </form>
        )}

        {/* ── Step 3 ── */}
        {step === 3 && (
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="flex flex-wrap gap-2">
              {DIETARY_OPTIONS.map((pref) => (
                <button
                  key={pref} type="button"
                  onClick={() => toggleDiet(pref)}
                  className={`px-4 py-2 rounded-full text-sm border transition-colors
                    ${form.dietary_preferences.includes(pref)
                      ? 'border-indigo-500 bg-indigo-500/10 text-indigo-300'
                      : 'border-gray-700 bg-gray-800 text-gray-400 hover:border-gray-500'}`}
                >
                  {pref}
                </button>
              ))}
            </div>
            <p className="text-gray-500 text-xs">Skip if none apply — you can update this later.</p>
            <div className="flex gap-3">
              <button type="button" onClick={() => setStep(2)}
                className="flex-1 bg-gray-800 hover:bg-gray-700 text-white font-semibold py-2.5 rounded-lg transition-colors">
                ← Back
              </button>
              <button type="submit" disabled={loading}
                className="flex-1 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white font-semibold py-2.5 rounded-lg transition-colors">
                {loading ? 'Saving…' : 'Finish setup'}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  )
}
