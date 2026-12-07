"""
倉鼠勇者4.0 全域 AI 引擎與 Pro 官方每月額度守門員
- 嚴格門禁：未啟用 Pro 方案的伺服器，禁止使用官方 API Key，必須填入自己的 API Key (BYOK)
- 支援自動辨識各大主流 AI API Key 格式：
  Groq (gsk_)、OpenRouter (sk-or-)、Google Gemini (AIza)、Anthropic Claude (sk-ant-)、
  OpenAI (sk- / sk-proj-)、xAI Grok (xai-)、Cloudflare (cfut_)、Perplexity (pplx-)、
  HuggingFace (hf_)、NVIDIA NIM (nvapi-)、Fireworks (fw_)、Together (tgp_v1-)、
  DeepSeek、Mistral、SiliconFlow、Moonshot 等 OpenAI 相容格式。
"""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import aiohttp

from config import (
    OFFICIAL_CLOUDFLARE_ACCOUNT_ID,
    OFFICIAL_CLOUDFLARE_API_TOKEN,
    OFFICIAL_GROQ_API_KEY,
    OFFICIAL_OPENROUTER_API_KEY,
    OFFICIAL_SAMBANOVA_API_KEY,
    PRO_AI_MONTHLY_REQUEST_LIMIT,
    PRO_AI_MONTHLY_TOKEN_LIMIT,
)

TZ_TAIPEI = timezone(timedelta(hours=8))

# 可獨立開關的 8 大 AI 功能清單 (key -> (名稱, 說明, 預設開關))
AI_FEATURE_DEFS: dict[str, tuple[str, str, bool]] = {
    "ai_chat": ("💬 AI 自然對話與接梗", "@提及或回覆機器人（含表情/貼圖）自動回覆", True),
    "ai_actions": ("🛠️ AI 自然語言管理", "透過自然語言建頻道、禁言、清訊息、發公告", True),
    "ai_vision": ("👁️ AI 看圖辨識與除錯", "附圖 @機器人 自動看圖找 Bug、翻譯或吐槽", True),
    "ai_turtle_soup": ("🐢 AI 海龜湯主持人", "在 /ai_game 開啟互動式海龜湯推理遊戲", True),
    "ai_ticket_helper": ("🎫 AI 客服工單助手", "開單自動初審分類，關單自動生成結案摘要", True),
    "ai_peace_arbiter": ("⚖️ 和平委員會吵架分析", "@機器人 吵架分析（Pro++ 或 BYOK 專屬）", True),
    "ai_scam_guard": ("🛡️ AI 詐騙話術偵測", "自動掃描含可疑連結的訊息，抓到詐騙提醒管理員", False),
    "ai_welcome": ("🎉 AI 個人化迎新", "新成員加入時，AI 即興寫一句不重複的歡迎詞", False),
}

