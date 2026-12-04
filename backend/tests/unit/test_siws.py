"""SIWS verifier: parity with the reference ``@solana/wallet-standard-util`` vectors, plus the
off-chain format rejections the reference does not implement."""

import base64
import json
from pathlib import Path
from typing import Any

import pytest
from nacl.signing import SigningKey

from app.auth.siws import (
    SignInFields,
    SignInInput,
    SignInOutput,
    create_sign_in_message_text,
    parse_sign_in_message,
    verify_sign_in,
)

VECTORS = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "siws_vectors.json").read_text(encoding="utf-8")
)
ALICE = SigningKey(bytes([1]) * 32)
ALICE_ADDRESS: str = VECTORS["keys"]["alice"]


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def server_input() -> SignInInput:
    vec = next(v for v in VECTORS["vectors"] if v["name"] == "valid_server_shape")
    return SignInInput.model_validate(vec["input"])


def signed_output(message: bytes, **extra: Any) -> SignInOutput:
    return SignInOutput.model_validate(
        {
            "account": {"address": ALICE_ADDRESS, "publicKey": b64(bytes(ALICE.verify_key))},
            "signedMessage": b64(message),
            "signature": b64(ALICE.sign(message).signature),
            **extra,
        }
    )


@pytest.mark.parametrize("vec", VECTORS["vectors"], ids=lambda v: v["name"])
def test_matches_reference_on_all_vectors(vec: dict[str, Any]) -> None:
    result = verify_sign_in(
        SignInInput.model_validate(vec["input"]), SignInOutput.model_validate(vec["output"])
    )
    assert result.ok is vec["expected"], result.code
    assert (result.code is None) is result.ok


def test_vectors_cover_the_required_cases() -> None:
    names = {v["name"] for v in VECTORS["vectors"]}
    assert len(names) >= 15
    assert {True, False} == {v["expected"] for v in VECTORS["vectors"]}
    assert VECTORS["reference"].startswith("@solana/wallet-standard-util@")


@pytest.mark.parametrize("case", VECTORS["messages"], ids=lambda c: c["name"])
def test_message_text_byte_identical_to_reference(case: dict[str, Any]) -> None:
    fields = SignInFields.model_validate(case["fields"])
    text = create_sign_in_message_text(fields)
    assert text.encode("utf-8") == case["text"].encode("utf-8")
    parsed = parse_sign_in_message(case["text"].encode("utf-8"))
    assert parsed is not None
    assert parsed.model_dump(by_alias=True, exclude_none=True) == case["parsed"]


def test_offchain_envelope_rejected_with_code() -> None:
    text = create_sign_in_message_text(SignInFields.model_validate(server_input().model_dump()))
    envelope = b"\xffsolana offchain" + bytes([0]) + bytes(32) + bytes([0, 1])
    envelope += bytes(ALICE.verify_key) + len(text).to_bytes(2, "little") + text.encode()
    result = verify_sign_in(server_input(), signed_output(envelope))
    assert not result.ok and result.code == "unsupported_message_format"


def test_offchain_format_flag_rejected_with_code() -> None:
    message = create_sign_in_message_text(
        SignInFields.model_validate(server_input().model_dump())
    ).encode()
    plain = verify_sign_in(server_input(), signed_output(message))
    assert plain.ok  # the same output without the flag verifies
    flagged = signed_output(
        message, signedMessageFormat={"kind": "offchainMessage", "messageVersion": 1}
    )
    result = verify_sign_in(server_input(), flagged)
    assert not result.ok and result.code == "unsupported_message_format"


def test_impersonation_with_own_key_rejected_as_address_mismatch() -> None:
    """BOB validly signs the canonical message naming ALICE and claims ALICE's address with his
    own public key: only the address/public-key binding stops a sign-in as ALICE."""
    bob = SigningKey(bytes([2]) * 32)
    message = create_sign_in_message_text(
        SignInFields.model_validate(server_input().model_dump())
    ).encode()
    attack = SignInOutput.model_validate(
        {
            "account": {"address": ALICE_ADDRESS, "publicKey": b64(bytes(bob.verify_key))},
            "signedMessage": b64(message),
            "signature": b64(bob.sign(message).signature),
        }
    )
    result = verify_sign_in(server_input(), attack)
    assert not result.ok and result.code == "address_mismatch"


def test_unparseable_message_rejected_with_code() -> None:
    result = verify_sign_in(server_input(), signed_output(b"hello world"))
    assert not result.ok and result.code == "unsupported_message_format"


def test_non_utf8_rejected_strictly() -> None:
    assert parse_sign_in_message(b"sid.example wants you\xff") is None


def test_successful_verify_returns_parsed_fields() -> None:
    message = create_sign_in_message_text(
        SignInFields.model_validate(server_input().model_dump())
    ).encode()
    result = verify_sign_in(server_input(), signed_output(message))
    assert result.ok and result.parsed is not None
    assert result.parsed.nonce == server_input().nonce


def test_malformed_base64_rejected() -> None:
    out = signed_output(b"x").model_copy(update={"signature": "not base64!"})
    result = verify_sign_in(server_input(), out)
    assert not result.ok and result.code == "invalid_output"
