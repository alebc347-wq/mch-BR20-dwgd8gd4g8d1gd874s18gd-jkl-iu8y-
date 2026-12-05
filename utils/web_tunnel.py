"""
倉鼠勇者 4.0 — 免費主機自動公網隧道 (Auto Public Tunnel)
解決國外免費主機沒有開放公網 Port 導致連不到內建網站的問題：
1. 優先嘗試 cloudflared Quick Tunnel (*.trycloudflare.com)
2. 若主機未安裝 cloudflared，自動改用內建 ssh 反向隧道 (localhost.run，免安裝免帳號)
取得公開 HTTPS 網址後自動寫入 bot.public_web_url，可用 /web 指令隨時查看。
"""

from __future__ import annotations

import asyncio
import re
import shutil

URL_PATTERN = re.compile(r"https://[a-zA-Z0-9\-]+\.(?:trycloudflare\.com|lhr\.life|localhost\.run)")


async def start_public_tunnel(bot, port: int) -> None:
    """背景啟動公網隧道並擷取公開 HTTPS 網址"""
    cmd: list[str] | None = None
    if shutil.which("cloudflared"):
        cmd = ["cloudflared", "tunnel", "--url", f"http://127.0.0.1:{port}", "--no-autoupdate"]
    elif shutil.which("ssh"):
        cmd = [
            "ssh",
            "-o", "StrictHostKeyChecking=no",
            "-o", "ServerAliveInterval=30",
            "-R", f"80:127.0.0.1:{port}",
            "nokey@localhost.run",
        ]

    if not cmd:
        print("ℹ️ 主機未偵測到 cloudflared 或 ssh，網站將僅監聽本機 Port。")
        return

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        bot._tunnel_proc = proc
        assert proc.stdout is not None
        while True:
            line_bytes = await proc.stdout.readline()
            if not line_bytes:
                break
            line = line_bytes.decode("utf-8", errors="ignore")
            m = URL_PATTERN.search(line)
            if m and not getattr(bot, "public_web_url", ""):
                bot.public_web_url = m.group(0)
                print(f"🌍 倉鼠勇者 4.0 網站已自動對外公開：{bot.public_web_url}")
    except asyncio.CancelledError:
        proc = getattr(bot, "_tunnel_proc", None)
        if proc and proc.returncode is None:
            proc.terminate()
    except Exception as e:
        print(f"⚠️ 公網隧道啟動略過：{e}")
