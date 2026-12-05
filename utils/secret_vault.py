"""
倉鼠勇者 4.0 金鑰保險箱 (零外部依賴認證加密)
使用 PBKDF2-HMAC-SHA256 + SHA-256 CTR 金鑰流 + HMAC-SHA256 完整性驗證。
密文可安全存放於 GitHub，主金鑰 (KEY_VAULT_SECRET) 僅存放於主機 .env。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct

PBKDF2_ITERATIONS = 100_000
VERSION_PREFIX = "v1:"


def _derive_keys(master_key: str, salt: bytes) -> tuple[bytes, bytes]:
    km = hashlib.pbkdf2_hmac(
        "sha256",
        master_key.encode("utf-8"),
        salt,
        PBKDF2_ITERATIONS,
        dklen=64,
    )
    return km[:32], km[32:]


def _keystream(enc_key: bytes, salt: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        block = hashlib.sha256(enc_key + salt + struct.pack(">I", counter)).digest()
        out.extend(block)
        counter += 1
    return bytes(out[:length])


def generate_master_key() -> str:
    """產生一組高強度隨機主金鑰，供填入主機 .env 的 KEY_VAULT_SECRET"""
    return secrets.token_urlsafe(32)


def encrypt_secret(plaintext: str, master_key: str) -> str:
    """將明文金鑰加密為 v1:<base64> 認證密文"""
    if not plaintext or not master_key:
        raise ValueError("plaintext 與 master_key 皆不可為空")
    salt = secrets.token_bytes(16)
    enc_key, mac_key = _derive_keys(master_key, salt)
    raw = plaintext.encode("utf-8")
    stream = _keystream(enc_key, salt, len(raw))
    ciphertext = bytes(a ^ b for a, b in zip(raw, stream))
    tag = hmac.new(mac_key, salt + ciphertext, hashlib.sha256).digest()
    payload = base64.urlsafe_b64encode(salt + tag + ciphertext).decode("ascii")
    return f"{VERSION_PREFIX}{payload}"


def decrypt_secret(token: str, master_key: str) -> str:
    """使用主金鑰解密認證密文；若主金鑰缺失或驗證失敗則回傳空字串"""
    if not token or not master_key or not token.startswith(VERSION_PREFIX):
        return ""
    try:
        blob = base64.urlsafe_b64decode(token[len(VERSION_PREFIX):].encode("ascii"))
        if len(blob) < 48:
            return ""
        salt, tag, ciphertext = blob[:16], blob[16:48], blob[48:]
        enc_key, mac_key = _derive_keys(master_key, salt)
        expected_tag = hmac.new(mac_key, salt + ciphertext, hashlib.sha256).digest()
        if not hmac.compare_digest(tag, expected_tag):
            return ""
        stream = _keystream(enc_key, salt, len(ciphertext))
        raw = bytes(a ^ b for a, b in zip(ciphertext, stream))
        return raw.decode("utf-8")
    except Exception:
        return ""


if __name__ == "__main__":
    import sys

    if len(sys.argv) >= 2 and sys.argv[1] == "keygen":
        print(generate_master_key())
    elif len(sys.argv) >= 3 and sys.argv[1] == "encrypt":
        print(encrypt_secret(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else input("KEY_VAULT_SECRET: ").strip()))
    else:
        print("用法:")
        print("  python utils/secret_vault.py keygen")
        print("  python utils/secret_vault.py encrypt <明文API_KEY> <KEY_VAULT_SECRET>")
