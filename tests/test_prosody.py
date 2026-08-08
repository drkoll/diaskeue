from diaskeue.prosody import (count, detect_script, estimate_syllables_word, conservative,
                              Script, Rate, SYLLABLE_UNDER_BIAS)

def test_latin_aggregate_is_sound_even_though_words_are_not():
    truth = {"the":1,"hello":2,"table":2,"people":2,"beautiful":3,"computer":3,
             "banana":3,"america":4,"rhythm":2,"idea":3,"science":2,"quiet":2,
             "simple":2,"little":2,"apple":2,"orange":2,"queue":1,"eight":1}
    est = {w: estimate_syllables_word(w) for w in truth}
    exact = sum(1 for w in truth if est[w] == truth[w])
    assert exact < len(truth)                          # per-word is NOT reliable
    T, E = sum(truth.values()), sum(est.values())
    assert abs(E - T) / T < 0.12                       # aggregate is

def test_the_bias_runs_low_which_is_the_unsafe_direction():
    # a duration budget must not think a too-long line fits
    c = count("the quick brown fox jumps over the lazy dog")
    assert conservative(c) > c.value
    assert abs(conservative(c) - c.value * (1 + SYLLABLE_UNDER_BIAS)) < 1e-9

def test_cjk_is_not_run_through_the_latin_heuristic():
    # this is the whole reason the script gate exists: 1 vs 10 is not a calibration issue
    assert detect_script("ありがとうございます") == Script.KANA
    assert count("ありがとうございます").value == 10
    assert count("こんにちは").value == 5

def test_small_kana_carry_no_mora():
    assert count("きょう").value == 2          # kyo-u, not ki-yo-u
    assert count("がっこう").value == 4        # ga-k-ko-u

def test_chinese_is_one_character_one_syllable():
    c = count("你好")
    assert c.script == Script.HAN and c.value == 2 and c.certain

def test_japanese_kanji_refuses_a_POINT_but_still_BOUNDS_it():
    # the reading is genuinely unknown; the LENGTH is not. Silence would be safe and useless.
    c = count("東京に行きます")
    assert c.script == Script.KANJI_JA
    assert not c.certain                      # no reading dictionary — the point value is a guess
    assert c.lo < c.value < c.hi              # …but the interval is real information
    assert "reading" in c.why and "context" in c.why
    assert "UNCERTAIN" in c.word and "–" in c.word

def test_the_kanji_interval_is_arithmetically_right():
    from diaskeue.prosody import KANJI_MORA_MIN, KANJI_MORA_MAX
    c = count("東京に行きます")               # kanji 東京行 = 3 ; kana にきます = 4
    assert c.lo == 4 + 3 * KANJI_MORA_MIN     # 7
    assert c.hi == 4 + 3 * KANJI_MORA_MAX     # 13

def test_uncertain_counts_take_their_LONGEST_form_when_budgeting():
    c = count("東京に行きます")
    assert conservative(c) == float(c.hi)     # a dub must not assume the short reading

def test_korean_needs_no_dictionary_at_all():
    # Hangul encodes the syllable IN the block — the most compositional script ever designed
    for t, truth in [("안녕하세요", 5), ("한국어", 3), ("감사합니다", 5), ("서울", 2)]:
        c = count(t)
        assert c.script == Script.HANGUL and c.certain and c.value == truth
        assert conservative(c) == float(truth)   # exact: no safety margin needed

def test_exact_scripts_get_no_bias_margin():
    for t in ("こんにちは", "你好"):
        c = count(t)
        assert conservative(c) == float(c.value)

def test_pacing_and_articulation_are_different_questions():
    # 20 syllables in a 10s window, but only 5s of actual speech
    r = Rate(syllables=20, total_seconds=10.0, spoken_seconds=5.0)
    assert r.pacing == 2.0                    # fits the shot comfortably
    assert r.articulation == 4.0              # but must be said twice as fast
    assert abs(r.pause_ratio - 0.5) < 1e-9

def test_empty_and_absurd_refuse_rather_than_raising():
    assert count("").value == 0
    assert Rate(10, 0, 0).pacing == 0.0
    assert Rate(10, 0, 0).articulation == 0.0
    assert Rate(10, 5, 9).pause_ratio == 0.0  # spoken > total clamps, never negative

