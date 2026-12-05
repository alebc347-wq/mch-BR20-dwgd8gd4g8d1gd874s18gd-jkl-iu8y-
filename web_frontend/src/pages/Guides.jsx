import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Search } from 'lucide-react'
import { GUIDE_CATEGORIES, OG_IMAGE } from '../data/guidesData'

const BADGE_STYLE = {
  'Pro / Ultra': 'bg-yellow-400/15 text-[#E8B931] border-yellow-400/30',
  'Ultra 專屬': 'bg-purple-500/15 text-[#B967FF] border-purple-400/30',
  'Pro 疾速版': 'bg-amber-500/15 text-amber-300 border-amber-400/30',
  '管理員': 'bg-[#E05A47]/15 text-[#E05A47] border-[#E05A47]/30',
  'Ultra + 管理員': 'bg-purple-500/15 text-[#B967FF] border-purple-400/30',
  'Bot 擁有者': 'bg-rose-500/15 text-rose-300 border-rose-400/30',
}

export default function Guides() {
  const { slug } = useParams()
  const [query, setQuery] = useState('')
  const [selectedGroup, setSelectedGroup] = useState('全部')

  const activeCategory = useMemo(
    () => (slug ? GUIDE_CATEGORIES.find((c) => c.slug === slug) : null),
    [slug]
  )

  useEffect(() => {
    if (activeCategory) {
      document.title = `${activeCategory.title} | 倉鼠勇者 4.0 指令攻略`
      let metaDesc = document.querySelector('meta[name="description"]')
      if (!metaDesc) {
        metaDesc = document.createElement('meta')
        metaDesc.name = 'description'
        document.head.appendChild(metaDesc)
      }
      metaDesc.content = activeCategory.summary

      let ogTitle = document.querySelector('meta[property="og:title"]')
      if (ogTitle) ogTitle.content = `${activeCategory.title} | 倉鼠勇者 4.0`
      let ogImg = document.querySelector('meta[property="og:image"]')
      if (ogImg) ogImg.content = OG_IMAGE

      const ldId = 'howto-jsonld'
      let ld = document.getElementById(ldId)
      if (!ld) {
        ld = document.createElement('script')
        ld.id = ldId
        ld.type = 'application/ld+json'
        document.head.appendChild(ld)
      }
      ld.textContent = JSON.stringify({
        '@context': 'https://schema.org',
        '@type': 'HowTo',
        name: activeCategory.title,
        description: activeCategory.summary,
        step: activeCategory.commands.map((c, idx) => ({
          '@type': 'HowToStep',
          position: idx + 1,
          name: c.cmd,
          text: c.desc,
        })),
      })
    } else {
      document.title = '4.0 指令攻略中心 | 倉鼠勇者 4.0'
    }
  }, [activeCategory])

  const groups = useMemo(
    () => ['全部', ...Array.from(new Set(GUIDE_CATEGORIES.map((c) => c.group)))],
    []
  )

  const filteredCategories = useMemo(() => {
    const q = query.trim().toLowerCase()
    return GUIDE_CATEGORIES.filter((cat) => {
      if (selectedGroup !== '全部' && cat.group !== selectedGroup) return false
      if (!q) return true
      if (cat.title.toLowerCase().includes(q) || cat.summary.toLowerCase().includes(q)) return true
      return cat.commands.some(
        (c) => c.cmd.toLowerCase().includes(q) || c.desc.toLowerCase().includes(q)
      )
    })
  }, [query, selectedGroup])

  if (activeCategory) {
    return (
      <div className="max-w-4xl mx-auto px-4 sm:px-6 py-12 space-y-6">
        <Link
          to="/guides"
          className="inline-flex items-center gap-1.5 text-sm text-amber-400 hover:text-amber-300 font-medium"
        >
          <ArrowLeft className="w-4 h-4" />
          返回全部 14 大分類
        </Link>

        <div className="rounded-2xl bg-[#191d26]/85 backdrop-blur-xl border border-white/[0.08] p-6 sm:p-8">
          <div className="flex items-center gap-3 mb-3">
            <span className="text-3xl">{activeCategory.icon}</span>
            <span className="px-2.5 py-0.5 text-xs font-semibold rounded-md bg-amber-500/15 text-amber-300 border border-amber-400/25">
              {activeCategory.group}
            </span>
          </div>
          <h1 className="text-2xl sm:text-3xl font-bold text-white">{activeCategory.title}</h1>
          <p className="mt-2 text-slate-300 text-sm sm:text-base">{activeCategory.summary}</p>
        </div>

        <div className="space-y-3">
          {activeCategory.commands.map((item) => (
            <div
              key={item.cmd}
              className="rounded-xl bg-[#191d26]/80 backdrop-blur-xl border border-white/[0.08] p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
            >
              <div>
                <code className="text-amber-300 font-mono text-sm sm:text-base font-semibold">
                  {item.cmd}
                </code>
                <p className="mt-1 text-sm text-slate-300">{item.desc}</p>
              </div>
              {item.badge && (
                <span
                  className={`self-start sm:self-center shrink-0 px-2.5 py-1 text-xs font-semibold rounded-md border ${
                    BADGE_STYLE[item.badge] || 'bg-white/5 text-slate-300 border-white/10'
                  }`}
                >
                  {item.badge}
                </span>
              )}
            </div>
          ))}
        </div>
      </div>
    )
  }

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-12 space-y-8">
      <div>
        <h1 className="text-3xl sm:text-4xl font-extrabold text-white">倉鼠勇者 4.0 指令攻略中心</h1>
        <p className="mt-2 text-slate-400 text-sm sm:text-base">
          即時搜尋指令名稱、參數與說明，完整收錄 14 大核心系統。
        </p>
      </div>

      {/* 搜尋框與分類篩選 */}
      <div className="space-y-4">
        <div className="relative">
          <Search className="w-4 h-4 text-slate-400 absolute left-4 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="搜尋指令（例如 /ai、.k、地震、開單、音樂...）"
            className="w-full pl-11 pr-4 py-3 rounded-xl bg-[#191d26]/90 border border-white/[0.1] text-white placeholder-slate-500 focus:outline-none focus:border-amber-400/60"
          />
        </div>

        <div className="flex flex-wrap gap-2">
          {groups.map((grp) => (
            <button
              key={grp}
              type="button"
              onClick={() => setSelectedGroup(grp)}
              className={`px-3.5 py-1.5 rounded-lg text-xs sm:text-sm font-medium transition-all ${
                selectedGroup === grp
                  ? 'bg-amber-500 text-[#0e1117] font-bold'
                  : 'bg-[#191d26]/80 text-slate-300 border border-white/[0.08] hover:border-amber-400/40'
              }`}
            >
              {grp}
            </button>
          ))}
        </div>
      </div>

      {/* 分類列表 */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        {filteredCategories.map((cat) => (
          <Link
            key={cat.slug}
            to={`/guides/${cat.slug}`}
            className="rounded-2xl bg-[#191d26]/80 backdrop-blur-xl border border-white/[0.08] hover:border-amber-400/40 p-6 transition-all flex flex-col justify-between"
          >
            <div>
              <div className="flex items-center justify-between gap-2 mb-3">
                <span className="text-2xl">{cat.icon}</span>
                <span className="px-2.5 py-0.5 text-xs font-semibold rounded-md bg-white/5 text-amber-300 border border-white/[0.08]">
                  {cat.group}
                </span>
              </div>
              <h2 className="text-lg font-bold text-white">{cat.title}</h2>
              <p className="mt-1.5 text-sm text-slate-400 line-clamp-2">{cat.summary}</p>
            </div>
            <div className="mt-4 pt-3 border-t border-white/[0.06] flex items-center justify-between text-xs text-amber-400 font-semibold tabular-nums">
              <span>收錄 {cat.commands.length} 組指令</span>
              <span>查看詳細用法 →</span>
            </div>
          </Link>
        ))}
      </div>
    </div>
  )
}
