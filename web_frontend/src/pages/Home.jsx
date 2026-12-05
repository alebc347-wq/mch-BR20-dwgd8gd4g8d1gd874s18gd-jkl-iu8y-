import { Link } from 'react-router-dom'
import { motion } from 'framer-motion'
import { ArrowRight, BookOpen, ExternalLink, Globe, ShieldCheck, Sparkles, Terminal, Zap } from 'lucide-react'
import { INVITE_URL, TOPGG_URL, TOTAL_COMMAND_COUNT } from '../data/guidesData'
import { trackEvent } from '../components/Layout'

const CORE_SYSTEMS = [
  {
    icon: '🤖',
    title: '4.0 AI 總控台與官方引擎',
    desc: '搭載 clb 2 模型，支援自然語言管理伺服器、頻道摘要、地下城 RPG 與 16 種自備 API Key 自動辨識。',
    slug: 'ai-hub',
    accent: 'text-amber-400',
  },
  {
    icon: '🎵',
    title: '無損音樂播放系統',
    desc: '支援 YouTube 歌單解析、互動控制面板、Pro 24/7 語音不斷線駐留與 Ultra 專屬音效濾鏡。',
    slug: 'music',
    accent: 'text-[#B967FF]',
  },
  {
    icon: '🛡️',
    title: 'AutoMod × 超級防詐群',
    desc: '敏感詞過濾、刷屏限制、白名單與突發炸群一鍵清除，守住伺服器安全底線。',
    slug: 'automod',
    accent: 'text-[#E05A47]',
  },
  {
    icon: '🫨',
    title: '即時台灣地震天災監控',
    desc: '串接中央氣象署 CWA OpenData，第一時間把台灣有感地震報告推播到指定頻道。',
    slug: 'disaster',
    accent: 'text-[#2ECC71]',
  },
  {
    icon: '🛜',
    title: '跨群聊天配對系統',
    desc: '最多配對 5 個友群伺服器，讓不同社群的成員在同一個跨服頻道即時交流。',
    slug: 'cross-guild',
    accent: 'text-[#00D4AA]',
  },
  {
    icon: '📝',
    title: '戰隊考試、經濟與開單',
    desc: '整合題庫測驗、考官績效結算、倉鼠幣經濟、聊天等級與客服開單系統。',
    slug: 'exam',
    accent: 'text-[#FF6B9D]',
  },
]

