import { useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { ExternalLink, Menu, X } from 'lucide-react'
import { useState } from 'react'
import StarfieldBackground from './StarfieldBackground'
import { BOT_AVATAR, INVITE_URL, SUPPORT_DISCORD_URL, TOPGG_URL } from '../data/guidesData'

export function trackEvent(name, params = {}) {
  if (typeof window !== 'undefined' && typeof window.gtag === 'function') {
    window.gtag('event', name, params)
  }
}

export default function Layout({ children }) {
  const location = useLocation()
  const [mobileOpen, setMobileOpen] = useState(false)

  useEffect(() => {
    setMobileOpen(false)
    if (typeof window.gtag === 'function') {
      window.gtag('event', 'page_view', {
        page_path: location.pathname + location.search,
        page_title: document.title,
      })
    }
  }, [location])

  const navLinks = [
    { to: '/', label: '首頁' },
    { to: '/guides', label: '4.0 指令攻略' },
    { to: '/dashboard', label: '控制中心' },
  ]

  return (
    <div className="relative min-h-screen bg-[#0e1117] text-slate-100 flex flex-col">
      <StarfieldBackground />

      <header className="sticky top-0 z-40 bg-[#0e1117]/85 backdrop-blur-xl border-b border-white/[0.07]">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <Link to="/" className="flex items-center gap-3 group">
            <img
              src={BOT_AVATAR}
              alt="倉鼠勇者 4.0"
              className="w-9 h-9 rounded-full ring-1 ring-amber-400/30 object-cover"
            />
            <span className="font-bold text-lg tracking-tight text-white group-hover:text-amber-300 transition-colors">
              倉鼠勇者
            </span>
            <span className="px-2 py-0.5 text-xs font-semibold rounded-md bg-amber-500/15 text-amber-400 border border-amber-400/25 tabular-nums">
              4.0
            </span>
          </Link>

          <nav className="hidden md:flex items-center gap-6">
            {navLinks.map((item) => {
              const active =
                item.to === '/'
                  ? location.pathname === '/'
                  : location.pathname.startsWith(item.to)
              return (
                <Link
                  key={item.to}
                  to={item.to}
                  className={`text-sm font-medium transition-colors ${
                    active ? 'text-amber-400' : 'text-slate-300 hover:text-white'
                  }`}
                >
                  {item.label}
                </Link>
              )
            })}
            <a
              href={INVITE_URL}
              target="_blank"
              rel="noreferrer"
              onClick={() => trackEvent('invite_bot_click', { location: 'navbar' })}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm font-bold bg-amber-500 hover:bg-amber-400 text-[#0e1117] shadow-lg shadow-amber-500/25 transition-all"
            >
              邀請機器人
              <ExternalLink className="w-3.5 h-3.5" />
            </a>
          </nav>

          <button
            type="button"
            className="md:hidden p-2 rounded-lg text-slate-300 hover:text-white hover:bg-white/5"
            onClick={() => setMobileOpen((v) => !v)}
            aria-label="切換選單"
          >
            {mobileOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
          </button>
        </div>

        {mobileOpen && (
          <div className="md:hidden border-t border-white/[0.07] bg-[#191d26]/95 px-4 py-4 space-y-3">
            {navLinks.map((item) => (
              <Link
                key={item.to}
                to={item.to}
                className="block py-2 text-sm font-medium text-slate-200 hover:text-amber-400"
              >
                {item.label}
              </Link>
            ))}
            <a
              href={INVITE_URL}
              target="_blank"
              rel="noreferrer"
              onClick={() => trackEvent('invite_bot_click', { location: 'navbar' })}
              className="block text-center py-2.5 rounded-lg text-sm font-bold bg-amber-500 text-[#0e1117]"
            >
              邀請機器人
            </a>
          </div>
        )}
      </header>

      <main className="relative z-10 flex-1">{children}</main>

      <footer className="relative z-10 border-t border-white/[0.07] bg-[#0e1117]/90">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8 flex flex-col sm:flex-row items-center justify-between gap-4 text-sm text-slate-400">
          <div className="flex items-center gap-2">
            <span>© {new Date().getFullYear()} 倉鼠勇者 4.0 • 由一塊鼠餅開發 (clb 2)</span>
          </div>
          <div className="flex items-center gap-5">
            <Link to="/guides" className="hover:text-amber-400 transition-colors">
              指令攻略
            </Link>
            <a href={SUPPORT_DISCORD_URL} target="_blank" rel="noreferrer" className="hover:text-amber-400 transition-colors">
              官方支援群
            </a>
            <a href={TOPGG_URL} target="_blank" rel="noreferrer" className="hover:text-amber-400 transition-colors">
              Top.gg 投票
            </a>
            <Link to="/terms" className="hover:text-amber-400 transition-colors">
              使用條款
            </Link>
          </div>
        </div>
      </footer>
    </div>
  )
}
