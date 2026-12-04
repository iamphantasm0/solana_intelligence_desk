"""Server policy checks on a verified SIWS message, and the chainId setting."""

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.auth.policy import check_policy
from app.auth.siws import SignInFields, SignInInput
from app.config import VALID_SIWS_CHAIN_IDS
from tests.support import make_settings

ADDRESS = "AKnL4NNf3DGWZJS6cPknBuEGnVsV4A4m5tgebLHaRSZ9"
ISSUED = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
SETTINGS = make_settings(
    PUBLIC_DOMAIN="sid.example", PUBLIC_BASE_URL="https://sid.example", SIWS_CHAIN_ID="mainnet"
)


def stored() -> SignInInput:
    return SignInInput(
        domain="sid.example",
        address=ADDRESS,
        statement="Sign in.",
        uri="https://sid.example",
        version="1",
        chain_id="mainnet",
        nonce="A1b2C3d4E5f6G7h8",
        issued_at="2026-12-04T12:00:00.000Z",
        expiration_time="2026-12-04T12:05:00.000Z",
    )


def parsed(**changes: object) -> SignInFields:
    return SignInFields.model_validate({**stored().model_dump(), **changes})


def check(p: SignInFields, now: datetime = ISSUED + timedelta(seconds=10)) -> str | None:
    result = check_policy(stored(), p, now, settings=SETTINGS)
    assert result.ok is (result.code is None)
    return result.code


def test_matching_message_passes() -> None:
    assert check(parsed()) is None


def test_wrong_domain_rejected() -> None:
    assert check(parsed(domain="evil.example")) == "wrong_domain"


def test_wrong_uri_rejected() -> None:
    assert check(parsed(uri="https://evil.example")) == "wrong_uri"


def test_wrong_chain_rejected() -> None:
    assert check(parsed(chain_id="devnet")) == "wrong_chain"
    assert check(parsed(chain_id=None)) == "wrong_chain"


def test_wrong_version_rejected() -> None:
    assert check(parsed(version="2")) == "wrong_version"


def test_expired_rejected() -> None:
    assert check(parsed(), now=ISSUED + timedelta(minutes=5)) == "expired"
    assert check(parsed(), now=ISSUED + timedelta(minutes=6)) == "expired"
    assert check(parsed(), now=ISSUED + timedelta(minutes=4, seconds=59)) is None


def test_issued_at_must_equal_stored_and_not_be_in_future() -> None:
    assert check(parsed(issued_at="2026-12-04T12:00:01.000Z")) == "issued_at_mismatch"
    assert check(parsed(), now=ISSUED - timedelta(seconds=31)) == "issued_in_future"
    assert check(parsed(), now=ISSUED - timedelta(seconds=29)) is None


def test_unissued_optional_fields_rejected() -> None:
    assert check(parsed(not_before="2026-12-04T12:00:00.000Z")) == "unexpected_field"
    assert check(parsed(request_id="r1")) == "unexpected_field"
    assert check(parsed(resources=[])) == "unexpected_field"


def test_nonce_must_match_stored() -> None:
    assert check(parsed(nonce="Z9y8X7w6V5u4T3s2")) == "nonce_mismatch"


def test_stored_input_must_match_settings() -> None:
    # A nonce issued under other settings (e.g. before a redeploy) no longer passes.
    other = make_settings(
        PUBLIC_DOMAIN="other.example",
        PUBLIC_BASE_URL="https://sid.example",
        SIWS_CHAIN_ID="mainnet",
    )
    result = check_policy(stored(), parsed(), ISSUED, settings=other)
    assert result.code == "wrong_domain"


def test_chain_id_setting_must_be_in_grammar_set() -> None:
    assert VALID_SIWS_CHAIN_IDS == {
        "mainnet",
        "testnet",
        "devnet",
        "localnet",
        "solana:mainnet",
        "solana:testnet",
        "solana:devnet",
    }
    assert make_settings().SIWS_CHAIN_ID == "mainnet"
    for chain in VALID_SIWS_CHAIN_IDS:
        assert make_settings(SIWS_CHAIN_ID=chain).SIWS_CHAIN_ID == chain
    for bad in ("solana:localnet", "Mainnet", "mainnet ", "eip155:1", ""):
        with pytest.raises(ValidationError):
            make_settings(SIWS_CHAIN_ID=bad)