export default function Home() {
  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 pt-12 pb-24 space-y-20">
      {/* Hero */}
      <section className="text-center max-w-4xl mx-auto">
        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.45 }}
          className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-[#191d26]/90 border border-amber-400/25 text-amber-300 text-xs sm:text-sm font-medium mb-6"
        >
          <Sparkles className="w-4 h-4 text-amber-400" />
          倉鼠勇者 4.0 正式大更新 — AI 總控台 × 網頁控制中心登場
        </motion.div>

        <motion.h1
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, delay: 0.05 }}
          className="text-4xl sm:text-6xl font-extrabold tracking-tight leading-tight"
        >
          <span className="block text-white">倉鼠勇者 4.0</span>
          <span className="block bg-gradient-to-r from-amber-300 via-amber-400 to-orange-400 bg-clip-text text-transparent mt-1">
            一隻搞定整個伺服器
          </span>
        </motion.h1>

        <motion.p
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, delay: 0.12 }}
          className="mt-6 text-base sm:text-lg text-slate-300 max-w-2xl mx-auto leading-relaxed"
        >
          全新深石板 × 暖琥珀設計系統，把官方 AI 引擎、24/7 無損音樂、AutoMod 防詐群、台灣地震推播、跨群聊天與戰隊考試系統全部整合在一起。
        </motion.p>

        <motion.div
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, delay: 0.18 }}
          className="mt-8 flex flex-wrap items-center justify-center gap-3.5"
        >
          <a
            href={INVITE_URL}
            target="_blank"
            rel="noreferrer"
            onClick={() => trackEvent('invite_bot_click', { location: 'hero' })}
            className="inline-flex items-center gap-2 px-6 py-3 rounded-xl font-bold bg-amber-500 hover:bg-amber-400 text-[#0e1117] shadow-lg shadow-amber-500/25 transition-all"
          >
            邀請倉鼠勇者 4.0
            <ExternalLink className="w-4 h-4" />
          </a>
          <Link
            to="/guides"
            className="inline-flex items-center gap-2 px-6 py-3 rounded-xl font-semibold bg-[#191d26]/90 hover:bg-[#222836] text-white border border-white/[0.1] transition-all"
          >
            <BookOpen className="w-4 h-4 text-amber-400" />
            查看全部 4.0 指令
          </Link>
          <Link
            to="/dashboard"
            className="inline-flex items-center gap-2 px-6 py-3 rounded-xl font-semibold bg-[#191d26]/90 hover:bg-[#222836] text-amber-300 border border-amber-400/30 transition-all"
          >
            <Globe className="w-4 h-4" />
            前往網頁控制中心
          </Link>
        </motion.div>

        {/* 3 欄數據卡片 */}
        <motion.div
          initial="hidden"
          whileInView="show"
          viewport={{ once: true, amount: 0.25 }}
          variants={{
            hidden: {},
            show: { transition: { staggerChildren: 0.08 } },
          }}
          className="mt-12 grid grid-cols-1 sm:grid-cols-3 gap-4"
        >
          {[
            { val: `${TOTAL_COMMAND_COUNT}+`, label: '收錄指令與實用功能', cls: 'text-amber-400 tabular-nums' },
            { val: '14 大系統', label: '完整功能模組整合', cls: 'text-white tabular-nums' },
            { val: 'v4.0', label: 'AI + 網頁控制中心', cls: 'text-[#E8B931] font-mono' },
          ].map((item) => (
            <motion.div
              key={item.label}
              variants={{
                hidden: { opacity: 0, y: 18, scale: 0.96 },
                show: { opacity: 1, y: 0, scale: 1, transition: { type: 'spring', stiffness: 260, damping: 22 } },
              }}
              whileHover={{ y: -4, borderColor: 'rgba(245, 166, 35, 0.35)' }}
              className="rounded-2xl bg-[#191d26]/80 backdrop-blur-xl border border-white/[0.08] p-5 transition-colors"
            >
              <div className={`text-3xl font-extrabold ${item.cls}`}>{item.val}</div>
              <div className="mt-1 text-sm text-slate-400">{item.label}</div>
            </motion.div>
          ))}
        </motion.div>
      </section>

      {/* 4.0 三大亮點橫條 */}
      <motion.section
        initial="hidden"
        whileInView="show"
        viewport={{ once: true, amount: 0.2 }}
        variants={{
          hidden: {},
          show: { transition: { staggerChildren: 0.1 } },
        }}
        className="grid grid-cols-1 md:grid-cols-3 gap-4"
      >
        <motion.div
          variants={{ hidden: { opacity: 0, y: 20 }, show: { opacity: 1, y: 0, transition: { duration: 0.45 } } }}
          whileHover={{ y: -4 }}
          className="rounded-2xl bg-[#191d26]/80 backdrop-blur-xl border border-white/[0.08] p-6 flex items-start gap-4"
        >
          <div className="p-2.5 rounded-xl bg-amber-500/15 text-amber-400 shrink-0">
            <Terminal className="w-5 h-5" />
          </div>
          <div>
            <h3 className="font-bold text-white">雙指令格式，上手更快</h3>
            <p className="mt-1 text-sm text-slate-400">
              同時支援 <code className="text-amber-300">/ai</code>、<code className="text-amber-300">/play</code> 斜線指令與 <code className="text-amber-300">.k</code>、<code className="text-amber-300">.b</code>、<code className="text-amber-300">.t</code>、<code className="text-amber-300">.ro</code> 極速前綴簡寫。
            </p>
          </div>
        </motion.div>

        <motion.div
          variants={{ hidden: { opacity: 0, y: 20 }, show: { opacity: 1, y: 0, transition: { duration: 0.45 } } }}
          whileHover={{ y: -4 }}
          className="rounded-2xl bg-[#191d26]/80 backdrop-blur-xl border border-white/[0.08] p-6 flex items-start gap-4"
        >
          <div className="p-2.5 rounded-xl bg-[#E05A47]/15 text-[#E05A47] shrink-0">
            <ShieldCheck className="w-5 h-5" />
          </div>
          <div>
            <h3 className="font-bold text-white">防詐群 + AutoMod 雙重把關</h3>
            <p className="mt-1 text-sm text-slate-400">
              敏感詞過濾、刷屏白名單，遇突發炸群一鍵檢測並批次刪除異常頻道。
            </p>
          </div>
        </motion.div>

        <motion.div
          variants={{ hidden: { opacity: 0, y: 20 }, show: { opacity: 1, y: 0, transition: { duration: 0.45 } } }}
          whileHover={{ y: -4 }}
          className="rounded-2xl bg-[#191d26]/80 backdrop-blur-xl border border-white/[0.08] p-6 flex items-start gap-4"
        >
          <div className="p-2.5 rounded-xl bg-[#2ECC71]/15 text-[#2ECC71] shrink-0">
            <Zap className="w-5 h-5" />
          </div>
          <div>
            <h3 className="font-bold text-white">4.0 內建網頁控制中心</h3>
            <p className="mt-1 text-sm text-slate-400">
              輸入 <code className="text-amber-300">/web</code> 或直接登入官網，在瀏覽器即時調用 AI、管理額度與發公告。
            </p>
          </div>
        </motion.div>
      </motion.section>

      {/* 4.0 核心系統總覽 (3x2) */}
      <section>
        <div className="flex items-end justify-between mb-6 gap-4">
          <div>
            <h2 className="text-2xl sm:text-3xl font-bold text-white">4.0 核心系統總覽</h2>
            <p className="mt-1 text-sm text-slate-400">點選任一系統卡片，直接查看完整指令與操作說明</p>
          </div>
          <Link
            to="/guides"
            className="inline-flex items-center gap-1 text-sm font-semibold text-amber-400 hover:text-amber-300"
          >
            全部 14 大分類
            <ArrowRight className="w-4 h-4" />
          </Link>
        </div>

        <motion.div
          initial="hidden"
          whileInView="show"
          viewport={{ once: true, amount: 0.15 }}
          variants={{
            hidden: {},
            show: { transition: { staggerChildren: 0.07 } },
          }}
          className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5"
        >
          {CORE_SYSTEMS.map((sys) => (
            <motion.div
              key={sys.slug}
              variants={{
                hidden: { opacity: 0, y: 22 },
                show: { opacity: 1, y: 0, transition: { type: 'spring', stiffness: 240, damping: 22 } },
              }}
              whileHover={{ y: -6, scale: 1.015 }}
              whileTap={{ scale: 0.98 }}
            >
              <Link
                to={`/guides/${sys.slug}`}
                className="block h-full group rounded-2xl bg-[#191d26]/80 backdrop-blur-xl border border-white/[0.08] hover:border-amber-400/40 p-6 transition-colors"
              >
                <div className="text-3xl mb-3 group-hover:scale-110 transition-transform inline-block">{sys.icon}</div>
                <h3 className={`text-lg font-bold ${sys.accent} group-hover:underline`}>{sys.title}</h3>
                <p className="mt-2 text-sm text-slate-300 leading-relaxed">{sys.desc}</p>
              </Link>
            </motion.div>
          ))}
        </motion.div>
      </section>

      {/* 底部 CTA */}
      <section className="rounded-2xl bg-[#191d26]/90 backdrop-blur-xl border border-amber-400/20 p-8 sm:p-10 text-center">
        <h2 className="text-2xl sm:text-3xl font-bold text-white">準備好讓伺服器升級到 4.0 了嗎？</h2>
        <p className="mt-2 text-slate-300 text-sm sm:text-base max-w-xl mx-auto">
          前往指令攻略中心查詢全部用法，或到 Top.gg 投下一票支持倉鼠勇者。
        </p>
        <div className="mt-6 flex flex-wrap justify-center gap-3">
          <Link
            to="/guides"
            className="px-6 py-2.5 rounded-xl font-bold bg-amber-500 hover:bg-amber-400 text-[#0e1117] shadow-lg shadow-amber-500/25 transition-all"
          >
            前往指令攻略中心
          </Link>
          <a
            href={TOPGG_URL}
            target="_blank"
            rel="noreferrer"
            className="px-6 py-2.5 rounded-xl font-semibold bg-white/5 hover:bg-white/10 text-white border border-white/10 transition-all"
          >
            前往 Top.gg 投票支持
          </a>
        </div>
      </section>
    </div>
  )
}