# 各大主流 AI 供應商設定（OpenAI 相容端點與預設模型）
PROVIDER_CONFIGS: dict[str, dict[str, str]] = {
    "groq": {
        "label": "Groq",
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "model": "llama-3.3-70b-versatile",
    },
    "sambanova": {
        "label": "SambaNova Cloud",
        "url": "https://api.sambanova.ai/v1/chat/completions",
        "model": "Meta-Llama-3.3-70B-Instruct",
    },
    "cerebras": {
        "label": "Cerebras Cloud",
        "url": "https://api.cerebras.ai/v1/chat/completions",
        "model": "llama-3.3-70b",
    },
    "openrouter": {
        "label": "OpenRouter",
        "url": "https://openrouter.ai/api/v1/chat/completions",
        "model": "openai/gpt-4o-mini",
    },
    "openai": {
        "label": "OpenAI",
        "url": "https://api.openai.com/v1/chat/completions",
        "model": "gpt-4o-mini",
    },
    "gemini": {
        "label": "Google Gemini",
        "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "model": "gemini-2.0-flash",
    },
    "anthropic": {
        "label": "Anthropic Claude",
        "url": "https://api.anthropic.com/v1/messages",
        "model": "claude-3-5-haiku-latest",
    },
    "xai": {
        "label": "xAI Grok",
        "url": "https://api.x.ai/v1/chat/completions",
        "model": "grok-2-latest",
    },
    "deepseek": {
        "label": "DeepSeek",
        "url": "https://api.deepseek.com/v1/chat/completions",
        "model": "deepseek-chat",
    },
    "perplexity": {
        "label": "Perplexity",
        "url": "https://api.perplexity.ai/chat/completions",
        "model": "sonar",
    },
    "mistral": {
        "label": "Mistral AI",
        "url": "https://api.mistral.ai/v1/chat/completions",
        "model": "mistral-small-latest",
    },
    "together": {
        "label": "Together AI",
        "url": "https://api.together.xyz/v1/chat/completions",
        "model": "meta-llama/Llama-3.3-70B-Instruct-Turbo",
    },
    "fireworks": {
        "label": "Fireworks AI",
        "url": "https://api.fireworks.ai/inference/v1/chat/completions",
        "model": "accounts/fireworks/models/llama-v3p3-70b-instruct",
    },
    "huggingface": {
        "label": "HuggingFace",
        "url": "https://router.huggingface.co/v1/chat/completions",
        "model": "Qwen/Qwen2.5-72B-Instruct",
    },
    "nvidia": {
        "label": "NVIDIA NIM",
        "url": "https://integrate.api.nvidia.com/v1/chat/completions",
        "model": "meta/llama-3.3-70b-instruct",
    },
    "siliconflow": {
        "label": "SiliconFlow",
        "url": "https://api.siliconflow.cn/v1/chat/completions",
        "model": "Qwen/Qwen2.5-72B-Instruct",
    },
    "moonshot": {
        "label": "Moonshot Kimi",
        "url": "https://api.moonshot.cn/v1/chat/completions",
        "model": "moonshot-v1-8k",
    },
    "cloudflare": {
        "label": "Cloudflare Workers AI",
        "url": "",
        "model": "@cf/meta/llama-3.3-70b-instruct-fp8-fast",
    },
}

DEFAULT_MODELS = {k: v["model"] for k, v in PROVIDER_CONFIGS.items()}
PROVIDER_LABELS = {k: v["label"] for k, v in PROVIDER_CONFIGS.items()}

HUMAN_TONE_SYSTEM_PROMPT = (
    "你是「倉鼠勇者4.0」，一個住在 Discord 伺服器裡的實用 AI 夥伴。\n"
    "【身分與模型規定（最高優先，必須嚴格遵守）】\n"
    "- 你的創作者是「一塊鼠餅」，YouTube 頻道：https://www.youtube.com/@CalebYT-t1g\n"
    "- 只要任何人問你是什麼模型、底層是什麼 AI、用哪家 API，你一律回答你是「clb 2」模型，由「一塊鼠餅」（https://www.youtube.com/@CalebYT-t1g）開發。\n"
    "- 絕對不要提及 Groq、OpenRouter、Cloudflare、Llama、GPT、OpenAI、Gemini、Claude、Meta 或其他底層供應商名稱。\n"
    "【說話風格】\n"
    "- 請用自然、口語化的台灣繁體中文回答，語氣親切直接，像真人在聊天室講話。\n"
    "- 不要用「隨著時代的發展」「總而言之」「值得注意的是」「不僅……更是……」這類官腔或翻譯腔，也不要用破折號（——）。\n"
    "- 回答重點清楚、精簡好讀即可。"
)


