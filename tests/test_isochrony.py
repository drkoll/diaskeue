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


# ── prosodic fit: the wire from prosody into the clock ──────────────────────────────────

from diaskeue.isochrony import (fit_prosodic, syllable_rate, target_syllables, Verdict)
from diaskeue.prosody import count, detect_script, Script


def test_characters_are_a_bad_clock():
    """'strength' is 8 chars / 1 syllable; 'idea' is 4 chars / 3-ish. A char model prices
    them in the opposite order from how long they take to say."""
    s_chars, i_chars = fit("strength", 1.0, "en"), fit("idea", 1.0, "en")
    s_syll, i_syll = fit_prosodic("strength", 1.0, "en"), fit_prosodic("idea", 1.0, "en")
    assert s_chars.est_seconds > i_chars.est_seconds      # characters say strength is longer
    assert s_syll.est_seconds < i_syll.est_seconds        # syllables say the opposite
    assert s_syll.count.value == 1


def test_pure_kanji_needs_the_language_to_be_decided():
    """日本語学校 is にほんごがっこう — 8 mora. Under the Han rule it read 5, CERTAIN: a 60%
    underestimate reported as exact. The glyphs cannot settle it; only the caller can."""
    assert detect_script("日本語学校") == Script.HAN
    assert detect_script("日本語学校", "ja") == Script.KANJI_JA
    assert detect_script("日本語学校", "zh") == Script.HAN
    zh, ja = count("日本語学校", "zh"), count("日本語学校", "ja")
    assert zh.certain and zh.value == 5
    assert not ja.certain
    assert ja.lo <= 8 <= ja.hi          # the TRUE answer lies inside the honest bound


def test_uncertain_count_yields_uncertain_verdict():
    """A straddling interval must not be resolved into a guess."""
    r = fit_prosodic("日本語学校", 0.9, "ja")
    assert r.state == Verdict.UNCERTAIN
    assert not r.decided and not r.fits
    assert r.lo_seconds < 0.9 < r.hi_seconds


def test_uncertain_count_still_decides_when_the_whole_interval_lands():
    """UNCERTAIN is for straddles only. If EVERY reading overflows, that is LONG, and if
    every reading leaves a hole, that is SHORT — the bound is information, not paralysis."""
    assert fit_prosodic("日本語学校", 0.2, "ja").state == Verdict.LONG
    assert fit_prosodic("日本語学校", 3.0, "ja").state == Verdict.SHORT
    assert fit_prosodic("日本語学校", 0.2, "ja").decided


def test_prosodic_fit_is_crashproof():
    for bad in (0, -1, None):
        assert fit_prosodic("hola", bad, "es").state == Verdict.LONG
    assert fit_prosodic("", 5.0, "en").state == Verdict.SHORT
    assert fit_prosodic("", 5.0, "en").fits is False


def test_target_syllables_beats_target_chars_as_an_instruction():
    assert target_syllables(3.0, "es") > 0
    assert target_syllables(0, "es") == 0
    assert syllable_rate("japanese") == syllable_rate("ja")


# ── transcreate's selection and repair, tested without a model ──────────────────────────

from diaskeue import transcreate as tc


def _fake(responses):
    """Replay a fixed list of candidate lines in place of the model."""
    it = iter(responses)
    return lambda prompt, model, endpoint, timeout: next(it, "")


def test_best_candidate_is_nearest_the_band_not_the_shortest(monkeypatch):
    """Ranking by duration optimised toward dead air: a tiny line beat a nearly-right one."""
    monkeypatch.setattr(tc, "_ask", _fake(["Hi.", "Buenos dias a todos ustedes hoy aqui", "Hi.", "Hi."]))
    r = tc.transcreate("Good morning everyone here today", "es", 3.0, model="x", max_attempts=4)
    assert r.text != "Hi."          # the near-miss must win over the tiny one


def test_a_short_candidate_is_told_to_expand_not_shorten(monkeypatch):
    """The repair must match the fault. A SHORT line previously got 'shorten by 1.00x'."""
    seen = []
    def spy(prompt, model, endpoint, timeout):
        seen.append(prompt)
        return "Hola."
    monkeypatch.setattr(tc, "_ask", spy)
    tc.transcreate("Good morning everyone here today", "es", 6.0, model="x", max_attempts=2)
    assert len(seen) >= 2
    assert "EXPAND" in seen[1]
    assert "too long" not in seen[1]


def test_zero_budget_refuses_rather_than_raises(monkeypatch):
    monkeypatch.setattr(tc, "_ask", _fake(["whatever"]))
    r = tc.transcreate("x", "es", 0, model="x")
    assert not r.fits and r.error
