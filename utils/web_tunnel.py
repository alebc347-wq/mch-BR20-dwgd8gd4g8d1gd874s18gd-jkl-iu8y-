"""
倉鼠勇者4.0 — 免費主機自動公網隧道 (Auto Public Tunnel)
專為 Wispbyte 等無開放公網 Port 且未預裝 cloudflared / ssh 的 Linux 容器設計：
1. 若系統已有 cloudflared 直接使用
2. 若在 Linux (amd64 / arm64) 且未安裝，自動下載官方單檔執行檔至 /tmp/cloudflared（免 root、免帳號）
3. 啟動 Cloudflare Quick Tunnel 取得真實公開 HTTPS 網址 (*.trycloudflare.com)
4. 寫入 bot.public_web_url，於 Discord 輸入 /web 即可直接點開連線
"""

from __future__ import annotations

import asyncio
import os
import platform
import re
import shutil
import stat

import aiohttp

URL_PATTERN = re.compile(r"https://[a-zA-Z0-9\-]+\.(?:trycloudflare\.com|lhr\.life|localhost\.run)")


async def _ensure_cloudflared_binary(bot) -> str | None:
    """回傳可用的 cloudflared 執行檔路徑；若 Linux 容器未預裝則自動下載到 /tmp"""
    existing = shutil.which("cloudflared")
    if existing:
        return existing

    if platform.system().lower() != "linux":
        return None

    arch = platform.machine().lower()
    if arch in ("x86_64", "amd64"):
        dl_url = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64"
    elif arch in ("aarch64", "arm64"):
        dl_url = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-arm64"
    else:
        return None

    target_path = "/tmp/cloudflared"
    if os.path.isfile(target_path) and os.path.getsize(target_path) > 5_000_000:
        return target_path

    bot.web_tunnel_status = "正在自動下載 Cloudflare 公網隧道元件（首次啟動約需 10 秒）..."
    print(f"⬇️ 偵測到 Linux 容器未預裝 cloudflared，正在自動下載至 {target_path}...")
    try:
        timeout = aiohttp.ClientTimeout(total=90)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(dl_url) as resp:
                if resp.status != 200:
                    bot.web_tunnel_status = f"下載 cloudflared 失敗 (HTTP {resp.status})"
                    return None
                with open(target_path, "wb") as fh:
                    async for chunk in resp.content.iter_chunked(65536):
                        fh.write(chunk)
        st = os.stat(target_path)
        os.chmod(target_path, st.st_mode | stat.S_IEXEC)
        print("✅ cloudflared 下載完成，準備建立公開 HTTPS 隧道...")
        return target_path
    except Exception as e:
        bot.web_tunnel_status = f"下載 cloudflared 失敗：{e}"
        print(f"⚠️ 下載 cloudflared 失敗：{e}")
        return None


async def start_public_tunnel(bot, port: int) -> None:
    """若主機已有固定公開 HTTPS 網址（如 Render/Koyeb）直接使用，否則自動啟動 Cloudflare 隧道"""
    from config import WEB_BASE_URL
    if WEB_BASE_URL.startswith("https://") and "localhost" not in WEB_BASE_URL:
        bot.public_web_url = WEB_BASE_URL
        bot.web_tunnel_status = "已連線（固定公開 HTTPS 網址）"
        print(f"🌍 偵測到固定公開網址，略過臨時隧道：{bot.public_web_url}")
        return

    bot.web_tunnel_status = "正在建立公開 HTTPS 隧道..."
    cf_bin = await _ensure_cloudflared_binary(bot)

    cmd: list[str] | None = None
    if cf_bin:
        cmd = [cf_bin, "tunnel", "--url", f"http://127.0.0.1:{port}", "--no-autoupdate"]
    elif shutil.which("ssh"):
        cmd = [
            "ssh",
            "-o", "StrictHostKeyChecking=no",
            "-o", "ServerAliveInterval=30",
            "-R", f"80:127.0.0.1:{port}",
            "nokey@localhost.run",
        ]

    if not cmd:
        bot.web_tunnel_status = "主機不支援自動公網隧道，請於 .env 設定 WEB_BASE_URL"
        print("ℹ️ 主機未偵測到可用隧道工具，網站將僅監聽本機 Port。")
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
                bot.web_tunnel_status = "已連線（Cloudflare 公開 HTTPS）"
                print(f"🌍 倉鼠勇者4.0 網站已自動對外公開：{bot.public_web_url}")
    except asyncio.CancelledError:
        proc = getattr(bot, "_tunnel_proc", None)
        if proc and proc.returncode is None:
            proc.terminate()
    except Exception as e:
        bot.web_tunnel_status = f"隧道異常：{e}"
        print(f"⚠️ 公網隧道啟動略過：{e}")
