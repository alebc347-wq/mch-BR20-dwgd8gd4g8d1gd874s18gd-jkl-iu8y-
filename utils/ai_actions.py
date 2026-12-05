"""
倉鼠勇者 4.0 — AI 自然語言伺服器管理執行器（含嚴格權限與安全限制）
支援透過自然語言請 AI 執行：
- timeout（禁言成員，上限 1440 分鐘）
- kick（踢出成員）
- purge（清理頻道訊息，上限 50 則）
- create_channel（建立文字或語音頻道）
- slowmode（設定頻道慢速模式，上限 21600 秒）
- announce（在當前頻道發布精美公告）
所有動作皆會先檢查發話者的 Discord 權限，並禁止對伺服器擁有者或管理員執行處分。
"""

from __future__ import annotations

import json
import re
from datetime import timedelta
from typing import Any

import discord

from config import Colors
from utils.ai_engine import HUMAN_TONE_SYSTEM_PROMPT, ai_engine

ACTION_KEYWORDS = (
    "禁言", "靜音", "timeout", "mute", "踢", "kick",
    "建頻道", "建立頻道", "開頻道", "新增頻道", "創頻道",
    "刪訊息", "清訊息", "清除訊息", "purge", "慢速", "slowmode",
    "宣布", "公告", "廣播",
)

ACTION_PLANNER_PROMPT = (
    HUMAN_TONE_SYSTEM_PROMPT
    + "\n\n你同時具備「自然語言管理指令解析」能力。"
    "如果使用者的訊息是在要求執行伺服器管理動作，請只回傳一個 JSON 物件（不要多餘文字）：\n"
    '{"action": "timeout|kick|purge|create_channel|slowmode|announce|none", '
    '"target_id": 數字或null, "minutes": 數字或null, "amount": 數字或null, '
    '"seconds": 數字或null, "channel_name": "字串或null", "channel_type": "text|voice", '
    '"title": "字串或null", "content": "字串或null", "reason": "簡短理由", "reply": "給使用者的自然口語回覆"}\n'
    "如果不是管理動作（只是聊天或問問題），請把 action 設為 \"none\"，並在 reply 寫上你的自然回答。"
)


def looks_like_action_request(text: str) -> bool:
    low = text.lower()
    return any(k in low for k in ACTION_KEYWORDS)


