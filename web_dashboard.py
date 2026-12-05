"""
倉鼠勇者4.0 — 內建輕量網頁控制中心 (FastAPI + Discord OAuth2)
隨機器人同進程啟動，零額外服務開銷，提供：
1. Discord OAuth2 登入連線
2. 線上管理伺服器 AI 設定與線上即時調用 AI
3. 線上選擇頻道發送 Discord 公告（支援 AI 潤飾文案）
4. Pro 官方每月額度管理與進度儀表板
5. Pro / Pro+ 升級專區（線上購買尚未開放，支援線上輸入激活碼啟用）
"""

from __future__ import annotations

import hashlib
import hmac
import html
import json
import secrets
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlencode

import aiohttp
import discord
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from config import (
    BOT_NAME,
    BOT_VERSION,
    Colors,
    DISCORD_CLIENT_ID,
    DISCORD_CLIENT_SECRET,
    WEB_BASE_URL,
    WEB_SESSION_SECRET,
)
from utils.ai_engine import DEFAULT_MODELS, PROVIDER_LABELS, ai_engine
from utils.speed_tier import speed_tier

# 極輕量記憶體 Session 與一次性免設定登入 Token 儲存
_SESSIONS: dict[str, dict[str, Any]] = {}
_MAGIC_TOKENS: dict[str, dict[str, Any]] = {}


def create_magic_login_token(bot, user: discord.abc.User, current_guild: discord.Guild | None = None) -> str:
    """供 /web 指令產生一次性免設定登入連結（免設 Client Secret 與 OAuth Redirect URI）"""
    if len(_MAGIC_TOKENS) > 300:
        for k in list(_MAGIC_TOKENS.keys())[:150]:
            _MAGIC_TOKENS.pop(k, None)
    is_creator = user.id == 1437408048934027274
    guilds_data = []
    seen: set[int] = set()
    for g in bot.guilds:
        if is_creator or g.owner_id == user.id:
            guilds_data.append({"id": str(g.id), "permissions": 0x20, "owner": True})
            seen.add(g.id)
            continue
        member = g.get_member(user.id)
        if member and (member.guild_permissions.manage_guild or member.guild_permissions.administrator):
            guilds_data.append({"id": str(g.id), "permissions": 0x20, "owner": False})
            seen.add(g.id)
    if current_guild and current_guild.id not in seen:
        guilds_data.append({"id": str(current_guild.id), "permissions": 0x20, "owner": False})
    tok = secrets.token_urlsafe(24)
    _MAGIC_TOKENS[tok] = {
        "user": {
            "id": str(user.id),
            "username": user.name,
            "global_name": getattr(user, "global_name", None) or user.display_name,
        },
        "guilds": guilds_data,
    }
    return tok


def _get_session(request: Request) -> dict[str, Any] | None:
    sid = request.cookies.get("hh_session")
    if not sid:
        return None
    return _SESSIONS.get(sid)


def _create_session(data: dict[str, Any]) -> str:
    # 控制記憶體上限，超過 500 筆清掉最舊的一半
    if len(_SESSIONS) > 500:
        for k in list(_SESSIONS.keys())[:250]:
            _SESSIONS.pop(k, None)
    sid = secrets.token_urlsafe(24)
    _SESSIONS[sid] = data
    return sid


def _user_manageable_guilds(bot, session: dict[str, Any]) -> list[dict[str, Any]]:
    """回傳使用者有管理權限且機器人也在裡面的伺服器清單"""
    allowed_ids = {int(g["id"]) for g in session.get("guilds", []) if (int(g.get("permissions", 0)) & 0x20) or g.get("owner")}
    result = []
    for guild in bot.guilds:
        if guild.id in allowed_ids:
            channels = [
                {"id": str(ch.id), "name": ch.name}
                for ch in guild.text_channels
                if ch.permissions_for(guild.me).send_messages
            ]
            result.append(
                {
                    "id": str(guild.id),
                    "name": guild.name,
                    "member_count": guild.member_count or 0,
                    "icon": str(guild.icon.url) if guild.icon else "",
                    "channels": channels[:40],
                }
            )
    return result


