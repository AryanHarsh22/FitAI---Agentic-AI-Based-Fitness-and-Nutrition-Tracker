import { useState } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import { signOut } from 'firebase/auth'
import { auth } from '../lib/firebase'

const NAV = [
  { to: '/dashboard', label: 'Dashboard', icon: '🏠' },
  { to: '/nutrition',  label: 'Nutrition',  icon: '🥗' },
  { to: '/workouts',   label: 'Workouts',   icon: '🏋️' },
  { to: '/progress',   label: 'Progress',   icon: '📈' },
  { to: '/chat',       label: 'AI Chat',    icon: '💬' },
  { to: '/profile',    label: 'Profile',    icon: '👤' },
]

export default function AppShell({ children }: { children: React.ReactNode }) {
  const navigate = useNavigate()
  const [menuOpen, setMenuOpen] = useState(false)

  async function handleSignOut() {
    await signOut(auth)
    navigate('/login')
  }

  return (
    <div className="min-h-screen flex" style={{ background: '#0f172a' }}>
      {/* Sidebar — hidden on mobile, visible md+ */}
      <aside
        className="hidden md:flex flex-col w-56 shrink-0 border-r"
        style={{ background: '#1e293b', borderColor: '#334155' }}
      >
        {/* Logo */}
        <div className="p-5 border-b" style={{ borderColor: '#334155' }}>
          <span className="text-xl font-bold" style={{ color: '#38bdf8' }}>FitAI</span>
        </div>

        {/* Nav links */}
        <nav className="flex-1 flex flex-col gap-1 p-3">
          {NAV.map(({ to, label, icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                  isActive
                    ? 'text-white'
                    : 'text-slate-400 hover:text-white hover:bg-slate-700'
                }`
              }
              style={({ isActive }) => isActive ? { background: '#0ea5e9', color: '#fff' } : {}}
            >
              <span>{icon}</span>
              {label}
            </NavLink>
          ))}
        </nav>

        {/* Sign-out */}
        <div className="p-3 border-t" style={{ borderColor: '#334155' }}>
          <button
            onClick={handleSignOut}
            className="w-full text-left px-3 py-2 rounded-lg text-sm text-slate-400 hover:text-white hover:bg-slate-700 transition-colors"
          >
            🚪 Sign out
          </button>
        </div>
      </aside>

      {/* Main content */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Mobile top bar */}
        <header
          className="md:hidden flex items-center justify-between px-4 py-3 border-b"
          style={{ background: '#1e293b', borderColor: '#334155' }}
        >
          <span className="text-lg font-bold" style={{ color: '#38bdf8' }}>FitAI</span>
          <button
            onClick={() => setMenuOpen(o => !o)}
            className="text-slate-300 text-xl"
          >
            {menuOpen ? '✕' : '☰'}
          </button>
        </header>

        {/* Mobile nav drawer */}
        {menuOpen && (
          <div
            className="md:hidden border-b"
            style={{ background: '#1e293b', borderColor: '#334155' }}
          >
            <nav className="flex flex-col gap-1 p-3">
              {NAV.map(({ to, label, icon }) => (
                <NavLink
                  key={to}
                  to={to}
                  onClick={() => setMenuOpen(false)}
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                      isActive ? 'text-white' : 'text-slate-400'
                    }`
                  }
                  style={({ isActive }) => isActive ? { background: '#0ea5e9' } : {}}
                >
                  <span>{icon}</span>
                  {label}
                </NavLink>
              ))}
              <button
                onClick={handleSignOut}
                className="text-left px-3 py-2 rounded-lg text-sm text-slate-400"
              >
                🚪 Sign out
              </button>
            </nav>
          </div>
        )}

        {/* Page content */}
        <main className="flex-1 overflow-auto p-6">
          {children}
        </main>
      </div>
    </div>
  )
}
