import { useEffect } from 'react'
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { onAuthStateChanged } from 'firebase/auth'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'

import { auth } from './lib/firebase'
import { useAuthStore } from './store/authStore'
import PrivateRoute from './components/PrivateRoute'

import LoginPage from './pages/LoginPage'
import RegisterPage from './pages/RegisterPage'
import Onboarding from './pages/Onboarding'
import Dashboard from './pages/Dashboard'
import Nutrition from './pages/Nutrition'
import Workouts from './pages/Workouts'
import Progress from './pages/Progress'
import Chat from './pages/Chat'
import Profile from './pages/Profile'

const queryClient = new QueryClient()

export default function App() {
  const { setUser, setLoading } = useAuthStore()

  useEffect(() => {
    // Subscribe to Firebase auth state; resolves once on mount
    const unsubscribe = onAuthStateChanged(auth, (user) => {
      setUser(user)
      setLoading(false)
    })
    return unsubscribe
  }, [setUser, setLoading])

  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          {/* Public */}
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/onboarding" element={<PrivateRoute><Onboarding /></PrivateRoute>} />

          {/* Protected */}
          <Route path="/dashboard" element={<PrivateRoute><Dashboard /></PrivateRoute>} />
          <Route path="/nutrition"  element={<PrivateRoute><Nutrition /></PrivateRoute>} />
          <Route path="/workouts"   element={<PrivateRoute><Workouts /></PrivateRoute>} />
          <Route path="/progress"   element={<PrivateRoute><Progress /></PrivateRoute>} />
          <Route path="/chat"       element={<PrivateRoute><Chat /></PrivateRoute>} />
          <Route path="/profile"    element={<PrivateRoute><Profile /></PrivateRoute>} />

          {/* Default */}
          <Route path="/" element={<Navigate to="/dashboard" replace />} />
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  )
}
