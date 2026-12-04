"""Server policy for a verified SIWS message: the checks the reference ``verifySignIn`` leaves
to the application (expected domain, uri, chain and version, freshness, nonce binding)."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from app.auth.siws import SignInFields, SignInInput
from app.config import Settings, get_settings

SIWS_VERSION = "1"
CLOCK_SKEW = timedelta(seconds=30)


@dataclass(frozen=True)
class PolicyResult:
    ok: bool
    code: str | None = None


def _fail(code: str) -> PolicyResult:
    return PolicyResult(ok=False, code=code)


def _ts(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def check_policy(
    stored: SignInInput,
    parsed: SignInFields,
    now: datetime,
    *,
    settings: Settings | None = None,
) -> PolicyResult:
    """``stored`` is the input the server issued (read back from Redis), ``parsed`` the fields of
    the message the wallet signed. Both the stored input and the message must match the current
    settings, so a nonce issued under other settings stops working."""
    s = settings or get_settings()
    for value in (stored.domain, parsed.domain):
        if value != s.PUBLIC_DOMAIN:
            return _fail("wrong_domain")
    for value in (stored.uri, parsed.uri):
        if value != s.PUBLIC_BASE_URL:
            return _fail("wrong_uri")
    for value in (stored.chain_id, parsed.chain_id):
        if value != s.SIWS_CHAIN_ID:
            return _fail("wrong_chain")
    for value in (stored.version, parsed.version):
        if value != SIWS_VERSION:
            return _fail("wrong_version")
    if not stored.nonce or parsed.nonce != stored.nonce:
        return _fail("nonce_mismatch")

    if parsed.issued_at != stored.issued_at:
        return _fail("issued_at_mismatch")
    issued_at = _ts(parsed.issued_at)
    expires_at = _ts(parsed.expiration_time)
    if issued_at is None or expires_at is None or parsed.expiration_time != stored.expiration_time:
        return _fail("invalid_time")
    if issued_at > now + CLOCK_SKEW:
        return _fail("issued_in_future")
    if now >= expires_at:
        return _fail("expired")

    # Optional fields the server did not issue must not appear in the signed message.
    if (
        (parsed.not_before is not None and parsed.not_before != stored.not_before)
        or (parsed.request_id is not None and parsed.request_id != stored.request_id)
        or (parsed.resources is not None and parsed.resources != stored.resources)
    ):
        return _fail("unexpected_field")
    not_before = _ts(parsed.not_before)
    if not_before is not None and now < not_before:
        return _fail("not_yet_valid")
    return PolicyResult(ok=True)
