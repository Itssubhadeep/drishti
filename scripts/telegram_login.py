"""One-time Telegram login. Creates the session file used by the Telegram connector.

  python -m scripts.telegram_login

Telegram sends a code to the account's Telegram app; type it here.
Use a dedicated research account. Keep the .session file secret (it is in .gitignore).
"""
from scripts import utf8_console
import asyncio

from app.config import get_settings


async def main():
    utf8_console()
    s = get_settings()
    if not (s.telegram_api_id and s.telegram_api_hash):
        raise SystemExit("Set DRISHTI_TELEGRAM_API_ID and DRISHTI_TELEGRAM_API_HASH in .env first "
                         "(get them at https://my.telegram.org -> API development tools).")
    from telethon import TelegramClient
    client = TelegramClient(s.telegram_session, int(s.telegram_api_id), s.telegram_api_hash)
    await client.start()                 # asks for phone number and login code
    me = await client.get_me()
    print(f"Logged in as {me.first_name} (id hidden). Session saved to {s.telegram_session}.session")
    await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
