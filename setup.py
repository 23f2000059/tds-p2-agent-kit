"""Interactive, terminal-only Telethon login setup."""

from __future__ import annotations

import getpass
import os
from pathlib import Path

from dotenv import dotenv_values
from telethon import TelegramClient


ROOT = Path(__file__).resolve().parent
SECRETS = ROOT / "secrets"
ENV_FILE = ROOT / ".env"


def _upsert_env(values: dict[str, str]) -> None:
    existing = ENV_FILE.read_text(encoding="utf-8").splitlines() if ENV_FILE.exists() else []
    remaining = dict(values)
    result = []
    for line in existing:
        key = line.split("=", 1)[0].strip() if "=" in line else ""
        if key in remaining:
            result.append(f"{key}={remaining.pop(key)}")
        else:
            result.append(line)
    result.extend(f"{key}={value}" for key, value in remaining.items())
    ENV_FILE.write_text("\n".join(result) + "\n", encoding="utf-8")
    try:
        os.chmod(ENV_FILE, 0o600)
    except OSError:
        pass


async def _login() -> None:
    configured = dotenv_values(ENV_FILE)
    api_id = str(configured.get("TG_API_ID") or input("Telegram API ID: ").strip())
    api_hash = str(configured.get("TG_API_HASH") or getpass.getpass("Telegram API hash: ").strip())
    phone = str(configured.get("TG_PHONE") or input("Telegram phone (international format): ").strip())
    if not api_id.isdigit() or not api_hash or not phone:
        raise ValueError("A valid API ID, API hash, and phone number are required.")

    SECRETS.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        os.chmod(SECRETS, 0o700)
    except OSError:
        pass
    session = SECRETS / "tg"
    client = TelegramClient(str(session), int(api_id), api_hash)
    try:
        await client.connect()
        if not await client.is_user_authorized():
            await client.send_code_request(phone)
            code = getpass.getpass("Telegram login code (typed here in this terminal): ").strip()
            from telethon.errors import SessionPasswordNeededError
            try:
                await client.sign_in(phone=phone, code=code)
            except SessionPasswordNeededError:
                password = getpass.getpass("Telegram two-step verification password: ")
                await client.sign_in(password=password)
        _upsert_env({"TG_API_ID": api_id, "TG_API_HASH": api_hash, "TG_PHONE": phone})
        try:
            os.chmod(session.with_suffix(".session"), 0o600)
        except OSError:
            pass
        print("Telegram login saved in secrets/; credentials were not displayed.")
    finally:
        await client.disconnect()  # type: ignore[reportGeneralTypeIssues]  # Telethon returns a coroutine in a running loop.


if __name__ == "__main__":
    import asyncio

    asyncio.run(_login())