async def handle_ai_with_actions(
    db,
    guild: discord.Guild,
    channel: discord.abc.Messageable,
    author: discord.Member,
    prompt: str,
) -> tuple[str, discord.Embed | None]:
    """
    先判斷是否包含管理意圖；若是則讓 AI 解析 JSON 並在權限與安全限制下執行。
    回傳 (純文字回覆, 選填的精美 Embed)。
    """
    if not looks_like_action_request(prompt):
        res = await ai_engine.complete(db, guild.id, prompt, max_tokens=600)
        return res.text, None

    res = await ai_engine.complete(
        db,
        guild.id,
        f"發話者：{author.display_name}\n使用者輸入：{prompt}",
        system_prompt=ACTION_PLANNER_PROMPT,
        max_tokens=450,
        temperature=0.2,
    )

    match = re.search(r"\{.*\}", res.text, re.S)
    if not match:
        return res.text, None

    try:
        plan: dict[str, Any] = json.loads(match.group(0))
    except Exception:
        return res.text, None

    action = str(plan.get("action") or "none").lower()
    if action == "none":
        return str(plan.get("reply") or res.text), None

    # ── 1. 禁言 (timeout) ──
    if action == "timeout":
        if not author.guild_permissions.moderate_members:
            return "❌ 你沒有「禁言成員」權限，基於安全限制我不能幫你執行禁言。", None
        target = _resolve_member(guild, plan.get("target_id"), prompt)
        if not target:
            return "❌ 找不到要禁言的對象，請直接 `@標記` 那位成員再跟我說一次。", None
        if target.id == guild.owner_id or target.guild_permissions.administrator:
            return "🛡️ 安全限制：無法對伺服器擁有者或管理員執行禁言。", None
        mins = max(1, min(1440, int(plan.get("minutes") or 10)))
        reason = str(plan.get("reason") or f"由 {author} 透過倉鼠勇者 4.0 AI 執行")
        await target.timeout(timedelta(minutes=mins), reason=reason)
        embed = discord.Embed(
            title="🔇 AI 已執行禁言",
            description=f"對象：{target.mention}\n時長：**{mins} 分鐘**\n原因：{reason}",
            color=Colors.TIMEOUT,
        )
        embed.set_footer(text="倉鼠勇者 4.0 (clb 2) • 由一塊鼠餅開發")
        return "", embed

    # ── 2. 踢出 (kick) ──
    if action == "kick":
        if not author.guild_permissions.kick_members:
            return "❌ 你沒有「踢出成員」權限，基於安全限制我不能幫你踢人。", None
        target = _resolve_member(guild, plan.get("target_id"), prompt)
        if not target:
            return "❌ 找不到要踢出的對象，請 `@標記` 那位成員。", None
        if target.id == guild.owner_id or target.guild_permissions.administrator:
            return "🛡️ 安全限制：無法踢出伺服器擁有者或管理員。", None
        reason = str(plan.get("reason") or f"由 {author} 透過倉鼠勇者 4.0 AI 執行")
        await target.kick(reason=reason)
        embed = discord.Embed(
            title="🥾 AI 已執行踢出",
            description=f"對象：**{target}**\n原因：{reason}",
            color=Colors.KICK,
        )
        embed.set_footer(text="倉鼠勇者 4.0 (clb 2) • 由一塊鼠餅開發")
        return "", embed

    # ── 3. 建立頻道 (create_channel) ──
    if action == "create_channel":
        if not author.guild_permissions.manage_channels:
            return "❌ 你沒有「管理頻道」權限，無法透過 AI 建立頻道。", None
        if len(guild.channels) >= 200:
            return "🛡️ 安全限制：伺服器頻道數量已達安全上限，無法繼續建立。", None
        ch_name = re.sub(r"[^\w\u4e00-\u9fff\-]", "-", str(plan.get("channel_name") or "ai-新頻道")).strip("-")[:50] or "ai-新頻道"
        ch_type = str(plan.get("channel_type") or "text").lower()
        if ch_type == "voice":
            new_ch = await guild.create_voice_channel(name=ch_name, reason=f"由 {author} 透過 AI 建立")
        else:
            new_ch = await guild.create_text_channel(name=ch_name, reason=f"由 {author} 透過 AI 建立")
        embed = discord.Embed(
            title="📁 AI 已建立新頻道",
            description=f"已為你建立頻道：{new_ch.mention}（類型：`{ch_type}`）",
            color=Colors.SUCCESS,
        )
        embed.set_footer(text="倉鼠勇者 4.0 (clb 2) • 由一塊鼠餅開發")
        return "", embed

    # ── 4. 清理訊息 (purge) ──
    if action == "purge":
        if not author.guild_permissions.manage_messages:
            return "❌ 你沒有「管理訊息」權限，無法清理訊息。", None
        amt = max(1, min(50, int(plan.get("amount") or 10)))
        if isinstance(channel, discord.TextChannel):
            deleted = await channel.purge(limit=amt)
            embed = discord.Embed(
                title="🧹 AI 已清理訊息",
                description=f"已刪除本頻道最近 **{len(deleted)}** 則訊息（單次上限 50 則）。",
                color=Colors.PURGE,
            )
            embed.set_footer(text="倉鼠勇者 4.0 (clb 2) • 由一塊鼠餅開發")
            return "", embed
        return "❌ 這個頻道不支援批次清理訊息。", None

    # ── 5. 慢速模式 (slowmode) ──
    if action == "slowmode":
        if not author.guild_permissions.manage_channels:
            return "❌ 你沒有「管理頻道」權限，無法調整慢速模式。", None
        secs = max(0, min(21600, int(plan.get("seconds") or 5)))
        if isinstance(channel, discord.TextChannel):
            await channel.edit(slowmode_delay=secs, reason=f"由 {author} 透過 AI 調整")
            embed = discord.Embed(
                title="⏱️ AI 已調整慢速模式",
                description=f"已將 {channel.mention} 的慢速模式設為 **{secs} 秒**。",
                color=Colors.INFO,
            )
            return "", embed
        return "❌ 這個頻道不支援慢速模式。", None

    # ── 6. 發布公告 (announce) ──
    if action == "announce":
        if not author.guild_permissions.manage_messages:
            return "❌ 你沒有「管理訊息」權限，無法透過 AI 發布正式公告。", None
        title = str(plan.get("title") or "📢 伺服器公告")[:256]
        content = str(plan.get("content") or plan.get("reply") or prompt)[:4000]
        embed = discord.Embed(title=title, description=content, color=Colors.PRIMARY)
        embed.set_footer(text=f"由 {author.display_name} 透過倉鼠勇者 4.0 (clb 2) 發布")
        return "", embed

    return str(plan.get("reply") or res.text), None


def _resolve_member(guild: discord.Guild, target_id: Any, raw_text: str) -> discord.Member | None:
    if target_id:
        try:
            m = guild.get_member(int(target_id))
            if m:
                return m
        except Exception:
            pass
    m_mention = re.search(r"<@!?(\d+)>", raw_text)
    if m_mention:
        return guild.get_member(int(m_mention.group(1)))
    return None
