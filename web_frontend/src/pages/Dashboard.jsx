import { useEffect, useState } from 'react'
import { Bot, LogOut, Megaphone, PlusCircle, Send, Shield, Sparkles } from 'lucide-react'

export default function Dashboard() {
  const [me, setMe] = useState(null)
  const [loading, setLoading] = useState(true)
  const [selectedGuild, setSelectedGuild] = useState('')
  const [status, setStatus] = useState(null)

  // AI & Config states
  const [provider, setProvider] = useState('groq')
  const [byokKey, setByokKey] = useState('')
  const [cfgMsg, setCfgMsg] = useState('')
  const [aiPrompt, setAiPrompt] = useState('')
  const [aiOut, setAiOut] = useState('回覆會顯示在這裡（模型：clb 2）。')

  // Announcement states
  const [channelId, setChannelId] = useState('')
  const [annTitle, setAnnTitle] = useState('')
  const [annBody, setAnnBody] = useState('')
  const [annMsg, setAnnMsg] = useState('')

  // Server Management states
  const [newChName, setNewChName] = useState('')
  const [newChType, setNewChType] = useState('text')
  const [modMsg, setModMsg] = useState('')

  useEffect(() => {
    document.title = '網頁控制中心 | 倉鼠勇者 4.0'
    fetch('/api/me')
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (data && data.authenticated) {
          setMe(data)
          if (data.guilds && data.guilds.length > 0) {
            setSelectedGuild(data.guilds[0].id)
          }
        }
      })
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    if (!selectedGuild || !me) return
    const g = me.guilds.find((x) => x.id === selectedGuild)
    if (g && g.channels && g.channels.length > 0) {
      setChannelId(g.channels[0].id)
    }
    loadGuildStatus(selectedGuild)
  }, [selectedGuild, me])

  async function loadGuildStatus(gid) {
    const res = await fetch(`/api/guild/${gid}/status`)
    if (res.ok) {
      const d = await res.json()
      setStatus(d)
      setProvider(d.provider || 'groq')
    }
  }

  async function saveConfig() {
    setCfgMsg('儲存中...')
    const res = await fetch(`/api/guild/${selectedGuild}/config`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ provider, api_key: byokKey }),
    })
    const d = await res.json()
    setCfgMsg(res.ok ? '✅ 已儲存 AI 設定' : `❌ ${d.detail || '失敗'}`)
    setByokKey('')
    loadGuildStatus(selectedGuild)
  }

  async function callAI() {
    if (!aiPrompt.trim()) return
    setAiOut('思考中...')
    const res = await fetch(`/api/guild/${selectedGuild}/ai`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ prompt: aiPrompt }),
    })
    const d = await res.json()
    setAiOut(res.ok ? d.text : `❌ ${d.detail || '呼叫失敗'}`)
    loadGuildStatus(selectedGuild)
  }

  async function polishAnnouncement() {
    if (!annBody.trim()) return
    setAnnMsg('AI 潤飾中...')
    const res = await fetch(`/api/guild/${selectedGuild}/ai`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        prompt: `請幫我把以下 Discord 公告改成自然口語、重點清楚的版本（不要官腔）：\n${annBody}`,
      }),
    })
    const d = await res.json()
    if (res.ok) {
      setAnnBody(d.text)
      setAnnMsg('✅ 已用 AI 潤飾完成')
    } else {
      setAnnMsg(`❌ ${d.detail || '潤飾失敗'}`)
    }
    loadGuildStatus(selectedGuild)
  }

  async function sendAnnouncement() {
    setAnnMsg('發送中...')
    const res = await fetch(`/api/guild/${selectedGuild}/announce`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ channel_id: channelId, title: annTitle, content: annBody }),
    })
    const d = await res.json()
    setAnnMsg(res.ok ? '✅ 公告已發送到 Discord！' : `❌ ${d.detail || '發送失敗'}`)
  }

  async function createChannel() {
    if (!newChName.trim()) return
    setModMsg('建立中...')
    const res = await fetch(`/api/guild/${selectedGuild}/create_channel`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: newChName, type: newChType }),
    })
    const d = await res.json()
    setModMsg(res.ok ? `✅ 已建立頻道 #${d.name}` : `❌ ${d.detail || '建立失敗'}`)
    setNewChName('')
  }

  if (loading) {
    return <div className="max-w-5xl mx-auto px-4 py-20 text-center text-slate-400">載入控制中心中...</div>
  }

  if (!me) {
    return (
      <div className="max-w-xl mx-auto px-4 py-20">
        <div className="rounded-2xl bg-[#191d26]/90 backdrop-blur-xl border border-white/[0.08] p-8 text-center space-y-5">
          <h1 className="text-2xl font-bold text-white">登入倉鼠勇者 4.0 網頁控制中心</h1>
          <p className="text-sm text-slate-300">
            連接你的 Discord 帳號後，即可線上調用 clb 2 AI、管理每月官方額度、設定自訂 API Key、發送公告與建立伺服器頻道。
          </p>
          <a
            href="/auth/login"
            className="inline-flex items-center justify-center gap-2 px-6 py-3 rounded-xl font-bold bg-amber-500 hover:bg-amber-400 text-[#0e1117] shadow-lg shadow-amber-500/25 transition-all"
          >
            使用 Discord 帳號登入連線
          </a>
        </div>
      </div>
    )
  }

  const currentGuildObj = me.guilds.find((g) => g.id === selectedGuild)
  const reqPct = status ? Math.min(100, Math.round((status.requests_used / status.request_limit) * 100)) : 0
  const tokPct = status ? Math.min(100, Math.round((status.tokens_used / status.token_limit) * 100)) : 0

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-10 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold text-white">倉鼠勇者 4.0 網頁控制中心</h1>
          <p className="text-sm text-slate-400">
            已登入：<strong className="text-amber-300">{me.user.global_name || me.user.username}</strong>
          </p>
        </div>
        <a
          href="/auth/logout"
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm font-medium bg-white/5 hover:bg-white/10 text-slate-200 border border-white/10"
        >
          <LogOut className="w-4 h-4" />
          登出
        </a>
      </div>

      {/* 伺服器選擇 */}
      <div className="rounded-2xl bg-[#191d26]/85 backdrop-blur-xl border border-white/[0.08] p-5">
        <label className="block text-xs font-semibold text-slate-400 mb-2">選擇要管理的 Discord 伺服器</label>
        {me.guilds.length === 0 ? (
          <p className="text-sm text-rose-300">找不到你擁有管理權限且機器人已加入的伺服器。</p>
        ) : (
          <select
            value={selectedGuild}
            onChange={(e) => setSelectedGuild(e.target.value)}
            className="w-full px-3.5 py-2.5 rounded-xl bg-[#0e1117] border border-white/[0.1] text-white"
          >
            {me.guilds.map((g) => (
              <option key={g.id} value={g.id}>
                {g.name} ({g.member_count} 人)
              </option>
            ))}
          </select>
        )}
      </div>

      {selectedGuild && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* AI 額度與設定 */}
          <div className="rounded-2xl bg-[#191d26]/85 backdrop-blur-xl border border-white/[0.08] p-6 space-y-4">
            <div className="flex items-center gap-2 text-lg font-bold text-white">
              <Shield className="w-5 h-5 text-amber-400" />
              AI 額度與方案管理
            </div>
            {status && (
              <div className="space-y-2 text-sm">
                <div>
                  目前方案：
                  <strong className={status.is_pro ? 'text-[#E8B931]' : 'text-slate-200'}>
                    {status.is_pro ? '⚡ PRO 方案' : '免費方案'}
                  </strong>
                  {status.has_byok && <span className="ml-2 text-xs text-emerald-400">（已啟用自訂 Key）</span>}
                </div>
                <div className="tabular-nums text-slate-300">
                  本月請求：{status.requests_used} / {status.request_limit} 次
                </div>
                <div className="h-2.5 rounded-full bg-[#0e1117] overflow-hidden border border-white/[0.07]">
                  <div className="h-full bg-amber-500 transition-all" style={{ width: `${reqPct}%` }} />
                </div>
                <div className="tabular-nums text-slate-300">
                  本月 Token：{status.tokens_used.toLocaleString()} / {status.token_limit.toLocaleString()}
                </div>
                <div className="h-2.5 rounded-full bg-[#0e1117] overflow-hidden border border-white/[0.07]">
                  <div className="h-full bg-amber-400 transition-all" style={{ width: `${tokPct}%` }} />
                </div>
                <div className="text-xs text-slate-400">下次自動刷新：{status.reset_date}</div>
              </div>
            )}

            <div className="pt-2 space-y-3">
              <div>
                <label className="block text-xs font-semibold text-slate-400 mb-1">預設 AI 引擎</label>
                <select
                  value={provider}
                  onChange={(e) => setProvider(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg bg-[#0e1117] border border-white/[0.1] text-sm text-white"
                >
                  <option value="groq">Groq 極速推論</option>
                  <option value="openrouter">OpenRouter 多模型</option>
                  <option value="cloudflare">Cloudflare Workers AI</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-400 mb-1">
                  自訂 API Key (BYOK，支援 16 種主流 Key；輸入 CLEAR 清除)
                </label>
                <input
                  type="password"
                  value={byokKey}
                  onChange={(e) => setByokKey(e.target.value)}
                  placeholder="貼上你的 API Key..."
                  className="w-full px-3 py-2 rounded-lg bg-[#0e1117] border border-white/[0.1] text-sm text-white"
                />
              </div>
              <button
                type="button"
                onClick={saveConfig}
                className="px-4 py-2 rounded-lg text-sm font-bold bg-amber-500 hover:bg-amber-400 text-[#0e1117]"
              >
                儲存設定
              </button>
              {cfgMsg && <div className="text-xs text-slate-300">{cfgMsg}</div>}
            </div>
          </div>

          {/* 線上調用 AI */}
          <div className="rounded-2xl bg-[#191d26]/85 backdrop-blur-xl border border-white/[0.08] p-6 space-y-4">
            <div className="flex items-center gap-2 text-lg font-bold text-white">
              <Bot className="w-5 h-5 text-amber-400" />
              線上調用倉鼠勇者 AI (clb 2)
            </div>
            <textarea
              value={aiPrompt}
              onChange={(e) => setAiPrompt(e.target.value)}
              placeholder="直接在網頁呼叫機器人的 AI..."
              className="w-full h-28 p-3 rounded-xl bg-[#0e1117] border border-white/[0.1] text-sm text-white resize-y"
            />
            <button
              type="button"
              onClick={callAI}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm font-bold bg-amber-500 hover:bg-amber-400 text-[#0e1117]"
            >
              <Send className="w-4 h-4" />
              送出提問
            </button>
            <div className="p-3.5 rounded-xl bg-[#0e1117] border border-white/[0.07] text-sm text-slate-200 whitespace-pre-wrap min-h-[72px]">
              {aiOut}
            </div>
          </div>

          {/* 線上發送 Discord 公告 */}
          <div className="rounded-2xl bg-[#191d26]/85 backdrop-blur-xl border border-white/[0.08] p-6 space-y-3">
            <div className="flex items-center gap-2 text-lg font-bold text-white">
              <Megaphone className="w-5 h-5 text-amber-400" />
              讓機器人在 Discord 宣布事情
            </div>
            <select
              value={channelId}
              onChange={(e) => setChannelId(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-[#0e1117] border border-white/[0.1] text-sm text-white"
            >
              {(currentGuildObj?.channels || []).map((c) => (
                <option key={c.id} value={c.id}>
                  #{c.name}
                </option>
              ))}
            </select>
            <input
              value={annTitle}
              onChange={(e) => setAnnTitle(e.target.value)}
              placeholder="公告標題（例如：本週五晚間伺服器活動）"
              className="w-full px-3 py-2 rounded-lg bg-[#0e1117] border border-white/[0.1] text-sm text-white"
            />
            <textarea
              value={annBody}
              onChange={(e) => setAnnBody(e.target.value)}
              placeholder="輸入公告內容..."
              className="w-full h-24 p-3 rounded-lg bg-[#0e1117] border border-white/[0.1] text-sm text-white"
            />
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={polishAnnouncement}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm font-semibold bg-white/5 hover:bg-white/10 text-amber-300 border border-white/10"
              >
                <Sparkles className="w-4 h-4" />
                AI 潤飾文案
              </button>
              <button
                type="button"
                onClick={sendAnnouncement}
                className="px-4 py-2 rounded-lg text-sm font-bold bg-amber-500 hover:bg-amber-400 text-[#0e1117]"
              >
                立即發送到 Discord
              </button>
            </div>
            {annMsg && <div className="text-xs text-slate-300">{annMsg}</div>}
          </div>

          {/* 伺服器管理 + Pro 方案 */}
          <div className="rounded-2xl bg-[#191d26]/85 backdrop-blur-xl border border-white/[0.08] p-6 space-y-4">
            <div className="flex items-center gap-2 text-lg font-bold text-white">
              <PlusCircle className="w-5 h-5 text-amber-400" />
              快速伺服器管理與方案
            </div>
            <div className="space-y-2">
              <label className="block text-xs font-semibold text-slate-400">遠端建立新頻道</label>
              <div className="flex gap-2">
                <input
                  value={newChName}
                  onChange={(e) => setNewChName(e.target.value)}
                  placeholder="輸入新頻道名稱..."
                  className="flex-1 px-3 py-2 rounded-lg bg-[#0e1117] border border-white/[0.1] text-sm text-white"
                />
                <select
                  value={newChType}
                  onChange={(e) => setNewChType(e.target.value)}
                  className="px-3 py-2 rounded-lg bg-[#0e1117] border border-white/[0.1] text-sm text-white"
                >
                  <option value="text">文字頻道</option>
                  <option value="voice">語音頻道</option>
                </select>
                <button
                  type="button"
                  onClick={createChannel}
                  className="px-4 py-2 rounded-lg text-sm font-bold bg-amber-500 hover:bg-amber-400 text-[#0e1117]"
                >
                  建立
                </button>
              </div>
              {modMsg && <div className="text-xs text-slate-300">{modMsg}</div>}
            </div>

            <div className="pt-3 border-t border-white/[0.07] space-y-2">
              <div className="text-sm font-bold text-[#E8B931]">⚡ Pro / Pro+ 方案</div>
              <p className="text-xs text-slate-400">
                金鑰領取與線上購買系統目前仍在製作中，敬請期待。
              </p>
              <button
                type="button"
                disabled
                className="px-4 py-2 rounded-lg text-xs font-semibold bg-white/5 text-slate-500 border border-white/5 cursor-not-allowed"
              >
                線上購買（尚未開放）
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
