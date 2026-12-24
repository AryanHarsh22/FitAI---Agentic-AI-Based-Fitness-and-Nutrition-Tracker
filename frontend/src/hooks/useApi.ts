/**
 * Typed wrappers around the React Query + Axios layer.
 * Each hook corresponds to one or more backend API endpoints.
 */
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import api from '../lib/axios'

// ── Types ────────────────────────────────────────────────────────────────────

export interface DailyNutrition {
  date: string
  calories_consumed: number
  protein_g: number
  carbs_g: number
  fats_g: number
  fibre_g: number
  calorie_target: number
  protein_target_g: number
  carbs_target_g: number
  fats_target_g: number
  calories_remaining: number
  protein_remaining_g: number
  carbs_remaining_g: number
  fats_remaining_g: number
}

export interface WeeklyDay extends DailyNutrition {}

export interface MealItem {
  id: string
  food_name: string
  quantity_grams: number
  calories: number
  protein: number
  carbs: number
  fats: number
  fibre: number
}

export interface Meal {
  id: string
  meal_type: string
  logged_at: string
  total_calories: number
  total_protein: number
  total_carbs: number
  total_fats: number
  items: MealItem[]
}

export interface WorkoutSession {
  id: string
  workout_date: string
  notes: string | null
  total_volume_kg: number
  muscle_groups: string[]
  exercises: {
    log_id: string
    exercise_id: string
    exercise_name: string
    sets: { set_number: number; reps: number; weight_kg: number }[]
    total_volume_kg: number
    is_pr: boolean
  }[]
}

export interface BodyMetric {
  id: string
  weight_kg: number
  body_fat_pct: number | null
  waist_cm: number | null
  measured_at: string
}

export interface UserProfile {
  id: string
  age: number
  height_cm: number
  current_weight_kg: number
  sex: string
  activity_level: string
  workout_days_per_week: number
}

export interface FitnessGoal {
  id: string
  goal_type: string
  target_weight_kg: number | null
  is_active: boolean
}

export interface NutritionTargets {
  daily_calorie_target: number
  protein_target_g: number
  carbs_target_g: number
  fats_target_g: number
}

// ── Today's date as YYYY-MM-DD ────────────────────────────────────────────────

export function todayISO() {
  return new Date().toISOString().slice(0, 10)
}

// ── Nutrition hooks ───────────────────────────────────────────────────────────

export function useDailyNutrition(date: string) {
  return useQuery<DailyNutrition>({
    queryKey: ['nutrition', 'daily', date],
    queryFn: () => api.get(`/nutrition/daily?date=${date}`).then(r => r.data),
  })
}

export function useWeeklyNutrition() {
  return useQuery<{ days: WeeklyDay[] }>({
    queryKey: ['nutrition', 'weekly'],
    queryFn: () => api.get('/nutrition/weekly').then(r => r.data),
  })
}

export function useMeals(date: string) {
  return useQuery<Meal[]>({
    queryKey: ['meals', date],
    queryFn: () => api.get(`/meals?date=${date}`).then(r => r.data),
  })
}

export function useDeleteMeal() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (mealId: string) => api.delete(`/meals/${mealId}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['meals'] }),
  })
}

// ── Workout hooks ─────────────────────────────────────────────────────────────

export function useWorkouts(startDate?: string, endDate?: string) {
  const params = new URLSearchParams()
  if (startDate) params.set('start_date', startDate)
  if (endDate) params.set('end_date', endDate)
  return useQuery<WorkoutSession[]>({
    queryKey: ['workouts', startDate, endDate],
    queryFn: () => api.get(`/workouts?${params}`).then(r => r.data),
  })
}

export function useDeleteWorkout() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (sessionId: string) => api.delete(`/workouts/${sessionId}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['workouts'] }),
  })
}

// ── Profile hooks ─────────────────────────────────────────────────────────────

export function useProfile() {
  return useQuery<{ profile: UserProfile; goal: FitnessGoal | null; nutrition_targets: NutritionTargets | null }>({
    queryKey: ['profile'],
    queryFn: () => api.get('/profile').then(r => r.data),
    retry: false,
  })
}

export function useBodyMetrics(days = 30) {
  const end = todayISO()
  const start = new Date(Date.now() - days * 86400_000).toISOString().slice(0, 10)
  return useQuery<BodyMetric[]>({
    queryKey: ['body-metrics', days],
    queryFn: () => api.get(`/body-metrics?start_date=${start}&end_date=${end}`).then(r => r.data),
  })
}

export function useLatestBodyMetric() {
  return useQuery<BodyMetric>({
    queryKey: ['body-metrics', 'latest'],
    queryFn: () => api.get('/body-metrics/latest').then(r => r.data),
    retry: false,
  })
}

// ── Chat hooks ────────────────────────────────────────────────────────────────

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  message: string
  agent_used: string | null
  created_at: string
}

export function useChatHistory() {
  return useQuery<ChatMessage[]>({
    queryKey: ['chat', 'history'],
    queryFn: () => api.get('/chat/history').then(r => r.data),
  })
}

export interface ChatResponse {
  response: string
  agent_used: string
  intent: string | null
  needs_confirmation: boolean
  confirmation_data: Record<string, unknown> | null
}

export function useSendMessage() {
  const qc = useQueryClient()
  return useMutation<ChatResponse, Error, { message: string; active_date?: string }>({
    mutationFn: (body) => api.post('/chat', body).then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['chat', 'history'] }),
  })
}
