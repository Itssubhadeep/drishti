"""Registry of source connectors. Add a new source by writing a Connector and listing it here."""
from app.config import Settings
from app.connectors.base import Connector
from app.connectors.bluesky import BlueskyConnector
from app.connectors.gdelt import GdeltConnector
from app.connectors.hackernews import HackerNewsConnector
from app.connectors.rss import RssConnector
from app.connectors.telegram import TelegramConnector
from app.connectors.youtube import YouTubeConnector

ALL_CONNECTORS: list[type[Connector]] = [
    YouTubeConnector,
    TelegramConnector,
    GdeltConnector,
    RssConnector,          # redundant news source in case GDELT is rate-limited
    BlueskyConnector,
    HackerNewsConnector,
    # Later: MastodonConnector, DevToConnector
]


def build(settings: Settings, only: list[str] | None = None) -> list[Connector]:
    conns = [c(settings) for c in ALL_CONNECTORS]
    return [c for c in conns if only is None or c.name in only]