def test_hangul_decomposes_by_arithmetic_alone():
    from diaskeue.prosody import jamo
    s = jamo("값")
    assert (s.onset, s.nucleus, s.coda) == ("ㄱ", "ㅏ", "ㅄ") and s.closed and s.shape == "CVC"
    o = jamo("하")
    assert o.coda == "" and not o.closed and o.shape == "CV"
    assert jamo("A") is None and jamo("あ") is None

def test_closed_syllables_weigh_more_than_open_ones():
    from diaskeue.prosody import hangul_weight, CODA_LENGTHENING, count
    # 한국어: 한 CVC, 국 CVC, 어 CV
    assert count("한국어").value == 3                      # count stays EXACT
    assert hangul_weight("한국어") == 2 * CODA_LENGTHENING + 1.0
    # all-open weighs exactly its syllable count
    assert hangul_weight("하세요") == 3.0
    # and an all-closed line takes longer than an all-open one of the same length
    assert hangul_weight("한국") > hangul_weight("하세")

def test_the_exact_count_is_never_contaminated_by_the_estimate():
    from diaskeue.prosody import count, hangul_weight
    c = count("한국어")
    assert c.certain and c.value == 3          # exact
    assert hangul_weight("한국어") != c.value   # approximate, and kept separate

def test_hebrew_unpointed_is_bounded_like_kanji_not_refused():
    c = count("שלום")
    assert c.script == Script.HEBREW
    assert not c.certain                       # an abjad writes no vowels
    assert c.lo <= 2 <= c.hi                   # true answer (sha-lom) inside the interval
    assert "abjad" in c.why

def test_hebrew_POINTED_is_exact_because_the_vowels_are_written():
    c = count("שָׁלוֹם")                          # with niqqud
    assert c.script == Script.HEBREW and c.certain

def test_the_measured_bound_actually_contains_the_truth():
    for word, syl in [("שלום",2),("כתב",2),("ספר",2),("מלך",2),("תורה",2),("ישראל",3),("דבר",2)]:
        c = count(word)
        assert c.lo <= syl <= c.hi, f"{word}: {syl} outside {c.lo}-{c.hi}"

def test_hebrew_budgets_conservatively():
    c = count("שלום")
    assert conservative(c) == float(c.hi)

def test_greek_closed_diphthong_rule_is_exact_on_a_real_sample():
    # eight diphthongs (αι ει οι υι αυ ευ ηυ ου); anything else adjacent is hiatus
    for t, syl in [("φιλοσοφία",5),("λόγος",2),("ἀγάπη",3),("θεός",2),("κατάβασις",4),
                   ("ἄνθρωπος",3),("εἰρήνη",3),("ἀλήθεια",4),("σοφία",3),("κύριος",3),
                   ("οὐρανός",3),("πνεῦμα",2)]:
        assert count(t).value == syl, f"{t}: expected {syl}, got {count(t).value}"

def test_greek_is_detected_at_all():
    # it used to fall through to UNKNOWN and return 0 — Greek is above the Latin range
    assert count("λόγος").script == Script.GREEK

def test_romanian_diacritics_are_vowels():
    # "aeiouy" is an English-only vowel set; adevăr read 2 instead of 3
    for t, syl in [("adevăr",3),("lumină",3),("cuvânt",2),("dragoste",3)]:
        assert count(t).value == syl, f"{t}: got {count(t).value}"

def test_silent_e_is_ENGLISH_orthography_not_a_property_of_the_alphabet():
    # dragoste is dra-gos-te: Romanian pronounces its final -e. One alphabet, opposite rules,
    # so the SCRIPT cannot decide it — the language must.
    assert count("dragoste").value == 3               # no lang given -> rule skipped
    assert count("dragoste", "ro").value == 3
    assert count("make", "en").value == 1             # English: silent
    assert count("make").value == 2                   # unknown: over-counts, the SAFE direction

def test_hebrew_is_labelled_syllables_not_mora():
    assert "syllables" in count("שלום").word
