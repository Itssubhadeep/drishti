"""Privacy layer: pseudonymise account identifiers at ingestion.

Raw handles are never stored. Each author becomes  usr_<12 hex>  computed with
HMAC-SHA256(secret_key, "platform:author_id").

Why HMAC and not plain SHA-256?  Handles are guessable. With a plain hash anyone
could hash a list of known handles and match them. With a secret key, only the
holder of the key (an authorised supervisor) can confirm a match.
"""
import hashlib
import hmac

from app.config import get_settings


def pseudonymise(platform: str, author_id: str, key: str | None = None) -> str:
    if not author_id:
        return "usr_unknown"
    secret = (key if key is not None else get_settings().pseudonym_key).encode()
    msg = f"{platform.lower()}:{author_id.strip().lower()}".encode()
    return "usr_" + hmac.new(secret, msg, hashlib.sha256).hexdigest()[:12]


def matches(platform: str, candidate_author: str, author_hash: str, key: str | None = None) -> bool:
    """Supervisor check: does this known account correspond to a stored hash?"""
    return hmac.compare_digest(pseudonymise(platform, candidate_author, key), author_hash)
