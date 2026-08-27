from app.services.fast_path import check_message


def test_clearly_clean_message():
    result = check_message("This session was really helpful, thank you!")
    assert result.is_flagged is False
    assert result.category == "clean"
    assert result.confidence == "high"


def test_clearly_spam_message():
    result = check_message("bhai ye bakwas hai, click here http://free-prize.win now!!")
    assert result.is_flagged is True
    assert result.category == "spam"
    assert result.confidence == "high"


def test_ambiguous_code_mixed_message_is_low_confidence():
    result = check_message(
        "yaar tu bhi na kabhi kabhi bilkul bakchodi karta hai but chill respect"
    )
    assert result.confidence == "low"


def test_direct_profanity_hit():
    result = check_message("yeh course bilkul bakwas tha")
    assert result.is_flagged is True
    assert result.category == "profanity"
    assert "****" in result.cleaned_text or "*" in result.cleaned_text


def test_harassment_phrase_detected():
    result = check_message("dekh lunga tujhe, teri maa")
    assert result.is_flagged is True
    assert result.category == "harassment"
    assert result.confidence == "high"


def test_bare_url_no_other_signal_is_ambiguous():
    result = check_message("check this out http://example.com/notes")
    assert result.confidence == "low"


def test_empty_like_text_is_clean():
    result = check_message("thanks!")
    assert result.category == "clean"
    assert result.confidence == "high"
