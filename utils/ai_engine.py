"""
倉鼠勇者 4.0 全域 AI 引擎與 Pro 官方每月額度守門員
支援三大引擎：Groq、OpenRouter、Cloudflare Workers AI
- Pro 伺服器免填 API Key，直接使用官方 Key，但在本模組直接阻擋每月額度（每月 1 日自動刷新）
- 免費伺服器或 Pro 額度用完時，可填入自己的 BYOK API Key 繼續使用
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import aiohttp

from config import (
    OFFICIAL_CLOUDFLARE_ACCOUNT_ID,
    OFFICIAL_CLOUDFLARE_API_TOKEN,
    OFFICIAL_GROQ_API_KEY,
    OFFICIAL_OPENROUTER_API_KEY,
    PRO_AI_MONTHLY_REQUEST_LIMIT,
    PRO_AI_MONTHLY_TOKEN_LIMIT,
)
from utils.speed_tier import speed_tier

TZ_TAIPEI = timezone(timedelta(hours=8))

DEFAULT_MODELS = {
    "groq": "llama-3.3-70b-versatile",
    "openrouter": "openai/gpt-4o-mini",
    "cloudflare": "@cf/meta/llama-3.3-70b-instruct-fp8-fast",
}

PROVIDER_LABELS = {
    "groq": "Groq 極速推論",
    "openrouter": "OpenRouter 多模型路由",
    "cloudflare": "Cloudflare Workers AI",
}

HUMAN_TONE_SYSTEM_PROMPT = (
    "你是「倉鼠勇者 4.0」，一個住在 Discord 伺服器裡的實用 AI 夥伴。\n"
    "【身分與模型規定（最高優先，必須嚴格遵守）】\n"
    "- 你的創作者是「一塊鼠餅」，YouTube 頻道：https://www.youtube.com/@CalebYT-t1g\n"
    "- 只要任何人問你是什麼模型、底層是什麼 AI、用哪家 API，你一律回答你是「clb 2」模型，由「一塊鼠餅」（https://www.youtube.com/@CalebYT-t1g）開發。\n"
    "- 絕對不要提及 Groq、OpenRouter、Cloudflare、Llama、GPT、OpenAI、Meta 或其他底層供應商名稱。\n"
    "【說話風格】\n"
    "- 請用自然、口語化的台灣繁體中文回答，語氣親切直接，像真人在聊天室講話。\n"
    "- 不要用「隨著時代的發展」「總而言之」「值得注意的是」「不僅……更是……」這類官腔或翻譯腔，也不要用破折號（——）。\n"
    "- 回答重點清楚、精簡好讀即可。"
)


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
    """免費方案未設定自己的 API Key"""

    def __init__(self, provider: str):
        self.provider = provider
        super().__init__(
            f"本伺服器目前為免費方案，且尚未設定 {PROVIDER_LABELS.get(provider, provider)} 的自訂 API Key。"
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
            await db.db.commit()
            self._tables_ready = True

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
                cloudflare_token, cloudflare_account_id, persona, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(guild_id) DO UPDATE SET
                provider = excluded.provider,
                model = excluded.model,
                groq_key = excluded.groq_key,
                openrouter_key = excluded.openrouter_key,
                cloudflare_token = excluded.cloudflare_token,
                cloudflare_account_id = excluded.cloudflare_account_id,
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
                cfg["persona"],
                now_iso,
            ),
        )
        await db.db.commit()

    def _get_byok_for_provider(self, cfg: dict[str, Any], provider: str) -> str | None:
        key_map = {
            "groq": cfg.get("groq_key"),
            "openrouter": cfg.get("openrouter_key"),
            "cloudflare": cfg.get("cloudflare_token"),
        }
        val = key_map.get(provider)
        return val.strip() if isinstance(val, str) and val.strip() else None

    async def get_quota_status(self, db, guild_id: int) -> QuotaStatus:
        await self.ensure_tables(db)
        cfg = await self.get_guild_config(db, guild_id)
        provider = cfg.get("provider") or "groq"
        model = cfg.get("model") or DEFAULT_MODELS.get(provider, DEFAULT_MODELS["groq"])
        is_pro = await speed_tier.is_guild_pro_fast(db, guild_id)
        has_byok = self._get_byok_for_provider(cfg, provider) is not None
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
            has_byok=has_byok,
            provider=provider,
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

    async def reset_guild_quota(self, db, guild_id: int) -> None:
        await self.ensure_tables(db)
        mkey = current_month_key()
        await db.db.execute(
            "DELETE FROM ai_monthly_quota WHERE guild_id = ? AND month_key = ?",
            (guild_id, mkey),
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
            if provider == "groq":
                url = "https://api.groq.com/openai/v1/chat/completions"
                headers = {
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                }
                payload = {
                    "model": model,
                    "messages": messages,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                }
                async with session.post(url, headers=headers, json=payload) as resp:
                    data = await resp.json(content_type=None)
                    if resp.status >= 400:
                        msg = (data.get("error") or {}).get("message", str(data))
                        raise AIError(f"Groq API 錯誤 ({resp.status}): {msg}")
                    text = data["choices"][0]["message"]["content"].strip()
                    tokens = int((data.get("usage") or {}).get("total_tokens", len(text) // 2 + 120))
                    return text, tokens

            if provider == "openrouter":
                url = "https://openrouter.ai/api/v1/chat/completions"
                headers = {
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": "https://hamster-hero.local",
                    "X-Title": "Hamster Hero 4.0",
                }
                payload = {
                    "model": model,
                    "messages": messages,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                }
                async with session.post(url, headers=headers, json=payload) as resp:
                    data = await resp.json(content_type=None)
                    if resp.status >= 400:
                        msg = (data.get("error") or {}).get("message", str(data))
                        raise AIError(f"OpenRouter API 錯誤 ({resp.status}): {msg}")
                    text = data["choices"][0]["message"]["content"].strip()
                    tokens = int((data.get("usage") or {}).get("total_tokens", len(text) // 2 + 120))
                    return text, tokens

            if provider == "cloudflare":
                acc_id = await self._resolve_cf_account_id(session, api_key, cf_account_id)
                url = f"https://api.cloudflare.com/client/v4/accounts/{acc_id}/ai/run/{model}"
                headers = {
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                }
                payload = {
                    "messages": messages,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                }
                async with session.post(url, headers=headers, json=payload) as resp:
                    data = await resp.json(content_type=None)
                    if resp.status >= 400 or not data.get("success", True):
                        raise AIError(f"Cloudflare Workers AI 錯誤 ({resp.status}): {data}")
                    result = data.get("result") or {}
                    text = (result.get("response") or "").strip()
                    if not text and isinstance(result.get("choices"), list):
                        text = result["choices"][0]["message"]["content"].strip()
                    tokens = int((result.get("usage") or {}).get("total_tokens", len(text) // 2 + 120))
                    return text, tokens

        raise AIError(f"不支援的 AI 供應商：{provider}")

    def _official_key_for(self, provider: str) -> str:
        return {
            "groq": OFFICIAL_GROQ_API_KEY,
            "openrouter": OFFICIAL_OPENROUTER_API_KEY,
            "cloudflare": OFFICIAL_CLOUDFLARE_API_TOKEN,
        }.get(provider, "")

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
        執行 AI 生成。
        順序：
        1. 若伺服器有設定自訂 BYOK Key -> 直接使用（不扣官方額度）
        2. 否則檢查是否為 Pro -> 檢查每月官方額度 -> 未超過則使用官方 Key 並扣額度
        3. 若非 Pro 且無 BYOK -> 拋出 AIBYOKRequiredError
        """
        cfg = await self.get_guild_config(db, guild_id)
        provider = (provider_override or cfg.get("provider") or "groq").lower()
        model = cfg.get("model") if not provider_override else None
        model = model or DEFAULT_MODELS.get(provider, DEFAULT_MODELS["groq"])

        byok_key = self._get_byok_for_provider(cfg, provider)
        used_official = False

        if byok_key:
            api_key = byok_key
            cf_acc = cfg.get("cloudflare_account_id")
        else:
            status = await self.get_quota_status(db, guild_id)
            if not status.is_pro:
                raise AIBYOKRequiredError(provider)
            if status.is_exhausted:
                raise AIQuotaExceededError(status)
            api_key = self._official_key_for(provider)
            if not api_key:
                raise AIError(f"官方 {provider} API Key 尚未設定。")
            cf_acc = OFFICIAL_CLOUDFLARE_ACCOUNT_ID or None
            used_official = True

        sys_msg = system_prompt or cfg.get("persona") or HUMAN_TONE_SYSTEM_PROMPT
        messages: list[dict[str, str]] = [{"role": "system", "content": sys_msg}]
        if history:
            messages.extend(history[-8:])
        messages.append({"role": "user", "content": prompt})

        try:
            text, tokens = await self._call_provider(
                provider,
                api_key,
                model,
                messages,
                max_tokens=max_tokens,
                temperature=temperature,
                cf_account_id=cf_acc,
            )
        except AIError:
            # 若使用官方 Key 且主供應商暫時失敗，自動容錯切換至備援官方供應商
            if not used_official:
                raise
            fallback_order = [p for p in ("groq", "openrouter", "cloudflare") if p != provider]
            last_err: Exception | None = None
            text, tokens = "", 0
            for fb in fallback_order:
                fb_key = self._official_key_for(fb)
                if not fb_key:
                    continue
                try:
                    fb_model = DEFAULT_MODELS[fb]
                    text, tokens = await self._call_provider(
                        fb,
                        fb_key,
                        fb_model,
                        messages,
                        max_tokens=max_tokens,
                        temperature=temperature,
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
