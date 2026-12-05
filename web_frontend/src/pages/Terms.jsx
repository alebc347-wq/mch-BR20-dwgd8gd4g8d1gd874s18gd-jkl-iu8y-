export default function Terms() {
  return (
    <div className="max-w-3xl mx-auto px-4 sm:px-6 py-14 space-y-6">
      <h1 className="text-3xl font-bold text-white">使用條款與隱私權說明</h1>
      <div className="rounded-2xl bg-[#191d26]/85 backdrop-blur-xl border border-white/[0.08] p-6 space-y-4 text-sm text-slate-300 leading-relaxed">
        <p>
          歡迎使用「倉鼠勇者 4.0」（以下簡稱本機器人與官方網站）。當你將本機器人邀請至 Discord 伺服器或登入網頁控制中心，即表示你同意遵守本條款。
        </p>
        <h2 className="text-base font-bold text-amber-400">1. 資料使用與隱私</h2>
        <p>
          本系統僅於執行指令與網頁管理必要範圍內讀取伺服器 ID、頻道清單與使用者基本識別資訊，不會販售或外洩任何對話內容。
        </p>
        <h2 className="text-base font-bold text-amber-400">2. AI 服務與額度規範</h2>
        <p>
          Pro 方案提供之官方 AI 額度採每月定期重置，並設有合理使用上限；若超出額度或未訂閱方案，使用者可自行填入第三方 API Key (BYOK) 繼續使用。
        </p>
        <h2 className="text-base font-bold text-amber-400">3. 禁止濫用</h2>
        <p>
          禁止利用本機器人進行惡意洗版、炸群、繞過安全限制或違反 Discord 服務條款之行為，違者將列入全域黑名單。
        </p>
      </div>
    </div>
  )
}
