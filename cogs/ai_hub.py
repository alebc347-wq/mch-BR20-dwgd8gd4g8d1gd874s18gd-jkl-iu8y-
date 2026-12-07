"""
倉鼠勇者4.0 — 全域 AI 中控、AI 管理助手、AI 遊戲中心與 AI 工具箱
每個功能皆附帶互動選單、按鈕與彈窗 UI，並全面受 Pro 官方每月額度守門員控管。
"""

from __future__ import annotations

import json
import re
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from config import BOT_VERSION, Colors, WEB_BASE_URL
from utils.ai_actions import handle_ai_with_actions
from utils.ai_engine import (
    AI_FEATURE_DEFS,
    AIBYOKRequiredError,
    AIError,
    AIQuotaExceededError,
    DEFAULT_MODELS,
    PROVIDER_CONFIGS,
    PROVIDER_LABELS,
    QuotaStatus,
    ai_engine,
    detect_provider_from_key,
)


NEUTRAL_ARBITER_PROMPT = """你是「倉鼠勇者4.0 — 和平委員會自動調解員 (Neutral Arbiter Pro)」。
請嚴格遵守以下中立調解框架，使用繁體中文（台灣）直接輸出分析，不要有任何討好或寒暄開場白：
1. 不討好提問者、零廢話直述：把提問者視為單方視角，直接進入結構化分析。
2. 雙向最強論證 (Equal Steel-Manning)：先公平呈現 A 方與 B 方各自最合理的立場，再指出雙方盲點。
3. 事實與推論分離：明確區分「客觀事實（對話紀錄中可直接觀察到的內容）」與「待釐清或主觀解讀」。
4. 去情緒化詞彙：不使用「無理取鬧」「惡意」「明顯錯誤」等道德評斷字眼，改用客觀描述。
5. 不強行選邊站：除非有明確書面規則，否則不宣告誰贏誰輸，並標註缺少的脈絡。
6. 結尾必須包含標題「### 給雙方的具體降溫建議」，分別列出「給 A 方（或提問方）的建議」、「給 B 方（或對方）的建議」與「共同止損方向」。"""


def build_quota_embed(guild_name: str, status: QuotaStatus) -> discord.Embed:
    """建立 4.0 AI 總控與額度儀表板卡片"""
    if status.has_byok:
        mode_text = "🔑 自訂 API Key (BYOK，不消耗官方額度)"
        color = Colors.SUCCESS
    elif status.is_pro:
        mode_text = "⚡ Pro 官方 API Key（免填 Key，每月自動刷新額度）"
        color = Colors.ERROR if status.is_exhausted else Colors.PRO
    else:
        mode_text = "🔒 免費方案（請點下方按鈕填入自己的 API Key，或升級 Pro）"
        color = Colors.PRIMARY

    req_bar = status.progress_bar(status.requests_used, status.request_limit)
    tok_bar = status.progress_bar(status.tokens_used, status.token_limit)

    embed = discord.Embed(
        title=f"🐹 倉鼠勇者 {BOT_VERSION} — AI 全域中控台",
        description=f"伺服器：**{guild_name}**\n目前模式：{mode_text}",
        color=color,
    )
    embed.add_field(
        name="🤖 目前 AI 引擎與模型",
        value=f"引擎：**{PROVIDER_LABELS.get(status.provider, status.provider)}**\n模型：`{status.model}`",
        inline=False,
    )
    embed.add_field(
        name=f"📊 Pro 官方本月額度（{status.month_key}）",
        value=(
            f"請求次數：`{req_bar}` **{status.requests_used} / {status.request_limit}** 次\n"
            f"Token 量：`{tok_bar}` **{status.tokens_used:,} / {status.token_limit:,}**\n"
            f"下次刷新：`{status.reset_date}`"
        ),
        inline=False,
    )
    embed.set_footer(text=f"倉鼠勇者 {BOT_VERSION} • Groq / OpenRouter / Cloudflare Workers AI")
    return embed


def build_ai_error_embed(err: Exception) -> discord.Embed:
    """將額度不足、未填 Key 或 API 錯誤轉為清楚的提示卡片"""
    if isinstance(err, AIQuotaExceededError):
        st = err.status
        embed = discord.Embed(
            title="🚫 本月 Pro 官方 AI 額度已達上限",
            description=(
                f"本伺服器本月（`{st.month_key}`）官方額度已用完，已自動阻擋後續官方 Key 請求。\n\n"
                f"• 請求次數：**{st.requests_used} / {st.request_limit}**\n"
                f"• Token 用量：**{st.tokens_used:,} / {st.token_limit:,}**\n"
                f"• 自動刷新時間：`{st.reset_date}`\n\n"
                "想立刻繼續使用？點 `/ai` 裡的「🔑 設定自訂 Key」填入自己的 Groq / OpenRouter / Cloudflare Key 即可。"
            ),
            color=Colors.ERROR,
        )
        return embed

    if isinstance(err, AIBYOKRequiredError):
        return discord.Embed(
            title="🔑 需要 Pro 方案或自訂 API Key",
            description=(
                "本伺服器目前為免費方案，無法使用官方 API Key。\n"
                "你有兩種方式啟用 AI：\n"
                "1. 使用 `/ai` 點「🔑 設定自訂 Key」填入自己的 Groq / OpenRouter / Cloudflare Key。\n"
                "2. 使用 `/pro` 升級 Pro 方案，免填 Key 直接享每月官方額度。"
            ),
            color=Colors.WARNING,
        )

    return discord.Embed(
        title="⚠️ AI 執行時發生問題",
        description=f"原因：`{err}`",
        color=Colors.ERROR,
    )


# ─── Modals ────────────────────────────────────────────────────