def _render_page(title: str, body_html: str) -> HTMLResponse:
    page = f"""<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)} | {BOT_NAME}</title>
<style>
  :root {{
    --bg: #12151c;
    --surface: #191d26;
    --surface-2: #222836;
    --border: #2c3445;
    --text: #eef1f6;
    --muted: #98a3b8;
    --accent: #f5a623;
    --accent-hover: #e09212;
    --ok: #2ecc71;
    --danger: #e05a47;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans TC", sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.6;
  }}
  a {{ color: var(--accent); text-decoration: none; }}
  .wrap {{ max-width: 1080px; margin: 0 auto; padding: 24px 20px 64px; }}
  .topbar {{
    display: flex; align-items: center; justify-content: space-between;
    padding: 16px 0 24px; border-bottom: 1px solid var(--border); margin-bottom: 28px;
    gap: 12px; flex-wrap: wrap;
  }}
  .brand {{ font-size: 20px; font-weight: 700; letter-spacing: .3px; display: flex; align-items: center; gap: 10px; }}
  .badge {{
    font-size: 12px; padding: 3px 8px; border-radius: 6px;
    background: var(--surface-2); border: 1px solid var(--border); color: var(--accent);
  }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(310px, 1fr)); gap: 18px; }}
  .card {{
    background: var(--surface); border: 1px solid var(--border);
    border-radius: 12px; padding: 20px;
  }}
  .card h2, .card h3 {{ margin: 0 0 12px; font-size: 17px; }}
  .muted {{ color: var(--muted); font-size: 14px; }}
  .btn {{
    display: inline-flex; align-items: center; justify-content: center; gap: 6px;
    padding: 10px 16px; border-radius: 8px; border: 1px solid transparent;
    background: var(--accent); color: #12151c; font-weight: 700; cursor: pointer;
    font-size: 14px;
  }}
  .btn:hover {{ background: var(--accent-hover); }}
  .btn-ghost {{
    background: var(--surface-2); color: var(--text); border-color: var(--border);
  }}
  .btn-ghost:hover {{ border-color: var(--accent); }}
  .btn-disabled {{
    background: var(--surface-2); color: var(--muted); border-color: var(--border);
    cursor: not-allowed; opacity: .7;
  }}
  input, select, textarea {{
    width: 100%; padding: 10px 12px; border-radius: 8px;
    border: 1px solid var(--border); background: var(--bg); color: var(--text);
    font-size: 14px; margin: 6px 0 12px; font-family: inherit;
  }}
  textarea {{ min-height: 92px; resize: vertical; }}
  label {{ font-size: 13px; color: var(--muted); font-weight: 600; display: block; }}
  .bar-bg {{
    height: 10px; background: var(--bg); border-radius: 99px; overflow: hidden;
    border: 1px solid var(--border); margin: 6px 0 12px;
  }}
  .bar-fill {{ height: 100%; background: var(--accent); transition: width .25s ease; }}
  .out {{
    background: var(--bg); border: 1px solid var(--border); border-radius: 8px;
    padding: 12px; font-size: 14px; white-space: pre-wrap; min-height: 54px; margin-top: 10px;
  }}
  .row {{ display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }}
  .plan-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 14px; margin-top: 12px; }}
  .plan-box {{
    background: var(--surface-2); border: 1px solid var(--border); border-radius: 10px; padding: 16px;
  }}
  .plan-box.highlight {{ border-color: var(--accent); }}
  ul {{ padding-left: 18px; margin: 8px 0 14px; color: var(--muted); font-size: 14px; }}
</style>
</head>
<body>
<div class="wrap">
{body_html}
</div>
</body>
</html>"""
    return HTMLResponse(page)


