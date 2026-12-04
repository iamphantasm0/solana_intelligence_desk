from app.domain.schemas import WalletActivity, WalletTag
from app.insights.wallet_profile import profile_read
from app.reports.narrative import advice_words

IDENTITY = ("whale", "insider", "bot", "sniper", "manipulator")


def activity(n: int = 12) -> WalletActivity:
    return WalletActivity(
        trades_7d=n,
        tokens_7d=2,
        pools_7d=2,
        buy_usd_7d=5000.0,
        sell_usd_7d=1200.0,
        net_usd_7d=3800.0,
    )


def tag(name: str, mint: str | None = "M", symbol: str | None = "JUP") -> WalletTag:
    return WalletTag(
        tag=name,  # type: ignore[arg-type]
        window="7d",
        evidence_count=3,
        evidence=["a", "b", "c"],
        subject_mint=mint,
        subject_symbol=symbol,
    )


def test_empty_wallet_has_one_fact() -> None:
    read = profile_read(activity(0), [])
    assert [s.kind for s in read] == ["fact"]


def test_every_tag_sentence_is_neutral_and_describes_observed_behaviour() -> None:
    tags = [
        tag("accumulator"),
        tag("distributor"),
        tag("frequent_trader", None, None),
        tag("large_trader", None, None),
        tag("early_entrant"),
    ]
    for t in tags:
        texts = [s.text for s in profile_read(activity(), [t])]
        assert advice_words(texts) == []
        assert not any(w in " ".join(texts).lower() for w in IDENTITY)
        assert any("In this window" in x for x in texts)


def test_at_most_three_tag_sentences_and_truncated_scope() -> None:
    tags = [tag("accumulator", f"M{i}", f"T{i}") for i in range(5)]
    read = profile_read(activity(), tags, truncated=True)
    assert len(read) == 4
    assert read[0].text.startswith("In the latest 100 trades")
