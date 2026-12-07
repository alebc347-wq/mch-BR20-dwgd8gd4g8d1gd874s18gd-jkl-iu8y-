"""
倉鼠勇者4.0 — 客服開單系統 (Ticket System)
提供一鍵部署客服面板、自動建立私密工單頻道、認領工單與關閉存檔功能。
"""

from __future__ import annotations

import io
from datetime import datetime, timezone

import discord
from discord import app_commands
from discord.ext import commands

from config import Colors
from utils.ai_engine import ai_engine


class TicketControlView(discord.ui.View):
    """工單頻道內的控制按鈕（認領 / 關閉並匯出紀錄）"""

    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="🙋 認領工單", style=discord.ButtonStyle.primary, custom_id="hh4_ticket_claim")
    async def claim_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.user.guild_permissions.manage_channels:
            return await interaction.response.send_message("❌ 需要「管理頻道」權限才能認領工單。", ephemeral=True)
        button.disabled = True
        button.label = f"已由 {interaction.user.display_name} 認領"
        await interaction.response.edit_message(view=self)
        await interaction.followup.send(f"🙋 {interaction.user.mention} 已接手處理此工單。")

    @discord.ui.button(label="🔒 關閉工單", style=discord.ButtonStyle.danger, custom_id="hh4_ticket_close")
    async def close_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not isinstance(interaction.channel, discord.TextChannel):
            return
        await interaction.response.send_message("🔒 正在整理對話紀錄並關閉工單...")
        lines = []
        async for msg in interaction.channel.history(limit=100, oldest_first=True):
            ts = msg.created_at.strftime("%Y-%m-%d %H:%M")
            lines.append(f"[{ts}] {msg.author}: {msg.content}")
        transcript = "\n".join(lines) or "（無文字訊息）"
        summary_text = ""
        if interaction.guild and await ai_engine.is_feature_enabled(interaction.client.db, interaction.guild_id, "ai_ticket_helper"):
            try:
                res = await ai_engine.complete(
                    interaction.client.db,
                    interaction.guild_id,
                    "請用 3 行繁體中文重點整理以下 Discord 客服工單對話的「問題原因」與「處理結果」：\n\n" + transcript[-3000:],
                    max_tokens=260,
                )
                summary_text = f"\n\n🤖 **AI 結案摘要：**\n{res.text}"
            except Exception:
                pass
        buf = io.BytesIO(transcript.encode("utf-8"))
        file = discord.File(buf, filename=f"{interaction.channel.name}-transcript.txt")
        try:
            await interaction.user.send(
                f"📄 你關閉了工單 **{interaction.channel.name}**，附上最近對話紀錄：{summary_text}",
                file=file,
            )
        except Exception:
            pass
        await interaction.channel.delete(reason=f"工單由 {interaction.user} 關閉")


class TicketPanelView(discord.ui.View):
    """公開客服面板上的「建立工單」按鈕"""

    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="📩 開啟客服工單", style=discord.ButtonStyle.success, custom_id="hh4_ticket_create")
    async def create_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.guild:
            return
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        user = interaction.user
        ch_name = f"ticket-{user.name.lower()[:16]}-{str(user.id)[-4:]}"

        existing = discord.utils.get(guild.text_channels, name=ch_name)
        if existing:
            return await interaction.followup.send(f"你已經有一個開啟中的工單：{existing.mention}", ephemeral=True)

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True),
        }
        for role in guild.roles:
            if role.permissions.administrator or role.permissions.manage_guild:
                overwrites[role] = discord.PermissionOverwrite(view_channel=True, send_messages=True)

        ch = await guild.create_text_channel(
            name=ch_name,
            overwrites=overwrites,
            reason=f"倉鼠勇者4.0 開單系統：{user}",
        )
        embed = discord.Embed(
            title="🎫 專屬客服工單已建立",
            description=(
                f"嗨 {user.mention}，請直接在此說明你遇到的問題或需求。\n"
                "管理員收到通知後會盡快前來處理，處理完畢可點擊下方「🔒 關閉工單」。"
            ),
            color=Colors.PRIMARY,
            timestamp=datetime.now(timezone.utc),
        )
        embed.set_footer(text="倉鼠勇者4.0 • 客服開單系統")
        await ch.send(content=user.mention, embed=embed, view=TicketControlView())
        await interaction.followup.send(f"✅ 已為你建立工單頻道：{ch.mention}", ephemeral=True)


class TicketSystem(commands.Cog):
    """倉鼠勇者4.0 客服開單系統"""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.bot.add_view(TicketPanelView())
        self.bot.add_view(TicketControlView())

    @app_commands.command(name="ticket", description="在目前頻道部署倉鼠勇者4.0 客服開單面板")
    @app_commands.describe(title="面板標題", description="面板說明文字")
    @app_commands.checks.has_permissions(manage_channels=True)
    async def ticket_panel(
        self,
        interaction: discord.Interaction,
        title: str = "🎫 伺服器客服與支援中心",
        description: str = "遇到問題、需要檢舉或申請合作嗎？點擊下方按鈕即可開啟專屬私密工單。",
    ):
        embed = discord.Embed(title=title[:256], description=description[:4000], color=Colors.PRIMARY)
        embed.set_footer(text="倉鼠勇者4.0 • 點擊下方按鈕立即開單")
        await interaction.channel.send(embed=embed, view=TicketPanelView())
        await interaction.response.send_message("✅ 已在目前頻道部署客服開單面板！", ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(TicketSystem(bot))
