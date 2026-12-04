"""Telegram connector: searches PUBLIC channels on a watch list (read-only).

Telegram has no global search API, so you list the public channels to watch
(DRISHTI_TELEGRAM_CHANNELS or config/telegram_channels.json). Messages are read
by channel username; the account never joins, posts or reacts.

One-time setup:
  1. Get api_id and api_hash at https://my.telegram.org -> API development tools
  2. Put them in .env
  3. Run  python -m scripts.telegram_login   (creates a local session file)
Use a dedicated research account, never a personal one.
"""
import json
from datetime import datetime
from pathlib import Path

import httpx

from app.connectors.base import Connector, ConnectorError, RawItem, to_utc

CHANNELS_FILE = Path(__file__).resolve().parents[2] / "config" / "telegram_channels.json"


def watched_channels(settings) -> list[str]:
    chans = [c.strip().lstrip("@") for c in settings.telegram_channels.split(",") if c.strip()]
    if CHANNELS_FILE.exists():
        data = json.loads(CHANNELS_FILE.read_text(encoding="utf-8"))
        chans += [c.strip().lstrip("@") for c in data.get("channels", []) if c.strip()]
    return list(dict.fromkeys(chans))


def make_client(settings):
    """Separate function so tests can replace it with a fake client."""
    from telethon import TelegramClient          # imported lazily: optional dependency
    return TelegramClient(settings.telegram_session, int(settings.telegram_api_id), settings.telegram_api_hash)


class TelegramConnector(Connector):
    name = "telegram"
    access_note = "Telegram MTProto API (Telethon), public channels on a watch list, read-only."

    def available(self):
        s = self.settings
        if not (s.telegram_api_id and s.telegram_api_hash):
            return False, "DRISHTI_TELEGRAM_API_ID / API_HASH not set"
        if not watched_channels(s):
            return False, "no channels on the watch list"
        return True, ""

    async def search(self, client: httpx.AsyncClient, terms: list[str],
                     since: datetime, until: datetime, limit: int) -> list[RawItem]:
        since, until = to_utc(since), to_utc(until)
        tg = make_client(self.settings)
        await tg.connect()
        try:
            if not await tg.is_user_authorized():
                raise ConnectorError("Telegram not logged in: run  python -m scripts.telegram_login")
            out, seen, problems = [], set(), []
            for chan in watched_channels(self.settings):
                for term in [t for t in terms if not t.startswith("#")][:6]:
                    try:
                        # newest first, starting at the end of the case period
                        async for msg in tg.iter_messages(chan, search=term, offset_date=until, limit=limit):
                            if not msg.date or to_utc(msg.date) < since:
                                break
                            key = f"{chan}/{msg.id}"
                            if key in seen or not (msg.message or "").strip():
                                continue
                            seen.add(key)
                            out.append(RawItem(
                                platform_post_id=key, url=f"https://t.me/{chan}/{msg.id}",
                                author_id=str(msg.sender_id or chan), text=msg.message,
                                published_at=to_utc(msg.date), matched_query=term,
                                raw={"channel": chan, "id": msg.id, "date": msg.date.isoformat(),
                                     "text": msg.message, "views": getattr(msg, "views", None),
                                     "forwards": getattr(msg, "forwards", None),
                                     "has_media": bool(getattr(msg, "media", None)),
                                     "fwd_from": str(getattr(msg, "fwd_from", None) or "")}))
                    except ConnectorError:
                        raise
                    except Exception as e:      # one bad channel must not stop the rest
                        problems.append(f"{chan}: {e.__class__.__name__}")
                        break
            self.last_warnings = problems
            return out
        finally:
            await tg.disconnect()