class AIAskModal(discord.ui.Modal, title="💬 向倉鼠勇者4.0 AI 提問"):
    question = discord.ui.TextInput(
        label="想問什麼？",
        placeholder="輸入問題、想法，或任何需要 AI 幫忙的事...",
        style=discord.TextStyle.paragraph,
        required=True,
        max_length=1500,
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer()
        try:
            res = await ai_engine.complete(
                interaction.client.db,
                interaction.guild_id,
                self.question.value,
            )
            embed = discord.Embed(
                title="🐹 倉鼠勇者 AI 回覆",
                description=res.text[:4000],
                color=Colors.PRO if res.used_official_key else Colors.SUCCESS,
            )
            footer = f"{PROVIDER_LABELS.get(res.provider, res.provider)} • {res.model}"
            if res.quota:
                footer += f" • 本月剩餘 {res.quota.requests_remaining}/{res.quota.request_limit} 次"
            embed.set_footer(text=footer)
            await interaction.followup.send(embed=embed)
        except Exception as err:
            await interaction.followup.send(embed=build_ai_error_embed(err), ephemeral=True)


class BYOKConfigModal(discord.ui.Modal, title="🔑 設定伺服器自訂 API Key (自動辨識)"):
    api_key = discord.ui.TextInput(
        label="貼上任意主流 AI API Key（留空代表清除）",
        placeholder="支援 OpenAI / Gemini / Claude / Groq / OpenRouter / xAI / DeepSeek / Cloudflare 等",
        required=False,
        max_length=250,
    )
    provider = discord.ui.TextInput(
        label="指定供應商（可留空，系統會自動從 Key 格式辨識）",
        placeholder="可留空；若用 DeepSeek/Mistral/Moonshot/SiliconFlow 再手動填",
        required=False,
        max_length=30,
    )
    model_name = discord.ui.TextInput(
        label="自訂模型名稱（可留空使用該供應商預設）",
        placeholder="例如 gpt-4o-mini / gemini-2.0-flash / deepseek-chat",
        required=False,
        max_length=120,
    )
    cf_account = discord.ui.TextInput(
        label="Cloudflare Account ID（僅 Cloudflare 需要，可留空）",
        placeholder="留空時系統會自動查詢",
        required=False,
        max_length=80,
    )

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.manage_guild:
            return await interaction.response.send_message(
                "❌ 需要「管理伺服器」權限才能修改 AI Key 設定。", ephemeral=True
            )

        key_val = self.api_key.value.strip() or None
        hint = self.provider.value.strip().lower() or None
        model_val = self.model_name.value.strip() or None

        if key_val:
            detected = detect_provider_from_key(key_val, hint=hint)
            if hint and hint in PROVIDER_CONFIGS:
                detected = hint
            updates = {
                "provider": detected,
                "byok_key": key_val,
                "byok_provider": detected,
                "model": model_val or DEFAULT_MODELS.get(detected),
            }
            if self.cf_account.value.strip():
                updates["cloudflare_account_id"] = self.cf_account.value.strip()
            note = f"✅ 已自動辨識為 **{PROVIDER_LABELS.get(detected, detected)}** 並儲存自訂 Key。"
        else:
            updates = {
                "byok_key": None,
                "byok_provider": None,
                "groq_key": None,
                "openrouter_key": None,
                "cloudflare_token": None,
                "model": model_val,
            }
            note = "✅ 已清除自訂 API Key（未訂閱 Pro 時將無法呼叫官方 AI）。"

        await ai_engine.update_guild_config(interaction.client.db, interaction.guild_id, **updates)
        status = await ai_engine.get_quota_status(interaction.client.db, interaction.guild_id)
        await interaction.response.send_message(
            content=note,
            embed=build_quota_embed(interaction.guild.name, status),
            ephemeral=True,
        )


class AIToolInputModal(discord.ui.Modal):
    def __init__(self, mode: str, title: str, label: str, placeholder: str):
        super().__init__(title=title)
        self.mode = mode
        self.text_input = discord.ui.TextInput(
            label=label,
            placeholder=placeholder,
            style=discord.TextStyle.paragraph,
            required=True,
            max_length=1800,
        )
        self.add_item(self.text_input)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer()
        prompts = {
            "translate": (
                "請將以下內容翻譯成自然流暢的台灣繁體中文（如果原本就是中文，請改成更自然口語、無 AI 味的版本）：\n\n"
                f"{self.text_input.value}"
            ),
            "code": (
                "請用清楚好懂的台灣繁體中文解釋這段程式碼在做什麼，並指出可能的 Bug 或改進方式：\n\n"
                f"{self.text_input.value}"
            ),
            "announce": (
                "請幫我把以下主題寫成一則適合發在 Discord 伺服器的公告或活動文案，語氣活潑自然、重點條理清楚、不要有官腔：\n\n"
                f"{self.text_input.value}"
            ),
            "mod_reason": (
                "請幫管理員把以下違規狀況整理成一段理性、明確、有禮貌但不失原則的 Discord 處分通知或勸導訊息：\n\n"
                f"{self.text_input.value}"
            ),
        }
        titles = {
            "translate": "🌐 AI 自然翻譯 / 去 AI 味潤飾",
            "code": "💻 AI 程式碼解析與除錯",
            "announce": "📢 AI 活動公告文案",
            "mod_reason": "🛡️ AI 管理處分 / 勸導文案",
        }
        try:
            res = await ai_engine.complete(
                interaction.client.db,
                interaction.guild_id,
                prompts[self.mode],
                max_tokens=850,
            )
            embed = discord.Embed(
                title=titles[self.mode],
                description=res.text[:4000],
                color=Colors.PRIMARY,
            )
            if res.quota:
                embed.set_footer(
                    text=f"本月 Pro 官方額度剩餘：{res.quota.requests_remaining}/{res.quota.request_limit} 次"
                )
            await interaction.followup.send(embed=embed)
        except Exception as err:
            await interaction.followup.send(embed=build_ai_error_embed(err), ephemeral=True)


class QuickPurgeModal(discord.ui.Modal, title="🧹 快速清理頻道訊息"):
    amount = discord.ui.TextInput(
        label="要刪除的訊息數量（1 ~ 50）",
        placeholder="例如 10",
        required=True,
        max_length=3,
    )

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.manage_messages:
            return await interaction.response.send_message("❌ 需要「管理訊息」權限。", ephemeral=True)
        try:
            cnt = int(self.amount.value.strip())
            if not (1 <= cnt <= 50):
                raise ValueError
        except ValueError:
            return await interaction.response.send_message("❌ 請輸入 1 到 50 之間的整數。", ephemeral=True)

        await interaction.response.defer(ephemeral=True)
        deleted = await interaction.channel.purge(limit=cnt)
        await interaction.followup.send(f"🧹 已清理 **{len(deleted)}** 則訊息。", ephemeral=True)


# ─── AI 互動遊戲 Views ──────────────────────────────────────────

class AIRPGView(discord.ui.View):
    """AI 倉鼠地下城文字冒險：點按鈕直接推進下一回合"""

    def __init__(self, owner_id: int, history: list[dict[str, str]], turn: int = 1):
        super().__init__(timeout=300)
        self.owner_id = owner_id
        self.history = history
        self.turn = turn

    async def _advance(self, interaction: discord.Interaction, action_text: str):
        if interaction.user.id != self.owner_id:
            return await interaction.response.send_message("這場冒險是別人的，請用 `/ai_game` 開自己的新局！", ephemeral=True)
        await interaction.response.defer()
        self.history.append({"role": "user", "content": f"我選擇：{action_text}"})
        try:
            res = await ai_engine.complete(
                interaction.client.db,
                interaction.guild_id,
                f"玩家在第 {self.turn} 回合選擇了「{action_text}」。"
                "請用生動有趣的台灣口語描述結果（120 字以內），並列出接下來 3 個簡短行動選項（A、B、C）。",
                history=self.history,
                max_tokens=450,
            )
            self.history.append({"role": "assistant", "content": res.text})
            self.turn += 1
            embed = discord.Embed(
                title=f"🏰 AI 倉鼠地下城 — 第 {self.turn} 回合",
                description=res.text[:4000],
                color=Colors.GAME,
            )
            embed.set_footer(text="點下方按鈕決定下一步行動")
            await interaction.edit_original_response(embed=embed, view=self)
        except Exception as err:
            await interaction.followup.send(embed=build_ai_error_embed(err), ephemeral=True)

    @discord.ui.button(label="A 勇敢前進", style=discord.ButtonStyle.primary)
    async def opt_a(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._advance(interaction, "選項 A")

    @discord.ui.button(label="B 謹慎調查", style=discord.ButtonStyle.secondary)
    async def opt_b(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._advance(interaction, "選項 B")

    @discord.ui.button(label="C 創意奇襲", style=discord.ButtonStyle.success)
    async def opt_c(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._advance(interaction, "選項 C")

    @discord.ui.button(label="結束冒險", style=discord.ButtonStyle.danger)
    async def stop_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.owner_id:
            return await interaction.response.send_message("只有開局者可以結束這場冒險。", ephemeral=True)
        self.stop()
        await interaction.response.edit_message(content="🏁 冒險已結束，歡迎隨時再來挑戰！", view=None)


class AIQuizView(discord.ui.View):
    """AI 四選一趣味問答互動按鈕"""

    def __init__(self, answer_letter: str, explanation: str):
        super().__init__(timeout=120)
        self.answer_letter = answer_letter.upper()
        self.explanation = explanation

    async def _check(self, interaction: discord.Interaction, pick: str):
        is_right = pick == self.answer_letter
        msg = (
            f"🎉 {interaction.user.mention} 答對了！正確答案就是 **{self.answer_letter}**。\n"
            f"💡 解析：{self.explanation}"
            if is_right
            else f"❌ {interaction.user.mention} 選了 **{pick}**，可惜不對！正確答案是 **{self.answer_letter}**。\n"
            f"💡 解析：{self.explanation}"
        )
        for child in self.children:
            child.disabled = True
        await interaction.response.edit_message(view=self)
        await interaction.followup.send(msg)

    @discord.ui.button(label="A", style=discord.ButtonStyle.primary)
    async def btn_a(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._check(interaction, "A")

    @discord.ui.button(label="B", style=discord.ButtonStyle.primary)
    async def btn_b(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._check(interaction, "B")

    @discord.ui.button(label="C", style=discord.ButtonStyle.primary)
    async def btn_c(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._check(interaction, "C")

    @discord.ui.button(label="D", style=discord.ButtonStyle.primary)
    async def btn_d(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._check(interaction, "D")


# ─── 主控選單 Views ─────────────────────────────────────────────

class ProviderSelect(discord.ui.Select):
    def __init__(self, current_provider: str):
        options = [
            discord.SelectOption(
                label="Groq 極速推論",
                value="groq",
                description="預設 llama-3.3-70b-versatile，回應速度最快",
                emoji="⚡",
                default=(current_provider == "groq"),
            ),
            discord.SelectOption(
                label="SambaNova Cloud 超高速晶片",
                value="sambanova",
                description="預設 Meta-Llama-3.3-70B-Instruct，超快且穩定",
                emoji="🚀",
                default=(current_provider == "sambanova"),
            ),
            discord.SelectOption(
                label="OpenRouter 多模型路由",
                value="openrouter",
                description="預設 openai/gpt-4o-mini，彈性切換主流模型",
                emoji="🌐",
                default=(current_provider == "openrouter"),
            ),
            discord.SelectOption(
                label="Cloudflare Workers AI",
                value="cloudflare",
                description="預設 @cf/meta/llama-3.3-70b-instruct-fp8-fast",
                emoji="☁️",
                default=(current_provider == "cloudflare"),
            ),
        ]
        super().__init__(placeholder="切換本伺服器預設 AI 引擎...", options=options, row=0)

    async def callback(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.manage_guild:
            return await interaction.response.send_message(
                "❌ 需要「管理伺服器」權限才能切換預設引擎。", ephemeral=True
            )
        prov = self.values[0]
        await ai_engine.update_guild_config(
            interaction.client.db,
            interaction.guild_id,
            provider=prov,
            model=DEFAULT_MODELS[prov],
        )
        status = await ai_engine.get_quota_status(interaction.client.db, interaction.guild_id)
        await interaction.response.edit_message(
            embed=build_quota_embed(interaction.guild.name, status),
            view=AIControlCenterView(status),
        )


def build_feature_toggle_embed(guild_name: str, flags: dict[str, bool]) -> discord.Embed:
    lines = []
    for key, (label, desc, _) in AI_FEATURE_DEFS.items():
        on = flags.get(key, True)
        lines.append(f"{'🟢 開啟' if on else '⚫ 關閉'} | **{label}**\n　└ {desc}")
    embed = discord.Embed(
        title=f"⚙️ {guild_name} — AI 功能開關總控",
        description="從下方下拉選單點選任一功能即可即時切換開啟 / 關閉：\n\n" + "\n".join(lines),
        color=Colors.PRIMARY,
    )
    embed.set_footer(text="倉鼠勇者4.0 • 所有 AI 功能皆可獨立開關")
    return embed


class AIFeatureToggleSelect(discord.ui.Select):
    def __init__(self, flags: dict[str, bool]):
        options = []
        for key, (label, desc, _) in AI_FEATURE_DEFS.items():
            on = flags.get(key, True)
            options.append(
                discord.SelectOption(
                    label=f"[{'開' if on else '關'}] {label}",
                    value=key,
                    description=desc[:90],
                )
            )
        super().__init__(placeholder="選擇要切換開關的 AI 功能...", options=options)

    async def callback(self, interaction: discord.Interaction):
        if not interaction.user.guild_permissions.manage_guild:
            return await interaction.response.send_message("❌ 需要「管理伺服器」權限才能調整 AI 功能開關。", ephemeral=True)
        fkey = self.values[0]
        await ai_engine.toggle_feature(interaction.client.db, interaction.guild_id, fkey)
        flags = await ai_engine.get_feature_flags(interaction.client.db, interaction.guild_id)
        await interaction.response.edit_message(
            embed=build_feature_toggle_embed(interaction.guild.name, flags),
            view=AIFeatureToggleView(flags),
        )


class AIFeatureToggleView(discord.ui.View):
    def __init__(self, flags: dict[str, bool]):
        super().__init__(timeout=300)
        self.add_item(AIFeatureToggleSelect(flags))


class TurtleSoupAskModal(discord.ui.Modal, title="🐢 向海龜湯主持人提問"):
    q = discord.ui.TextInput(
        label="輸入你的推論或是非題",
        placeholder="例如：主角是不是失明了？／他是被熟人害死的嗎？",
        required=True,
        max_length=300,
    )

    def __init__(self, soup_view: "AITurtleSoupView"):
        super().__init__()
        self.soup_view = soup_view

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer()
        try:
            res = await ai_engine.complete(
                interaction.client.db,
                interaction.guild_id,
                f"【湯面】{self.soup_view.surface}\n【湯底（絕對不可提前洩露）】{self.soup_view.answer}\n"
                f"玩家 {interaction.user.display_name} 提問：「{self.q.value}」\n"
                "請以海龜湯主持人身分回答：只能簡短回應「是」、「不是」、「無關/不重要」，或如果玩家已經猜中核心真相就直接宣布恭喜破關並公布完整湯底！",
                max_tokens=220,
                temperature=0.4,
            )
            await interaction.followup.send(f"🐢 **{interaction.user.display_name}** 問：「{self.q.value}」\n👉 主持人：{res.text}")
        except Exception as err:
            await interaction.followup.send(embed=build_ai_error_embed(err), ephemeral=True)


class AITurtleSoupView(discord.ui.View):
    def __init__(self, surface: str, answer: str):
        super().__init__(timeout=600)
        self.surface = surface
        self.answer = answer

    @discord.ui.button(label="💬 提問 / 猜真相", style=discord.ButtonStyle.primary)
    async def ask_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(TurtleSoupAskModal(self))

    @discord.ui.button(label="💡 給我一個提示", style=discord.ButtonStyle.secondary)
    async def hint_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        try:
            res = await ai_engine.complete(
                interaction.client.db,
                interaction.guild_id,
                f"【湯面】{self.surface}\n【湯底】{self.answer}\n請給玩家一個隱晦但有方向感的小提示（30字內，絕不能直接說出答案）。",
                max_tokens=120,
            )
            await interaction.followup.send(f"💡 主持人提示：{res.text}")
        except Exception as err:
            await interaction.followup.send(embed=build_ai_error_embed(err), ephemeral=True)

    @discord.ui.button(label="🔓 公布湯底", style=discord.ButtonStyle.danger)
    async def reveal_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        for child in self.children:
            child.disabled = True
        embed = discord.Embed(
            title="🐢 海龜湯 — 完整湯底揭曉",
            description=f"**湯面：**\n{self.surface}\n\n**湯底：**\n{self.answer}",
            color=Colors.GAME,
        )
        await interaction.response.edit_message(view=self)
        await interaction.followup.send(embed=embed)


class AIControlCenterView(discord.ui.View):
    """倉鼠勇者4.0 AI 總控台互動 UI"""

    def __init__(self, status: QuotaStatus):
        super().__init__(timeout=300)
        self.add_item(ProviderSelect(status.provider))

    @discord.ui.button(label="💬 立即提問", style=discord.ButtonStyle.primary, row=1)
    async def btn_ask(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(AIAskModal())

    @discord.ui.button(label="🔑 設定自訂 Key", style=discord.ButtonStyle.secondary, row=1)
    async def btn_byok(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(BYOKConfigModal())

    @discord.ui.button(label="⚙️ AI 功能開關", style=discord.ButtonStyle.primary, row=1)
    async def btn_toggles(self, interaction: discord.Interaction, button: discord.ui.Button):
        flags = await ai_engine.get_feature_flags(interaction.client.db, interaction.guild_id)
        await interaction.response.send_message(
            embed=build_feature_toggle_embed(interaction.guild.name, flags),
            view=AIFeatureToggleView(flags),
            ephemeral=True,
        )

    @discord.ui.button(label="🔄 刷新額度", style=discord.ButtonStyle.secondary, row=1)
    async def btn_refresh(self, interaction: discord.Interaction, button: discord.ui.Button):
        status = await ai_engine.get_quota_status(interaction.client.db, interaction.guild_id)
        await interaction.response.edit_message(
            embed=build_quota_embed(interaction.guild.name, status),
            view=AIControlCenterView(status),
        )

    @discord.ui.button(label="🛡️ AI 管理助手", style=discord.ButtonStyle.success, row=2)
    async def btn_mod(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title="🛡️ 倉鼠勇者4.0 — AI 管理助手",
            description="從下方選單選擇要執行的智慧管理或基礎管理功能。",
            color=Colors.AUTOMOD,
        )
        await interaction.response.send_message(embed=embed, view=AIModPanelView(), ephemeral=True)

    @discord.ui.button(label="🎮 AI 遊戲中心", style=discord.ButtonStyle.success, row=2)
    async def btn_game(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title="🎮 倉鼠勇者4.0 — AI 遊戲中心",
            description="挑選一款由 AI 即時驅動的互動遊戲，直接點按鈕開玩！",
            color=Colors.GAME,
        )
        await interaction.response.send_message(embed=embed, view=AIGameHubView())

    @discord.ui.button(label="🧰 AI 工具箱", style=discord.ButtonStyle.success, row=2)
    async def btn_tools(self, interaction: discord.Interaction, button: discord.ui.Button):
        embed = discord.Embed(
            title="🧰 倉鼠勇者4.0 — AI 功能工具箱",
            description="頻道摘要、自然翻譯去 AI 味、程式碼除錯、公告文案一鍵搞定。",
            color=Colors.PRIMARY,
        )
        await interaction.response.send_message(embed=embed, view=AIToolsHubView())


class AIModSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="AI 審查頻道風氣", value="audit_chat", description="讀取最近 20 則訊息，評估爭執或違規風險", emoji="🔍"),
            discord.SelectOption(label="AI 撰寫處分 / 勸導文案", value="mod_reason", description="輸入狀況，AI 幫你寫出理性明確的通知", emoji="📝"),
            discord.SelectOption(label="快速清理訊息 (Purge)", value="purge", description="彈窗輸入數量，快速刪除 1~50 則訊息", emoji="🧹"),
        ]
        super().__init__(placeholder="選擇管理動作...", options=options)

    async def callback(self, interaction: discord.Interaction):
        val = self.values[0]
        if val == "purge":
            return await interaction.response.send_modal(QuickPurgeModal())
        if val == "mod_reason":
            return await interaction.response.send_modal(
                AIToolInputModal(
                    "mod_reason",
                    "🛡️ AI 撰寫處分 / 勸導文案",
                    "簡述違規情形與處分方式",
                    "例如：成員在一般頻道連續洗版廣告，決定禁言 1 小時",
                )
            )
        if val == "audit_chat":
            if not interaction.user.guild_permissions.manage_messages:
                return await interaction.response.send_message("❌ 需要「管理訊息」權限。", ephemeral=True)
            await interaction.response.defer(ephemeral=True)
            lines = []
            async for msg in interaction.channel.history(limit=20):
                if not msg.author.bot and msg.content:
                    lines.append(f"{msg.author.display_name}: {msg.content[:150]}")
            lines.reverse()
            if not lines:
                return await interaction.followup.send("這個頻道最近沒有可供分析的文字訊息。", ephemeral=True)
            try:
                res = await ai_engine.complete(
                    interaction.client.db,
                    interaction.guild_id,
                    "以下是 Discord 頻道最近的對話紀錄，請以伺服器管理員助手的角度，簡短評估目前氣氛、是否有潛在違規/爭執風險，以及是否需要介入：\n\n"
                    + "\n".join(lines),
                    max_tokens=500,
                )
                embed = discord.Embed(
                    title=f"🔍 #{interaction.channel.name} AI 風氣審查報告",
                    description=res.text[:4000],
                    color=Colors.AUTOMOD,
                )
                await interaction.followup.send(embed=embed, ephemeral=True)
            except Exception as err:
                await interaction.followup.send(embed=build_ai_error_embed(err), ephemeral=True)


class AIModPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=300)
        self.add_item(AIModSelect())


class AIGameSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="🏰 AI 倉鼠地下城 RPG", value="rpg", description="AI 即時生成劇情與按鈕選項的文字冒險", emoji="🏰"),
            discord.SelectOption(label="🐢 AI 海龜湯主持人", value="turtle_soup", description="AI 出懸疑湯面，大家按按鈕提問猜真相！", emoji="🐢"),
            discord.SelectOption(label="🧠 AI 趣味四選一問答", value="quiz", description="AI 出題 + A/B/C/D 按鈕搶答", emoji="🧠"),
            discord.SelectOption(label="🔮 AI 腦筋急轉彎", value="riddle", description="來一題台灣人會笑出來的腦筋急轉彎", emoji="🔮"),
        ]
        super().__init__(placeholder="選擇要玩的 AI 遊戲...", options=options)

    async def callback(self, interaction: discord.Interaction):
        val = self.values[0]
        await interaction.response.defer()
        try:
            if val == "rpg":
                res = await ai_engine.complete(
                    interaction.client.db,
                    interaction.guild_id,
                    "請開啟一場「倉鼠勇者地下城」文字冒險第 1 回合（120 字以內），場景有趣有畫面感，最後列出 A、B、C 三個簡短行動選項。",
                    max_tokens=450,
                )
                history = [{"role": "assistant", "content": res.text}]
                embed = discord.Embed(
                    title="🏰 AI 倉鼠地下城 — 第 1 回合",
                    description=res.text[:4000],
                    color=Colors.GAME,
                )
                await interaction.followup.send(embed=embed, view=AIRPGView(interaction.user.id, history, 1))
                return

            if val == "turtle_soup":
                if not await ai_engine.is_feature_enabled(interaction.client.db, interaction.guild_id, "ai_turtle_soup"):
                    return await interaction.followup.send("⚫ 本伺服器已關閉「AI 海龜湯主持人」功能，請至 `/ai` -> AI 功能開關開啟。", ephemeral=True)
                res = await ai_engine.complete(
                    interaction.client.db,
                    interaction.guild_id,
                    '請出一題原創且有反轉的懸疑海龜湯，嚴格只回傳 JSON：{"surface":"湯面（80字內）","answer":"完整湯底（120字內）"}',
                    max_tokens=450,
                )
                match = re.search(r"\{.*\}", res.text, re.S)
                data = json.loads(match.group(0)) if match else {}
                surface = data.get("surface", "男子走進餐廳點了一碗海龜湯，喝了一口後立刻衝出門外崩潰大哭，為什麼？")
                answer = data.get("answer", "他曾遇過船難，當時同伴給他喝的並不是海龜湯。")
                embed = discord.Embed(
                    title="🐢 AI 海龜湯 — 推理開始！",
                    description=f"**【湯面】**\n{surface}\n\n點下方「💬 提問 / 猜真相」向主持人問是非題！",
                    color=Colors.GAME,
                )
                await interaction.followup.send(embed=embed, view=AITurtleSoupView(surface, answer))
                return

            if val == "quiz":
                res = await ai_engine.complete(
                    interaction.client.db,
                    interaction.guild_id,
                    '請出一題有趣的常識或冷知識四選一問答，嚴格只回傳 JSON 格式：'
                    '{"question":"題目","A":"選項A","B":"選項B","C":"選項C","D":"選項D","answer":"A","explanation":"簡短解析"}',
                    max_tokens=400,
                )
                match = re.search(r"\{.*\}", res.text, re.S)
                data = json.loads(match.group(0)) if match else {}
                q = data.get("question", "哪一種動物每天可以睡超過 18 小時？")
                ans = data.get("answer", "A")
                exp = data.get("explanation", "無尾熊因為桉樹葉熱量低，需要大量睡眠節省體力。")
                embed = discord.Embed(
                    title="🧠 AI 趣味四選一問答",
                    description=(
                        f"**{q}**\n\n"
                        f"**A.** {data.get('A', '無尾熊')}\n"
                        f"**B.** {data.get('B', '長頸鹿')}\n"
                        f"**C.** {data.get('C', '海豚')}\n"
                        f"**D.** {data.get('D', '老鷹')}"
                    ),
                    color=Colors.GAME,
                )
                await interaction.followup.send(embed=embed, view=AIQuizView(ans, exp))
                return

            if val == "riddle":
                res = await ai_engine.complete(
                    interaction.client.db,
                    interaction.guild_id,
                    "請出一題有趣的台灣風格腦筋急轉彎，並把答案用 Discord 防雷語法 ||答案|| 藏在最後一行。",
                    max_tokens=250,
                )
                embed = discord.Embed(
                    title="🔮 AI 腦筋急轉彎",
                    description=res.text[:4000],
                    color=Colors.GAME,
                )
                await interaction.followup.send(embed=embed)
        except Exception as err:
            await interaction.followup.send(embed=build_ai_error_embed(err), ephemeral=True)


class AIGameHubView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=300)
        self.add_item(AIGameSelect())


class AIToolsSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(label="📝 AI 頻道重點摘要", value="summary", description="自動整理本頻道最近 25 則對話重點", emoji="📝"),
            discord.SelectOption(label="🌐 AI 自然翻譯 / 去 AI 味潤飾", value="translate", description="翻成自然繁中或把官腔改得像真人寫的", emoji="🌐"),
            discord.SelectOption(label="💻 AI 程式碼除錯與解釋", value="code", description="貼上程式碼，幫你找 Bug 與講解", emoji="💻"),
            discord.SelectOption(label="📢 AI 公告 / 活動文案生成", value="announce", description="輸入主題，馬上產出 Discord 公告", emoji="📢"),
        ]
        super().__init__(placeholder="選擇 AI 工具...", options=options)

    async def callback(self, interaction: discord.Interaction):
        val = self.values[0]
        if val == "summary":
            await interaction.response.defer()
            lines = []
            async for msg in interaction.channel.history(limit=25):
                if not msg.author.bot and msg.content:
                    lines.append(f"{msg.author.display_name}: {msg.content[:150]}")
            lines.reverse()
            if not lines:
                return await interaction.followup.send("這個頻道最近沒有文字訊息可以整理。", ephemeral=True)
            try:
                res = await ai_engine.complete(
                    interaction.client.db,
                    interaction.guild_id,
                    "請幫我把以下 Discord 頻道最近的聊天紀錄整理成精簡好讀的重點摘要（台灣繁體中文、自然口語）：\n\n"
                    + "\n".join(lines),
                    max_tokens=600,
                )
                embed = discord.Embed(
                    title=f"📝 #{interaction.channel.name} 對話重點摘要",
                    description=res.text[:4000],
                    color=Colors.PRIMARY,
                )
                await interaction.followup.send(embed=embed)
            except Exception as err:
                await interaction.followup.send(embed=build_ai_error_embed(err), ephemeral=True)
            return

        modal_cfg = {
            "translate": ("🌐 AI 翻譯與去 AI 味潤飾", "輸入要翻譯或潤飾的文字", "貼上英文、日文，或想改得更自然的中文..."),
            "code": ("💻 AI 程式碼除錯與解釋", "貼上程式碼", "貼上 Python / JS / 其他程式碼片段..."),
            "announce": ("📢 AI 活動 / 公告文案生成", "輸入活動主題與重點", "例如：這週五晚上 8 點舉辦抽獎活動，獎品是 Nitro"),
        }
        title, label, ph = modal_cfg[val]
        await interaction.response.send_modal(AIToolInputModal(val, title, label, ph))


class AIToolsHubView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=300)
        self.add_item(AIToolsSelect())


# ─── Cog 主體 ───────────────────────────────────────────────────

class AIHub(commands.Cog):
    """倉鼠勇者4.0 全域 AI 系統"""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="ai", description="開啟倉鼠勇者4.0 AI 總控台（引擎切換、Pro 額度、BYOK、管理、遊戲、工具）")
    async def ai_panel(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("❌ 請在伺服器內使用此指令。", ephemeral=True)
        await interaction.response.defer(ephemeral=True)
        status = await ai_engine.get_quota_status(self.bot.db, interaction.guild_id)
        await interaction.followup.send(
            embed=build_quota_embed(interaction.guild.name, status),
            view=AIControlCenterView(status),
            ephemeral=True,
        )

    @app_commands.command(name="ai_ask", description="向倉鼠勇者4.0 (clb 2) 提問，或直接用自然語言請 AI 管理伺服器")
    @app_commands.describe(prompt="你想問的問題，或管理指令（例如：幫我建立文字頻道 聊天區）")
    async def ai_ask(self, interaction: discord.Interaction, prompt: str):
        if not interaction.guild:
            return await interaction.response.send_message("❌ 請在伺服器內使用此指令。", ephemeral=True)
        await interaction.response.defer()
        try:
            text, action_embed, action_view = await handle_ai_with_actions(
                self.bot.db, interaction.guild, interaction.channel, interaction.user, prompt
            )
            if action_embed:
                if action_view:
                    await interaction.followup.send(embed=action_embed, view=action_view)
                else:
                    await interaction.followup.send(embed=action_embed)
                return
            embed = discord.Embed(
                title="🐹 倉鼠勇者4.0 (clb 2)",
                description=text[:4000],
                color=Colors.PRO,
            )
            embed.set_footer(text="模型：clb 2 • 創作者：一塊鼠餅 (youtube.com/@CalebYT-t1g)")
            await interaction.followup.send(embed=embed)
        except Exception as err:
            await interaction.followup.send(embed=build_ai_error_embed(err), ephemeral=True)

    @app_commands.command(name="pro_revoke", description="移除本伺服器的 Pro / Ultra 方案（恢復成免費版，方便測試）")
    async def pro_revoke(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("❌ 請在伺服器內使用。", ephemeral=True)
        if not (interaction.user.guild_permissions.administrator or interaction.user.id == 1437408048934027274):
            return await interaction.response.send_message("❌ 需要伺服器管理員權限。", ephemeral=True)
        await self.bot.db.db.execute("DELETE FROM pro_guilds WHERE guild_id = ?", (interaction.guild_id,))
        try:
            await self.bot.db.db.execute("DELETE FROM ultra_guilds WHERE guild_id = ?", (interaction.guild_id,))
        except Exception:
            pass
        await self.bot.db.db.commit()
        from utils.speed_tier import speed_tier
        speed_tier.invalidate_guild(interaction.guild_id)
        await interaction.response.send_message(
            "✅ 已清除本伺服器的 Pro / Ultra 紀錄，現在已恢復為**免費版**（未填自訂 API Key 將無法使用 AI）。",
            ephemeral=True,
        )

    @app_commands.command(name="web", description="取得倉鼠勇者4.0 網頁控制中心的公開連線網址")
    async def web_url(self, interaction: discord.Interaction):
        pub_url = getattr(self.bot, "public_web_url", "")
        status_note = getattr(self.bot, "web_tunnel_status", "準備中")
        url = pub_url or WEB_BASE_URL
        if pub_url:
            desc = (
                f"🌍 公開 HTTPS 網址：{pub_url}\n"
                f"狀態：{status_note}\n\n"
                "點下方按鈕即可用 Discord 帳號登入，線上調用 AI、發送公告、管理額度或啟用 Pro 方案。"
            )
        else:
            desc = (
                f"⏳ 公網隧道狀態：**{status_note}**\n"
                "首次在免費主機啟動時會自動下載 Cloudflare 隧道元件（約 10~15 秒），請稍等幾秒再輸入一次 `/web` 就會出現 `https://...trycloudflare.com` 公開網址！"
            )
        embed = discord.Embed(
            title="🌐 倉鼠勇者4.0 網頁控制中心",
            description=desc,
            color=Colors.SUCCESS if pub_url else Colors.WARNING,
        )
        embed.set_footer(text="模型：clb 2 • 創作者：一塊鼠餅 (youtube.com/@CalebYT-t1g)")
        view = discord.ui.View()
        if pub_url.startswith("https://"):
            from web_dashboard import create_magic_login_token
            tok = create_magic_login_token(self.bot, interaction.user, current_guild=interaction.guild)
            login_url = f"{pub_url.rstrip('/')}/auth/magic?token={tok}"
            view.add_item(discord.ui.Button(label="🚀 一鍵登入網頁控制中心", url=login_url, emoji="🌐"))
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)

    @app_commands.command(name="ai_mod", description="開啟 AI 管理助手與基礎管理選單 UI")
    async def ai_mod(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("❌ 請在伺服器內使用此指令。", ephemeral=True)
        embed = discord.Embed(
            title="🛡️ 倉鼠勇者4.0 — AI 管理助手",
            description="透過下方下拉選單執行 AI 頻道風氣審查、AI 處分文案撰寫或快速清理訊息。",
            color=Colors.AUTOMOD,
        )
        await interaction.response.send_message(embed=embed, view=AIModPanelView(), ephemeral=True)

    @app_commands.command(name="ai_game", description="開啟 AI 遊戲中心（地下城 RPG、四選一問答、腦筋急轉彎）")
    async def ai_game(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("❌ 請在伺服器內使用此指令。", ephemeral=True)
        embed = discord.Embed(
            title="🎮 倉鼠勇者4.0 — AI 遊戲中心",
            description="從下方選單挑一款遊戲，AI 會即時出題或生成冒險劇情！",
            color=Colors.GAME,
        )
        await interaction.response.send_message(embed=embed, view=AIGameHubView())

    @app_commands.command(name="ai_tools", description="開啟 AI 功能工具箱（頻道摘要、自然翻譯、程式碼除錯、公告文案）")
    async def ai_tools(self, interaction: discord.Interaction):
        if not interaction.guild:
            return await interaction.response.send_message("❌ 請在伺服器內使用此指令。", ephemeral=True)
        embed = discord.Embed(
            title="🧰 倉鼠勇者4.0 — AI 功能工具箱",
            description="選擇需要的 AI 工具，快速整理頻道重點、翻譯潤飾或產出活動公告。",
            color=Colors.PRIMARY,
        )
        await interaction.response.send_message(embed=embed, view=AIToolsHubView())

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        """@提及機器人、或直接回覆機器人訊息（包含只丟表情符號/貼圖）都會自然互動回覆"""
        if message.author.bot or not message.guild or not self.bot.user:
            return

        is_mentioned = self.bot.user in message.mentions
        replied_bot_text = ""
        is_reply_to_bot = False

        if message.reference and message.reference.message_id:
            ref_msg = message.reference.resolved
            if ref_msg is None:
                try:
                    ref_msg = await message.channel.fetch_message(message.reference.message_id)
                except Exception:
                    ref_msg = None
            if isinstance(ref_msg, discord.Message) and ref_msg.author.id == self.bot.user.id:
                is_reply_to_bot = True
                replied_bot_text = (ref_msg.content or "")[:200]

        if not (is_mentioned or is_reply_to_bot):
            # AI 詐騙話術語意偵測（需於 /ai -> AI 功能開關 手動開啟）
            if (
                not message.author.guild_permissions.manage_messages
                and ("http://" in message.content or "https://" in message.content)
                and await ai_engine.is_feature_enabled(self.bot.db, message.guild.id, "ai_scam_guard")
            ):
                try:
                    res = await ai_engine.complete(
                        self.bot.db,
                        message.guild.id,
                        f"請判斷這則 Discord 訊息是否為高風險釣魚/詐騙連結（例如假 Nitro、假 Steam、假贈品），只回傳 YES 或 NO：\n{message.content[:400]}",
                        max_tokens=10,
                        temperature=0.0,
                    )
                    if res.text.strip().upper().startswith("YES"):
                        embed = discord.Embed(
                            title="🛡️ AI 詐騙偵測警示",
                            description=f"偵測到 {message.author.mention} 傳送的連結疑似為高風險詐騙或釣魚訊息，請成員切勿點擊，管理員請儘速確認。",
                            color=Colors.ERROR,
                        )
                        await message.reply(embed=embed, mention_author=False)
                except Exception:
                    pass
            return

        content = re.sub(rf"<@!?{self.bot.user.id}>", "", message.content).strip()

        # 和平委員會自動調解：偵測「吵架分析」（僅限 Pro++ 或已自備 BYOK 金鑰）
        if "吵架分析" in content:
            if not await ai_engine.is_feature_enabled(self.bot.db, message.guild.id, "ai_peace_arbiter"):
                return await message.reply("⚫ 本伺服器已關閉「和平委員會吵架分析」功能，請至 `/ai` -> AI 功能開關開啟。", mention_author=False)
            async with message.channel.typing():
                try:
                    status = await ai_engine.get_quota_status(self.bot.db, message.guild.id)
                    is_pro_plus = await ai_engine.is_guild_pro_plus_strict(self.bot.db, message.guild.id)
                    if not (is_pro_plus or status.has_byok):
                        embed = discord.Embed(
                            title="⚖️ 和平委員會自動調解 — 需要 Pro++ 或自訂 API Key",
                            description=(
                                "「吵架分析（Neutral Arbiter Pro）」為 **Pro++ (Ultra) 專屬功能**。\n"
                                "你可以透過以下任一方式啟用：\n"
                                "1. 使用 `/ultra` 升級 **Pro++ (Ultra)** 方案。\n"
                                "2. 使用 `/ai` 點「🔑 設定自訂 Key」主動貼入自己的 API Key (BYOK)。"
                            ),
                            color=Colors.WARNING,
                        )
                        await message.reply(embed=embed, mention_author=False)
                        return

                    lines = []
                    async for m in message.channel.history(limit=25):
                        if not m.author.bot and m.content and m.id != message.id:
                            ts = m.created_at.strftime("%H:%M")
                            lines.append(f"[{ts}] {m.author.display_name}: {m.content[:200]}")
                    lines.reverse()
                    if not lines:
                        await message.reply("這個頻道最近沒有足夠的對話紀錄可以分析。", mention_author=False)
                        return

                    arbiter_input = (
                        f"發起分析者：{message.author.display_name}\n"
                        f"補充說明：{content}\n\n"
                        "以下是頻道最近 25 則對話紀錄：\n" + "\n".join(lines)
                    )
                    res = await ai_engine.complete(
                        self.bot.db,
                        message.guild.id,
                        arbiter_input,
                        system_prompt=NEUTRAL_ARBITER_PROMPT,
                        max_tokens=1100,
                        temperature=0.3,
                    )
                    embed = discord.Embed(
                        title="⚖️ 和平委員會 — 中立調解分析 (Neutral Arbiter Pro)",
                        description=res.text[:4000],
                        color=Colors.PRO,
                    )
                    embed.set_footer(text="倉鼠勇者4.0 • 和平委員會中立調解 • 模型：clb 2")
                    await message.reply(embed=embed, mention_author=False)
                except Exception as err:
                    await message.reply(embed=build_ai_error_embed(err), mention_author=False)
            return

        # AI 看圖辨識（附圖片 @機器人）
        img_attachment = next(
            (a for a in message.attachments if (a.content_type or "").startswith("image/")),
            None,
        )
        if img_attachment and await ai_engine.is_feature_enabled(self.bot.db, message.guild.id, "ai_vision"):
            async with message.channel.typing():
                try:
                    res = await ai_engine.complete_vision(
                        self.bot.db,
                        message.guild.id,
                        content or "請看這張圖片，幫我說明重點、找 Bug、翻譯或輕鬆吐槽接梗。",
                        img_attachment.url,
                    )
                    await message.reply(res.text[:1950], mention_author=False)
                except Exception as err:
                    await message.reply(embed=build_ai_error_embed(err), mention_author=False)
            return

        if not await ai_engine.is_feature_enabled(self.bot.db, message.guild.id, "ai_chat"):
            return

        # 解析自訂表情符號 <:name:id> 與貼圖，讓 AI 知道對方丟了什麼表情
        custom_emojis = re.findall(r"<a?:([a-zA-Z0-9_]+):(\d+)>", content)
        sticker_names = [s.name for s in message.stickers] if message.stickers else []

        if not content and not sticker_names:
            return

        prompt_parts = []
        if replied_bot_text:
            prompt_parts.append(f"（對方回覆了你上一則訊息：「{replied_bot_text}」）")
        if custom_emojis:
            emoji_desc = ", ".join(f":{name}:" for name, _ in custom_emojis)
            prompt_parts.append(f"（對方傳了自訂表情符號：{emoji_desc}，你可以在回覆中輕鬆吐槽或自然接梗）")
        if sticker_names:
            prompt_parts.append(f"（對方傳了貼圖：{', '.join(sticker_names)}）")
        if content:
            prompt_parts.append(content)

        final_prompt = "\n".join(prompt_parts)

        async with message.channel.typing():
            try:
                allow_actions = await ai_engine.is_feature_enabled(self.bot.db, message.guild.id, "ai_actions")
                if allow_actions:
                    text, action_embed, action_view = await handle_ai_with_actions(
                        self.bot.db, message.guild, message.channel, message.author, final_prompt
                    )
                else:
                    res = await ai_engine.complete(self.bot.db, message.guild.id, final_prompt, max_tokens=600)
                    text, action_embed, action_view = res.text, None, None
                if action_embed:
                    if action_view:
                        await message.reply(embed=action_embed, view=action_view, mention_author=False)
                    else:
                        await message.reply(embed=action_embed, mention_author=False)
                else:
                    await message.reply(text[:1950], mention_author=False)
            except Exception as err:
                await message.reply(embed=build_ai_error_embed(err), mention_author=False)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        """AI 個人化迎新（需於 /ai -> AI 功能開關 手動開啟）"""
        if member.bot or not member.guild.system_channel:
            return
        if not await ai_engine.is_feature_enabled(self.bot.db, member.guild.id, "ai_welcome"):
            return
        try:
            res = await ai_engine.complete(
                self.bot.db,
                member.guild.id,
                f"新成員「{member.display_name}」剛加入伺服器「{member.guild.name}」，請寫一句自然、有梗、不超過 45 字的台灣口語歡迎詞。",
                max_tokens=120,
            )
            await member.guild.system_channel.send(f"🎉 歡迎 {member.mention}！{res.text}")
        except Exception:
            pass


async def setup(bot: commands.Bot):
    await bot.add_cog(AIHub(bot))