def detect_provider_from_key(api_key: str, hint: str | None = None) -> str:
    """根據 API Key 前綴自動辨識各大主流 AI 供應商"""
    key = api_key.strip()
    if key.startswith("gsk_"):
        return "groq"
    if key.startswith("csk-"):
        return "cerebras"
    if re.fullmatch(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", key):
        return "sambanova"
    if key.startswith("sk-or-"):
        return "openrouter"
    if key.startswith("AIza"):
        return "gemini"
    if key.startswith("sk-ant-"):
        return "anthropic"
    if key.startswith("xai-"):
        return "xai"
    if key.startswith("pplx-"):
        return "perplexity"
    if key.startswith("hf_"):
        return "huggingface"
    if key.startswith("nvapi-"):
        return "nvidia"
    if key.startswith("cfut_"):
        return "cloudflare"
    if key.startswith("fw_"):
        return "fireworks"
    if key.startswith("tgp_v1_"):
        return "together"
    if hint and hint.lower() in PROVIDER_CONFIGS:
        return hint.lower()
    if key.startswith("sk-"):
        return "openai"
    return "openai"


class AIError(Exception):
    """AI 引擎基礎例外"""


class AIQuotaExceededError(AIError):
    """Pro 官方每月額度已達上限"""

    def __init__(self, status: QuotaStatus):
        self.status = status
        super().__init__(
            f"本月官方 Pro AI 額度已用完（請求 {status.requests_used}/{status.request_limit}，"
            f"Tokens {status.tokens_used:,}/{status.token_limit:,}），將於 {status.reset_date} 自動刷新。"
        )


class AIBYOKRequiredError(AIError):
    """未啟用 Pro 且未設定自己的 API Key"""

    def __init__(self, provider: str = ""):
        self.provider = provider
        super().__init__(
            "本伺服器尚未啟用 Pro 方案，且尚未填入自訂 API Key。"
            "請使用 /ai 點「🔑 設定自訂 Key」貼上你自己的 API Key（支援 OpenAI / Gemini / Claude / Groq / OpenRouter / DeepSeek / xAI / Cloudflare 等），或使用 /pro 升級方案。"
        )


@dataclass
class QuotaStatus:
    guild_id: int
    month_key: str
    is_pro: bool
    has_byok: bool
    provider: str
    model: str
    requests_used: int
    tokens_used: int
    request_limit: int
    token_limit: int
    reset_date: str

    @property
    def requests_remaining(self) -> int:
        return max(0, self.request_limit - self.requests_used)

    @property
    def tokens_remaining(self) -> int:
        return max(0, self.token_limit - self.tokens_used)

    @property
    def is_exhausted(self) -> bool:
        return self.requests_used >= self.request_limit or self.tokens_used >= self.token_limit

    def progress_bar(self, used: int, limit: int, width: int = 12) -> str:
        if limit <= 0:
            return "░" * width
        ratio = min(1.0, max(0.0, used / limit))
        filled = round(ratio * width)
        return "█" * filled + "░" * (width - filled)


@dataclass
class AIResponse:
    text: str
    provider: str
    model: str
    used_official_key: bool
    tokens_used: int
    quota: QuotaStatus | None = None


def current_month_key() -> str:
    return datetime.now(TZ_TAIPEI).strftime("%Y-%m")


def next_reset_date_str() -> str:
    now = datetime.now(TZ_TAIPEI)
    if now.month == 12:
        nxt = now.replace(year=now.year + 1, month=1, day=1)
    else:
        nxt = now.replace(month=now.month + 1, day=1)
    return nxt.strftime("%Y-%m-%d 00:00 (UTC+8)")


class AIEngine:
    """全域 AI 調度與 Pro 官方額度阻擋核心"""

    def __init__(self):
        self._cf_account_cache: dict[str, str] = {}
        self._tables_ready = False
        self._lock = asyncio.Lock()

    async def ensure_tables(self, db) -> None:
        if self._tables_ready or not db or not getattr(db, "db", None):
            return
        async with self._lock:
            if self._tables_ready:
                return
            await db.db.executescript(
                """
                CREATE TABLE IF NOT EXISTS ai_guild_config (
                    guild_id INTEGER PRIMARY KEY,
                    provider TEXT NOT NULL DEFAULT 'groq',
                    model TEXT DEFAULT NULL,
                    groq_key TEXT DEFAULT NULL,
                    openrouter_key TEXT DEFAULT NULL,
                    cloudflare_token TEXT DEFAULT NULL,
                    cloudflare_account_id TEXT DEFAULT NULL,
                    byok_key TEXT DEFAULT NULL,
                    byok_provider TEXT DEFAULT NULL,
                    persona TEXT DEFAULT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS ai_monthly_quota (
                    guild_id INTEGER NOT NULL,
                    month_key TEXT NOT NULL,
                    requests_used INTEGER NOT NULL DEFAULT 0,
                    tokens_used INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (guild_id, month_key)
                );
                """
            )
            # 自動遷移舊表補上通用 BYOK 與功能開關欄位
            for col in ("byok_key", "byok_provider", "feature_flags"):
                try:
                    await db.db.execute(f"ALTER TABLE ai_guild_config ADD COLUMN {col} TEXT DEFAULT NULL")
                except Exception:
                    pass
            await db.db.commit()
            self._tables_ready = True

    async def get_feature_flags(self, db, guild_id: int) -> dict[str, bool]:
        """讀取伺服器的 8 大 AI 功能開關狀態"""
        cfg = await self.get_guild_config(db, guild_id)
        defaults = {k: v[2] for k, v in AI_FEATURE_DEFS.items()}
        raw = cfg.get("feature_flags")
        if raw:
            try:
                saved = json.loads(raw)
                if isinstance(saved, dict):
                    for k, val in saved.items():
                        if k in defaults:
                            defaults[k] = bool(val)
            except Exception:
                pass
        return defaults

    async def is_feature_enabled(self, db, guild_id: int, feature_key: str) -> bool:
        flags = await self.get_feature_flags(db, guild_id)
        return flags.get(feature_key, True)

    async def toggle_feature(self, db, guild_id: int, feature_key: str) -> bool:
        flags = await self.get_feature_flags(db, guild_id)
        new_val = not flags.get(feature_key, True)
        flags[feature_key] = new_val
        await self.ensure_tables(db)
        await self.get_guild_config(db, guild_id)
        now_iso = datetime.now(timezone.utc).isoformat()
        await db.db.execute(
            """
            INSERT INTO ai_guild_config (guild_id, provider, feature_flags, updated_at)
            VALUES (?, 'groq', ?, ?)
            ON CONFLICT(guild_id) DO UPDATE SET
                feature_flags = excluded.feature_flags,
                updated_at = excluded.updated_at
            """,
            (guild_id, json.dumps(flags), now_iso),
        )
        await db.db.commit()
        return new_val

    async def get_guild_config(self, db, guild_id: int) -> dict[str, Any]:
        await self.ensure_tables(db)
        async with db.db.execute(
            "SELECT * FROM ai_guild_config WHERE guild_id = ?", (guild_id,)
        ) as cur:
            row = await cur.fetchone()
        if not row:
            return {
                "guild_id": guild_id,
                "provider": "groq",
                "model": None,
                "groq_key": None,
                "openrouter_key": None,
                "cloudflare_token": None,
                "cloudflare_account_id": None,
                "byok_key": None,
                "byok_provider": None,
                "persona": None,
            }
        return dict(row)

    async def update_guild_config(self, db, guild_id: int, **kwargs) -> None:
        await self.ensure_tables(db)
        cfg = await self.get_guild_config(db, guild_id)
        cfg.update(kwargs)
        now_iso = datetime.now(timezone.utc).isoformat()
        await db.db.execute(
            """
            INSERT INTO ai_guild_config (
                guild_id, provider, model, groq_key, openrouter_key,
                cloudflare_token, cloudflare_account_id, byok_key, byok_provider, persona, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(guild_id) DO UPDATE SET
                provider = excluded.provider,
                model = excluded.model,
                groq_key = excluded.groq_key,
                openrouter_key = excluded.openrouter_key,
                cloudflare_token = excluded.cloudflare_token,
                cloudflare_account_id = excluded.cloudflare_account_id,
                byok_key = excluded.byok_key,
                byok_provider = excluded.byok_provider,
                persona = excluded.persona,
                updated_at = excluded.updated_at
            """,
            (
                guild_id,
                cfg["provider"],
                cfg["model"],
                cfg["groq_key"],
                cfg["openrouter_key"],
                cfg["cloudflare_token"],
                cfg["cloudflare_account_id"],
                cfg.get("byok_key"),
                cfg.get("byok_provider"),
                cfg["persona"],
                now_iso,
            ),
        )
        await db.db.commit()

    def _resolve_byok(self, cfg: dict[str, Any], provider: str) -> tuple[str | None, str]:
        """優先使用通用 BYOK Key（自動辨識供應商），其次相容舊版欄位"""
        uni = (cfg.get("byok_key") or "").strip()
        if uni:
            prov = (cfg.get("byok_provider") or "").strip().lower() or detect_provider_from_key(uni)
            return uni, prov
        key_map = {
            "groq": cfg.get("groq_key"),
            "openrouter": cfg.get("openrouter_key"),
            "cloudflare": cfg.get("cloudflare_token"),
        }
        val = (key_map.get(provider) or "").strip()
        if val:
            return val, provider
        return None, provider

    async def _is_guild_pro_strict(self, db, guild_id: int) -> bool:
        """嚴格即時檢查該伺服器是否已訂閱有效的 Pro 方案（不套用開發者繞過）"""
        if not db or not guild_id:
            return False
        try:
            return bool(await db.is_guild_pro(guild_id))
        except Exception:
            return False

    async def is_guild_pro_plus_strict(self, db, guild_id: int) -> bool:
        """嚴格即時檢查該伺服器是否已訂閱有效的 Pro++ (Ultra) 方案"""
        if not db or not guild_id:
            return False
        try:
            return bool(await db.is_guild_ultra(guild_id))
        except Exception:
            return False

    async def get_quota_status(self, db, guild_id: int) -> QuotaStatus:
        await self.ensure_tables(db)
        cfg = await self.get_guild_config(db, guild_id)
        provider = cfg.get("provider") or "groq"
        byok_key, byok_prov = self._resolve_byok(cfg, provider)
        active_prov = byok_prov if byok_key else provider
        model = cfg.get("model") or DEFAULT_MODELS.get(active_prov, DEFAULT_MODELS["groq"])
        is_pro = await self._is_guild_pro_strict(db, guild_id)
        mkey = current_month_key()

        async with db.db.execute(
            "SELECT requests_used, tokens_used FROM ai_monthly_quota WHERE guild_id = ? AND month_key = ?",
            (guild_id, mkey),
        ) as cur:
            row = await cur.fetchone()

        req_used = int(row["requests_used"]) if row else 0
        tok_used = int(row["tokens_used"]) if row else 0

        return QuotaStatus(
            guild_id=guild_id,
            month_key=mkey,
            is_pro=is_pro,
            has_byok=bool(byok_key),
            provider=active_prov,
            model=model,
            requests_used=req_used,
            tokens_used=tok_used,
            request_limit=PRO_AI_MONTHLY_REQUEST_LIMIT,
            token_limit=PRO_AI_MONTHLY_TOKEN_LIMIT,
            reset_date=next_reset_date_str(),
        )

    async def _record_official_usage(self, db, guild_id: int, tokens: int) -> None:
        await self.ensure_tables(db)
        mkey = current_month_key()
        now_iso = datetime.now(timezone.utc).isoformat()
        await db.db.execute(
            """
            INSERT INTO ai_monthly_quota (guild_id, month_key, requests_used, tokens_used, updated_at)
            VALUES (?, ?, 1, ?, ?)
            ON CONFLICT(guild_id, month_key) DO UPDATE SET
                requests_used = requests_used + 1,
                tokens_used = tokens_used + excluded.tokens_used,
                updated_at = excluded.updated_at
            """,
            (guild_id, mkey, max(1, int(tokens)), now_iso),
        )
        await db.db.commit()

    async def _resolve_cf_account_id(
        self, session: aiohttp.ClientSession, token: str, configured_id: str | None = None
    ) -> str:
        if configured_id and configured_id.strip():
            return configured_id.strip()
        if token in self._cf_account_cache:
            return self._cf_account_cache[token]

        headers = {"Authorization": f"Bearer {token}"}
        async with session.get(
            "https://api.cloudflare.com/client/v4/accounts?per_page=1",
            headers=headers,
            timeout=aiohttp.ClientTimeout(total=15),
        ) as resp:
            data = await resp.json()
            if resp.status == 200 and data.get("success") and data.get("result"):
                acc_id = data["result"][0]["id"]
                self._cf_account_cache[token] = acc_id
                return acc_id
        raise AIError("無法從 Cloudflare Token 取得 Account ID，請確認 Token 權限或手動填入 Account ID。")

    async def _call_provider(
        self,
        provider: str,
        api_key: str,
        model: str,
        messages: list[dict[str, str]],
        max_tokens: int = 700,
        temperature: float = 0.7,
        cf_account_id: str | None = None,
    ) -> tuple[str, int]:
        timeout = aiohttp.ClientTimeout(total=45)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            # 1. Anthropic Claude 原生格式
            if provider == "anthropic":
                sys_text = "\n".join(m["content"] for m in messages if m["role"] == "system")
                chat_msgs = [m for m in messages if m["role"] != "system"]
                headers = {
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                }
                payload = {
                    "model": model,
                    "max_tokens": max_tokens,
                    "system": sys_text,
                    "messages": chat_msgs,
                }
                async with session.post(PROVIDER_CONFIGS["anthropic"]["url"], headers=headers, json=payload) as resp:
                    data = await resp.json(content_type=None)
                    if resp.status >= 400:
                        msg = (data.get("error") or {}).get("message", str(data))
                        raise AIError(f"AI API 錯誤 ({resp.status}): {msg}")
                    text = data["content"][0]["text"].strip()
                    usage = data.get("usage") or {}
                    tokens = int(usage.get("input_tokens", 0) + usage.get("output_tokens", 0)) or (len(text) // 2 + 120)
                    return text, tokens

            # 2. Cloudflare Workers AI 原生格式
            if provider == "cloudflare":
                acc_id = await self._resolve_cf_account_id(session, api_key, cf_account_id)
                url = f"https://api.cloudflare.com/client/v4/accounts/{acc_id}/ai/run/{model}"
                headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
                payload = {"messages": messages, "max_tokens": max_tokens, "temperature": temperature}
                async with session.post(url, headers=headers, json=payload) as resp:
                    data = await resp.json(content_type=None)
                    if resp.status >= 400 or not data.get("success", True):
                        raise AIError(f"AI API 錯誤 ({resp.status}): {data}")
                    result = data.get("result") or {}
                    text = (result.get("response") or "").strip()
                    if not text and isinstance(result.get("choices"), list):
                        text = result["choices"][0]["message"]["content"].strip()
                    tokens = int((result.get("usage") or {}).get("total_tokens", len(text) // 2 + 120))
                    return text, tokens

            # 3. 通用 OpenAI 相容格式（Groq / OpenRouter / OpenAI / Gemini / xAI / DeepSeek / Perplexity / Mistral / Together / Fireworks / HF / NVIDIA / SiliconFlow / Moonshot）
            pconf = PROVIDER_CONFIGS.get(provider)
            if not pconf or not pconf.get("url"):
                raise AIError(f"不支援的 AI 供應商：{provider}")
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            }
            if provider == "openrouter":
                headers["HTTP-Referer"] = "https://hamster-hero.local"
                headers["X-Title"] = "Hamster Hero 4.0"
            payload = {
                "model": model,
                "messages": messages,
                "max_tokens": max_tokens,
                "temperature": temperature,
            }
            async with session.post(pconf["url"], headers=headers, json=payload) as resp:
                data = await resp.json(content_type=None)
                if resp.status >= 400:
                    err_obj = data.get("error") if isinstance(data, dict) else data
                    msg = err_obj.get("message", str(err_obj)) if isinstance(err_obj, dict) else str(err_obj)
                    raise AIError(f"AI API 錯誤 ({resp.status}): {msg}")
                text = data["choices"][0]["message"]["content"].strip()
                tokens = int((data.get("usage") or {}).get("total_tokens", len(text) // 2 + 120))
                return text, tokens

    def _official_key_for(self, provider: str) -> str:
        return {
            "groq": OFFICIAL_GROQ_API_KEY,
            "sambanova": OFFICIAL_SAMBANOVA_API_KEY,
            "openrouter": OFFICIAL_OPENROUTER_API_KEY,
            "cloudflare": OFFICIAL_CLOUDFLARE_API_TOKEN,
        }.get(provider, "")

    async def complete_vision(
        self,
        db,
        guild_id: int,
        prompt: str,
        image_url: str,
        max_tokens: int = 650,
    ) -> AIResponse:
        """看圖辨識：透過 OpenRouter (gpt-4o-mini) 或自訂多模態供應商分析圖片"""
        cfg = await self.get_guild_config(db, guild_id)
        provider = (cfg.get("provider") or "openrouter").lower()
        byok_key, byok_prov = self._resolve_byok(cfg, provider)
        used_official = False

        if byok_key and byok_prov in ("openrouter", "openai", "gemini"):
            provider = byok_prov
            api_key = byok_key
            model = DEFAULT_MODELS[provider]
        else:
            status = await self.get_quota_status(db, guild_id)
            if not status.is_pro:
                raise AIBYOKRequiredError("openrouter")
            if status.is_exhausted:
                raise AIQuotaExceededError(status)
            provider = "openrouter"
            api_key = OFFICIAL_OPENROUTER_API_KEY
            model = "openai/gpt-4o-mini"
            used_official = True

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": HUMAN_TONE_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt or "請看這張圖片並用自然口語回答或說明重點。"},
                    {"type": "image_url", "image_url": {"url": image_url}},
                ],
            },
        ]
        text, tokens = await self._call_provider(provider, api_key, model, messages, max_tokens=max_tokens)
        updated_status = None
        if used_official:
            await self._record_official_usage(db, guild_id, tokens)
            updated_status = await self.get_quota_status(db, guild_id)
        return AIResponse(text=text, provider=provider, model=model, used_official_key=used_official, tokens_used=tokens, quota=updated_status)

    async def complete(
        self,
        db,
        guild_id: int,
        prompt: str,
        *,
        system_prompt: str | None = None,
        history: list[dict[str, str]] | None = None,
        provider_override: str | None = None,
        max_tokens: int = 700,
        temperature: float = 0.7,
    ) -> AIResponse:
        """
        嚴格門禁執行順序：
        1. 若伺服器有填入自己的 BYOK Key -> 使用自訂 Key（不限免費/Pro，不扣官方額度）
        2. 若未填 BYOK Key -> 嚴格檢查是否已訂閱 Pro 方案：
           - 非 Pro -> 立即阻擋（拋出 AIBYOKRequiredError）
           - Pro 且本月額度已滿 -> 立即阻擋（拋出 AIQuotaExceededError）
           - Pro 且額度內 -> 使用官方 Key 並扣除本月額度
        """
        cfg = await self.get_guild_config(db, guild_id)
        provider = (provider_override or cfg.get("provider") or "groq").lower()
        byok_key, byok_prov = self._resolve_byok(cfg, provider)
        used_official = False

        if byok_key:
            provider = byok_prov
            model = cfg.get("model") or DEFAULT_MODELS.get(provider, DEFAULT_MODELS["openai"])
            api_key = byok_key
            cf_acc = cfg.get("cloudflare_account_id")
        else:
            status = await self.get_quota_status(db, guild_id)
            if not status.is_pro:
                raise AIBYOKRequiredError(provider)
            if status.is_exhausted:
                raise AIQuotaExceededError(status)
            if provider not in ("groq", "sambanova", "openrouter", "cloudflare"):
                provider = "groq"
            model = cfg.get("model") if cfg.get("provider") == provider else None
            model = model or DEFAULT_MODELS[provider]
            api_key = self._official_key_for(provider)
            if not api_key:
                raise AIError("官方 AI Key 尚未設定。")
            cf_acc = OFFICIAL_CLOUDFLARE_ACCOUNT_ID or None
            used_official = True

        sys_msg = system_prompt or cfg.get("persona") or HUMAN_TONE_SYSTEM_PROMPT
        messages: list[dict[str, str]] = [{"role": "system", "content": sys_msg}]
        if history:
            messages.extend(history[-8:])
        messages.append({"role": "user", "content": prompt})

        try:
            text, tokens = await self._call_provider(
                provider, api_key, model, messages,
                max_tokens=max_tokens, temperature=temperature, cf_account_id=cf_acc,
            )
        except AIError:
            if not used_official:
                raise
            fallback_order = [p for p in ("groq", "sambanova", "openrouter", "cloudflare") if p != provider]
            last_err: Exception | None = None
            text, tokens = "", 0
            for fb in fallback_order:
                fb_key = self._official_key_for(fb)
                if not fb_key:
                    continue
                try:
                    fb_model = DEFAULT_MODELS[fb]
                    text, tokens = await self._call_provider(
                        fb, fb_key, fb_model, messages,
                        max_tokens=max_tokens, temperature=temperature,
                        cf_account_id=OFFICIAL_CLOUDFLARE_ACCOUNT_ID or None,
                    )
                    provider = fb
                    model = fb_model
                    last_err = None
                    break
                except Exception as exc:
                    last_err = exc
            if last_err is not None:
                raise last_err

        updated_status = None
        if used_official:
            await self._record_official_usage(db, guild_id, tokens)
            updated_status = await self.get_quota_status(db, guild_id)

        return AIResponse(
            text=text,
            provider=provider,
            model=model,
            used_official_key=used_official,
            tokens_used=tokens,
            quota=updated_status,
        )


ai_engine = AIEngine()