def create_web_app(bot) -> FastAPI:
    app = FastAPI(title=f"{BOT_NAME} 控制中心", docs_url=None, redoc_url=None)

    @app.get("/health")
    async def health():
        return {
            "status": "ok",
            "version": BOT_VERSION,
            "bot_ready": bot.is_ready(),
            "guilds": len(bot.guilds),
        }

    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request):
        session = _get_session(request)
        if session:
            return RedirectResponse("/dashboard")

        oauth_ready = bool(DISCORD_CLIENT_ID and DISCORD_CLIENT_SECRET)
        login_btn = (
            '<a class="btn" href="/auth/login">使用 Discord 帳號登入連線</a>'
            if oauth_ready
            else '<span class="badge" style="padding:10px 14px;font-size:14px;">💡 請直接在 Discord 輸入 /web 點按鈕即可一鍵免設定登入</span>'
        )
        body = f"""
        <div class="topbar">
          <div class="brand">🐹 {BOT_NAME} <span class="badge">v{BOT_VERSION}</span></div>
          <div class="muted">雲端輕量整合面板</div>
        </div>
        <div class="card" style="max-width:720px;margin:24px auto;">
          <h2>登入你的 Discord 帳號，直接從網頁控制機器人</h2>
          <p class="muted">
            連上你的伺服器後，你可以在這裡直接調用 AI、管理每月官方額度、指定頻道發送公告，或啟用 Pro 方案。
          </p>
          <div class="row" style="margin-top:18px;">
            {login_btn}
          </div>
          <div class="plan-grid" style="margin-top:26px;">
            <div class="plan-box">
              <strong>免費方案</strong>
              <ul>
                <li>基礎管理、遊戲與工具</li>
                <li>支援填入自己的 API Key (BYOK)</li>
                <li>網頁公告與設定管理</li>
              </ul>
            </div>
            <div class="plan-box highlight">
              <strong>Pro 方案</strong>
              <ul>
                <li>免填 Key 直接用官方 AI</li>
                <li>每月 120 次 / 60,000 Tokens 自動刷新</li>
                <li>0 秒指令連發</li>
              </ul>
              <span class="badge">線上購買即將開放</span>
            </div>
          </div>
        </div>
        """
        return _render_page("登入", body)

    @app.get("/auth/magic")
    async def auth_magic(token: str = ""):
        payload = _MAGIC_TOKENS.pop(token, None)
        if not payload:
            return RedirectResponse("/")
        sid = _create_session(payload)
        resp = RedirectResponse("/dashboard")
        resp.set_cookie("hh_session", sid, httponly=True, samesite="lax", max_age=86400)
        return resp

    def _get_base_url(request: Request) -> str:
        pub = (getattr(bot, "public_web_url", "") or "").strip().rstrip("/")
        if pub and pub.startswith("https://"):
            return pub
        proto = request.headers.get("x-forwarded-proto") or request.url.scheme or "https"
        host = request.headers.get("x-forwarded-host") or request.headers.get("host")
        if host:
            return f"{proto}://{host}".rstrip("/")
        return WEB_BASE_URL.rstrip("/")

    @app.get("/auth/login")
    async def auth_login(request: Request):
        if not (DISCORD_CLIENT_ID and DISCORD_CLIENT_SECRET):
            raise HTTPException(status_code=503, detail="尚未設定 DISCORD_CLIENT_ID / DISCORD_CLIENT_SECRET")
        base_url = _get_base_url(request)
        params = urlencode(
            {
                "client_id": DISCORD_CLIENT_ID,
                "redirect_uri": f"{base_url}/auth/callback",
                "response_type": "code",
                "scope": "identify guilds",
            }
        )
        return RedirectResponse(f"https://discord.com/api/oauth2/authorize?{params}")

    @app.get("/auth/callback")
    async def auth_callback(request: Request, code: str = ""):
        if not code:
            return RedirectResponse("/")
        base_url = _get_base_url(request)
        async with aiohttp.ClientSession() as http:
            token_resp = await http.post(
                "https://discord.com/api/oauth2/token",
                data={
                    "client_id": DISCORD_CLIENT_ID,
                    "client_secret": DISCORD_CLIENT_SECRET,
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": f"{base_url}/auth/callback",
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            token_data = await token_resp.json()
            access_token = token_data.get("access_token")
            if not access_token:
                raise HTTPException(status_code=400, detail="Discord OAuth 驗證失敗，請重新登入。")

            headers = {"Authorization": f"Bearer {access_token}"}
            async with http.get("https://discord.com/api/users/@me", headers=headers) as u_res:
                user = await u_res.json()
            async with http.get("https://discord.com/api/users/@me/guilds", headers=headers) as g_res:
                guilds = await g_res.json()

        sid = _create_session({"user": user, "guilds": guilds if isinstance(guilds, list) else []})
        resp = RedirectResponse("/dashboard")
        resp.set_cookie("hh_session", sid, httponly=True, samesite="lax", max_age=86400)
        return resp

    @app.get("/auth/logout")
    async def auth_logout(request: Request):
        sid = request.cookies.get("hh_session")
        if sid:
            _SESSIONS.pop(sid, None)
        resp = RedirectResponse("/")
        resp.delete_cookie("hh_session")
        return resp

    @app.get("/dashboard", response_class=HTMLResponse)
    async def dashboard(request: Request):
        session = _get_session(request)
        if not session:
            return RedirectResponse("/")

        user = session["user"]
        guilds = _user_manageable_guilds(bot, session)
        guilds_json = json.dumps(guilds, ensure_ascii=False)
        username = html.escape(user.get("global_name") or user.get("username") or "使用者")

        body = f"""
        <div class="topbar">
          <div class="brand">🐹 {BOT_NAME} <span class="badge">v{BOT_VERSION}</span></div>
          <div class="row">
            <span class="muted">已登入：<strong>{username}</strong></span>
            <a class="btn btn-ghost" href="/auth/logout">登出</a>
          </div>
        </div>

        <div class="card" style="margin-bottom:18px;">
          <label for="guildSelect">選擇要管理的 Discord 伺服器</label>
          <select id="guildSelect"></select>
          <div id="guildHint" class="muted"></div>
        </div>

        <div class="grid">
          <div class="card">
            <h2>📊 AI 額度與方案管理</h2>
            <div id="quotaBox" class="muted">載入中...</div>
            <label>切換預設 AI 引擎</label>
            <select id="providerSelect">
              <option value="groq">Groq 極速推論</option>
              <option value="openrouter">OpenRouter 多模型</option>
              <option value="cloudflare">Cloudflare Workers AI</option>
            </select>
            <label>自訂 API Key (BYOK，留空則使用 Pro 官方 Key)</label>
            <input id="byokInput" type="password" placeholder="留空不變更，輸入 CLEAR 清除自訂 Key">
            <button class="btn" onclick="saveConfig()">儲存設定</button>
            <div id="cfgMsg" class="muted" style="margin-top:8px;"></div>
          </div>

          <div class="card">
            <h2>🤖 線上調用倉鼠勇者 AI</h2>
            <label>輸入要問 AI 的內容</label>
            <textarea id="aiPrompt" placeholder="直接在網頁呼叫機器人的 AI..."></textarea>
            <button class="btn" onclick="callAI()">送出提問</button>
            <div id="aiOut" class="out">回覆會顯示在這裡。</div>
          </div>

          <div class="card">
            <h2>📢 讓機器人在 Discord 宣布事情</h2>
            <label>選擇公告頻道</label>
            <select id="channelSelect"></select>
            <label>公告標題</label>
            <input id="annTitle" placeholder="例如：本週五晚間伺服器活動通知">
            <label>公告內容</label>
            <textarea id="annBody" placeholder="輸入公告內容..."></textarea>
            <div class="row">
              <button class="btn btn-ghost" onclick="polishAnnouncement()">✨ AI 潤飾文案</button>
              <button class="btn" onclick="sendAnnouncement()">立即發送到 Discord</button>
            </div>
            <div id="annMsg" class="muted" style="margin-top:8px;"></div>
          </div>

          <div class="card">
            <h2>⚡ 升級 Pro 方案</h2>
            <p class="muted">升級後免填 API Key 直接享每月官方 AI 額度與 0 秒指令連發。</p>
            <div class="plan-grid">
              <div class="plan-box highlight">
                <strong>Pro 方案</strong>
                <ul>
                  <li>官方 AI 每月 120 次 / 60,000 Tokens</li>
                  <li>0 秒無冷卻指令通道</li>
                </ul>
                <button class="btn btn-disabled" disabled>線上購買（即將開放）</button>
              </div>
              <div class="plan-box">
                <strong>Pro+ 進階版</strong>
                <ul>
                  <li>更高官方 AI 每月額度</li>
                  <li>專屬模型與優先通道</li>
                </ul>
                <button class="btn btn-disabled" disabled>尚未開放購買</button>
              </div>
            </div>
            <div style="margin-top:14px;border-top:1px solid var(--border);padding-top:12px;">
              <label>已有 Pro 激活碼？直接在此啟用</label>
              <div class="row">
                <input id="proKeyInput" placeholder="輸入你的 Pro Key..." style="flex:1;margin:0;">
                <button class="btn" onclick="activatePro()">啟用</button>
              </div>
              <div id="proMsg" class="muted" style="margin-top:8px;"></div>
            </div>
          </div>
        </div>

        <script>
        const GUILDS = {guilds_json};
        const gSel = document.getElementById("guildSelect");
        const cSel = document.getElementById("channelSelect");

        function init() {{
          if (!GUILDS.length) {{
            document.getElementById("guildHint").innerText = "找不到你擁有管理權限且機器人已加入的伺服器。";
            return;
          }}
          GUILDS.forEach(g => {{
            const opt = document.createElement("option");
            opt.value = g.id;
            opt.textContent = `${{g.name}} (${{g.member_count}} 人)`;
            gSel.appendChild(opt);
          }});
          gSel.addEventListener("change", loadGuild);
          loadGuild();
        }}

        async function loadGuild() {{
          const gid = gSel.value;
          const g = GUILDS.find(x => x.id === gid);
          cSel.innerHTML = "";
          (g?.channels || []).forEach(c => {{
            const opt = document.createElement("option");
            opt.value = c.id;
            opt.textContent = "#" + c.name;
            cSel.appendChild(opt);
          }});
          const res = await fetch(`/api/guild/${{gid}}/status`);
          const d = await res.json();
          if (!res.ok) {{ document.getElementById("quotaBox").innerText = d.detail || "讀取失敗"; return; }}
          document.getElementById("providerSelect").value = d.provider;
          const reqPct = Math.min(100, Math.round((d.requests_used / d.request_limit) * 100));
          const tokPct = Math.min(100, Math.round((d.tokens_used / d.token_limit) * 100));
          document.getElementById("quotaBox").innerHTML = `
            <div>方案：<strong>${{d.is_pro ? "⚡ PRO 方案" : "免費方案"}}</strong> ${{d.has_byok ? "（已啟用自訂 Key）" : ""}}</div>
            <div style="margin-top:8px;">本月請求：${{d.requests_used}} / ${{d.request_limit}} 次</div>
            <div class="bar-bg"><div class="bar-fill" style="width:${{reqPct}}%"></div></div>
            <div>本月 Token：${{d.tokens_used.toLocaleString()}} / ${{d.token_limit.toLocaleString()}}</div>
            <div class="bar-bg"><div class="bar-fill" style="width:${{tokPct}}%"></div></div>
            <div>下次刷新：${{d.reset_date}}</div>
          `;
        }}

        async function saveConfig() {{
          const gid = gSel.value;
          const res = await fetch(`/api/guild/${{gid}}/config`, {{
            method: "POST",
            headers: {{"Content-Type": "application/json"}},
            body: JSON.stringify({{
              provider: document.getElementById("providerSelect").value,
              api_key: document.getElementById("byokInput").value
            }})
          }});
          const d = await res.json();
          document.getElementById("cfgMsg").innerText = res.ok ? "✅ 已儲存設定" : ("❌ " + (d.detail || "失敗"));
          document.getElementById("byokInput").value = "";
          loadGuild();
        }}

        async function callAI() {{
          const gid = gSel.value;
          const prompt = document.getElementById("aiPrompt").value.trim();
          if (!prompt) return;
          document.getElementById("aiOut").innerText = "思考中...";
          const res = await fetch(`/api/guild/${{gid}}/ai`, {{
            method: "POST",
            headers: {{"Content-Type": "application/json"}},
            body: JSON.stringify({{ prompt }})
          }});
          const d = await res.json();
          document.getElementById("aiOut").innerText = res.ok ? d.text : ("❌ " + (d.detail || "呼叫失敗"));
          loadGuild();
        }}

        async function polishAnnouncement() {{
          const gid = gSel.value;
          const body = document.getElementById("annBody").value.trim();
          if (!body) return;
          document.getElementById("annMsg").innerText = "AI 潤飾中...";
          const res = await fetch(`/api/guild/${{gid}}/ai`, {{
            method: "POST",
            headers: {{"Content-Type": "application/json"}},
            body: JSON.stringify({{ prompt: "請幫我把以下 Discord 公告改成自然口語、重點清楚的版本（不要官腔）：\\n" + body }})
          }});
          const d = await res.json();
          if (res.ok) {{
            document.getElementById("annBody").value = d.text;
            document.getElementById("annMsg").innerText = "✅ 已用 AI 潤飾完成";
          }} else {{
            document.getElementById("annMsg").innerText = "❌ " + (d.detail || "潤飾失敗");
          }}
          loadGuild();
        }}

        async function sendAnnouncement() {{
          const gid = gSel.value;
          const res = await fetch(`/api/guild/${{gid}}/announce`, {{
            method: "POST",
            headers: {{"Content-Type": "application/json"}},
            body: JSON.stringify({{
              channel_id: cSel.value,
              title: document.getElementById("annTitle").value,
              content: document.getElementById("annBody").value
            }})
          }});
          const d = await res.json();
          document.getElementById("annMsg").innerText = res.ok ? "✅ 公告已發送到 Discord！" : ("❌ " + (d.detail || "發送失敗"));
        }}

        async function activatePro() {{
          const gid = gSel.value;
          const key = document.getElementById("proKeyInput").value.trim();
          if (!key) return;
          const res = await fetch(`/api/guild/${{gid}}/activate_pro`, {{
            method: "POST",
            headers: {{"Content-Type": "application/json"}},
            body: JSON.stringify({{ key }})
          }});
          const d = await res.json();
          document.getElementById("proMsg").innerText = res.ok ? "✅ Pro 方案已啟用！" : ("❌ " + (d.detail || "激活碼無效"));
          loadGuild();
        }}

        init();
        </script>
        """
        return _render_page("控制中心", body)

    def _require_guild_access(request: Request, guild_id: int):
        session = _get_session(request)
        if not session:
            raise HTTPException(status_code=401, detail="請先登入 Discord 帳號")
        allowed = {int(g["id"]) for g in session.get("guilds", []) if (int(g.get("permissions", 0)) & 0x20) or g.get("owner")}
        if guild_id not in allowed:
            raise HTTPException(status_code=403, detail="你沒有管理這個伺服器的權限")
        guild = bot.get_guild(guild_id)
        if not guild:
            raise HTTPException(status_code=404, detail="機器人不在這個伺服器中")
        return session, guild

    @app.get("/api/guild/{guild_id}/status")
    async def api_guild_status(guild_id: int, request: Request):
        _require_guild_access(request, guild_id)
        st = await ai_engine.get_quota_status(bot.db, guild_id)
        return {
            "is_pro": st.is_pro,
            "has_byok": st.has_byok,
            "provider": st.provider,
            "model": st.model,
            "requests_used": st.requests_used,
            "request_limit": st.request_limit,
            "tokens_used": st.tokens_used,
            "token_limit": st.token_limit,
            "reset_date": st.reset_date,
        }

    @app.post("/api/guild/{guild_id}/config")
    async def api_guild_config(guild_id: int, request: Request):
        _require_guild_access(request, guild_id)
        data = await request.json()
        prov = str(data.get("provider", "groq")).lower()
        if prov not in ("groq", "openrouter", "cloudflare"):
            raise HTTPException(status_code=400, detail="不支援的供應商")
        updates: dict[str, Any] = {"provider": prov, "model": DEFAULT_MODELS[prov]}
        raw_key = str(data.get("api_key") or "").strip()
        if raw_key:
            key_val = None if raw_key.upper() == "CLEAR" else raw_key
            if prov == "groq":
                updates["groq_key"] = key_val
            elif prov == "openrouter":
                updates["openrouter_key"] = key_val
            else:
                updates["cloudflare_token"] = key_val
        await ai_engine.update_guild_config(bot.db, guild_id, **updates)
        return {"ok": True}

    @app.post("/api/guild/{guild_id}/ai")
    async def api_guild_ai(guild_id: int, request: Request):
        _require_guild_access(request, guild_id)
        data = await request.json()
        prompt = str(data.get("prompt") or "").strip()
        if not prompt:
            raise HTTPException(status_code=400, detail="請輸入提示詞")
        try:
            res = await ai_engine.complete(bot.db, guild_id, prompt)
            return {"text": res.text, "provider": res.provider, "model": res.model}
        except Exception as err:
            raise HTTPException(status_code=400, detail=str(err))

    @app.post("/api/guild/{guild_id}/announce")
    async def api_guild_announce(guild_id: int, request: Request):
        session, guild = _require_guild_access(request, guild_id)
        data = await request.json()
        channel_id = int(data.get("channel_id") or 0)
        title = str(data.get("title") or "📢 伺服器公告").strip()
        content = str(data.get("content") or "").strip()
        if not content:
            raise HTTPException(status_code=400, detail="請輸入公告內容")
        ch = guild.get_channel(channel_id)
        if not isinstance(ch, discord.TextChannel):
            raise HTTPException(status_code=404, detail="找不到指定的文字頻道")
        author_name = session["user"].get("global_name") or session["user"].get("username") or "管理員"
        embed = discord.Embed(title=title[:256], description=content[:4000], color=Colors.PRIMARY)
        embed.set_footer(text=f"由 {author_name} 透過倉鼠勇者 {BOT_VERSION} 網頁面板發佈")
        await ch.send(embed=embed)
        return {"ok": True}

    @app.post("/api/guild/{guild_id}/activate_pro")
    async def api_activate_pro(guild_id: int, request: Request):
        session, _ = _require_guild_access(request, guild_id)
        data = await request.json()
        key = str(data.get("key") or "").strip()
        user_id = int(session["user"]["id"])
        ok = await bot.db.use_pro_key(key, guild_id, user_id)
        if not ok:
            raise HTTPException(status_code=400, detail="無效或已使用過的激活碼")
        speed_tier.invalidate_guild(guild_id)
        return {"ok": True}

    return app
