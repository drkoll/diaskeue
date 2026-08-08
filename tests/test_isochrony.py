from diaskeue.isochrony import fit, target_chars, predicted_overflow, speech_rate

def test_the_invariant_that_justifies_the_module():
    # 10s of English at ~15 chars/s ~= 150 chars. Spanish expands ~1.25x -> ~187 chars,
    # which at Spanish rate overflows the same 10s window. This is the whole thesis.
    assert predicted_overflow("x"*150, "en", "es") > 1.0
    literal = "x" * 187
    v = fit(literal, 10.0, "es")
    assert not v.fits and v.overflow_seconds > 0 and v.compression_needed > 1.0

def test_a_properly_filled_line_fits():
    assert fit("x" * 150, 10.0, "es").fits          # ~9.7s of a 10s window

def test_the_one_handed_bug_is_gone():
    # 100 chars of Spanish is 6.45s in a 10s window = 64% -> THREE AND A HALF SECONDS
    # of dead air under a moving mouth. The first version called this True.
    v = fit("x" * 100, 10.0, "es")
    assert not v.fits and v.state == "SHORT"
    assert v.underflow_seconds > 2.0 and v.expansion_needed > 1.0

def test_empty_is_dead_air_not_a_pass():
    v = fit("", 10.0, "es")
    assert not v.fits and v.state == "SHORT"        # the whole window is a hole

def test_both_directions_predict():
    from diaskeue.isochrony import predicted_ratio
    assert predicted_ratio("en", "es") > 1.0        # expansion  -> overflow risk
    assert predicted_ratio("es", "en") < 1.0        # contraction -> dead-air risk
    # EN->JA is duration-NEUTRAL, and that is arithmetic rather than luck: Japanese uses
    # ~60% of the characters and is spoken at ~60% of the rate (9.0 vs 15.0/s), so the two
    # cancel. This assertion originally read "< 1.0" and the code was right, not the test.
    assert abs(predicted_ratio("en", "ja") - 1.0) < 0.05
    assert predicted_ratio("en", "de") < predicted_ratio("en", "fr")   # de expands least
    assert abs(predicted_ratio("es", "es") - 1.0) < 1e-9

def test_absurd_input_refuses_rather_than_raising():
    assert fit("hola", 0, "es").fits is False          # no window admits nothing
    assert fit("hola", -5, "es").fits is False
    assert target_chars(0, "es") == 0

def test_assumptions_are_surfaced_not_hidden():
    v = fit("hola", 10.0, "es")
    assert v.rate_used == speech_rate("es")
    assert "chars/s" in v.verdict                       # the constant appears in the verdict

def test_cjk_rates_differ_sharply_from_latin():
    assert speech_rate("ja") < speech_rate("en")
    assert speech_rate("zh") < speech_rate("ja")
    assert target_chars(10.0, "zh") < target_chars(10.0, "es")

def test_language_NAMES_resolve_not_just_codes():
    # the live-run bug: "Spanish" sliced to "sp", missed the table, silently used 15.0
    from diaskeue.isochrony import normalize_lang
    assert normalize_lang("Spanish") == "es"
    assert speech_rate("Spanish") == speech_rate("es") == 15.5
    assert speech_rate("Japanese") == speech_rate("ja") == 9.0
    assert speech_rate("Chinese") == speech_rate("zh") == 7.0
    # and the ceiling actually changes, which is what would have silently broken a CJK dub
    assert target_chars(10.0, "Japanese") < target_chars(10.0, "Spanish")

def test_unknown_language_stays_visible_rather_than_disguised():
    from diaskeue.isochrony import normalize_lang
    assert normalize_lang("Klingon") == "kl"          # not silently mapped to a real one
    assert speech_rate("Klingon") == 15.0             # generic fallback, and it says so
