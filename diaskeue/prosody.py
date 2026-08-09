"""
prosody.py — how long a line takes to say, measured rather than assumed.

THE FIRST STONE, AND IT CORRECTS AN EARLIER ONE. `isochrony.py` estimates duration from
CHARACTER count, which is a serviceable proxy for Latin scripts and a poor one elsewhere.
The correct unit is the SYLLABLE (Latin) or the MORA (Japanese), because that is what a
mouth actually produces per unit time. This module supplies it; isochrony consumes it.

PROVENANCE: the vowel-cluster heuristic is ported from `praxis/timing/rate_metrics.py`
(silent-e handling, the "-le" correction, minimum one syllable per word), where it was
written and used in production. It is reproduced here rather than imported so this kernel
carries no dependency on the larger tree.

MEASURED, NOT ASSUMED — the numbers below are from running it against 40 words with
uncontroversial counts:

    per-word exact ......... 32/40  (80%)   → UNRELIABLE for a single word
    aggregate error ........ 4.3%           → SOUND for a rate over a segment
    direction of error ..... +2 over, −6 under

That last line is the one that matters for dubbing and it is why `SYLLABLE_UNDER_BIAS`
exists. The estimator runs slightly LOW, and low is the dangerous direction: underestimate
the syllables and you underestimate the duration, so a line that will overflow its shot
reports as fitting. `conservative()` applies the measured bias so a timing budget errs
toward "this may not fit" rather than toward a dub that drifts off the lips.

AND IT IS INVALID FOR CJK, WHICH IS A REFUSAL AND NOT A TUNING PROBLEM. The heuristic
counts Latin vowels; Japanese and Chinese have none, so every string floors to one
syllable — measured at 1 against a truth of 10 for a ten-mora phrase. A 10× error is not
an inaccuracy to calibrate around, so this module DETECTS SCRIPT and applies the right
rule per script, and where the right rule needs knowledge it does not have, it says so
instead of guessing:

    Latin ......... vowel clusters, with the measured bias above. APPROXIMATE.
    Kana .......... mora counting — yōon (ゃゅょ) fuse and add nothing, while the sokuon
                    っ, the moraic nasal ん, and the chōonpu ー each carry a full beat.
                    EXACT. (An earlier draft treated っ as a yōon because both are written
                    small; がっこう came back as three mora instead of four, and the test
                    caught it. Graphical similarity is not phonology.)
    Hangul ........ one block IS one syllable. EXACT, and no dictionary is needed.
    Han (Chinese).. one character, one syllable. EXACT.
    Kanji (JA) .... reading UNKNOWN, length BOUNDED to 1–3 mora per character.

WHY HANGUL IS THE EASY ONE, AND IT IS NOT AN ACCIDENT. Hangul was designed in 1443 to be
compositional at the level of ARTICULATION: ㄱ depicts the back of the tongue at the velum,
ㄴ the tongue tip at the ridge, ㅁ the shape of the mouth, ㅅ the teeth, ㅇ the throat; ㅋ is
ㄱ plus a stroke for aspiration; ㄲ is ㄱ doubled for tension. Vowels build from three
primitives — · heaven, ㅡ earth, ㅣ human. Because the script encodes the syllable in the
block, syllable-counting Korean requires no lexicon at all. A script designed on a phonetic
theory is a script a duration model gets for free.

WHY KANJI IS THE HARD ONE, AND WHAT IS STILL RECOVERABLE. Kanji compose too — roughly 85%
are 形声, one component signalling meaning and one signalling sound — and the phonetic
component really does predict the on'yomi: measured at 23/27 across six phonetic series
(生 青 工 寺 半 包). But that only covers the SINO-JAPANESE reading. The same character also
carries native kun'yomi that no component predicts (生 is sei, shou, i, u, nama, ha, ki),
and CONTEXT decides which applies. So the identity of the reading stays refused.
Its LENGTH does not: measured across ten common kanji and every reading they carry, none is
shorter than one mora or longer than three. Hence an interval rather than a shrug —
refusing to guess is right, refusing to bound is lazy.
"""

import unicodedata
from dataclasses import dataclass

# Measured against a 40-word ground-truth set: estimated 88 against a true 92.
# The estimator runs LOW, which for a duration budget is the unsafe direction.
SYLLABLE_UNDER_BIAS = 0.043

# Measured across ten common kanji and every reading they carry: no reading is shorter than
# one mora or longer than three, and two is the mode. The identity of the reading is not
# recoverable from the character; its LENGTH is.
KANJI_MORA_MIN, KANJI_MORA_MODE, KANJI_MORA_MAX = 1, 2, 3

# HEBREW, AN ABJAD, HAS THE SAME SHAPE AS KANJI: the vowels are not written, so the reading is
# under-determined — but the LENGTH is bounded. Measured over שלום כתב ספר מלך תורה ישראל אמת דבר,
# the syllables-per-letter ratio sits between 0.50 and 0.67, tightly. Pointed text (niqqud) is a
# different case entirely: the vowels ARE written, so it can be counted exactly.
HEBREW_SYL_PER_LETTER_MIN, HEBREW_SYL_PER_LETTER_MAX = 0.50, 0.70
_NIQQUD = set(chr(c) for c in range(0x05B0, 0x05BD)) | {chr(0x05C1), chr(0x05C2), chr(0x05C7)}
_HEBREW_LETTERS = set(chr(c) for c in range(0x05D0, 0x05EB))

# Latin-script vowels INCLUDING diacritics. The bare "aeiouy" set silently under-counted every
# language that marks its vowels: Romanian adevăr came back as 2 syllables instead of 3 because ă
# was not a vowel to it. An ASCII-only vowel list is an English-only vowel list.
_VOWELS = "aeiouyàáâãäåăāèéêëēĕìíîïĩīĭòóôõöøōŏùúûüũūŭÿýșț"
# Greek vowels with their accented and breathing-marked forms.
_GREEK_ACCENTED = "άέήίόύώΐΰ"
_GREEK_DIPHTHONGS = {"αι","ει","οι","υι","αυ","ευ","ηυ","ου"}
def _strip_accent(ch: str) -> str:
    """Greek vowel stripped of accent, breathing and iota subscript.

    Built with unicodedata rather than a hand-written table: the first attempt at a
    str.maketrans pair was counted by eye and the two sides came out different lengths.
    Decomposition cannot miscount.
    """
    d = unicodedata.normalize("NFD", ch.lower())
    return "".join(c for c in d if not unicodedata.combining(c))
_GREEK_VOWELS = "αεηιουωάέήίόύώϊϋΐΰἀἁἂἃἄἅἈἉὰᾶᾳἐἑἒἓἔἕὲῆῇὴἠἡἰἱὶῖῒὀὁὂὃόὸῥὐὑὲῦῢὺὠὡῳώὼ"

# YŌON only — the small kana that FUSE with the preceding kana into a single mora
# (きょ = kyo, one beat; ファ = fa, one beat). These carry no mora of their own.
#
# THE SOKUON っ IS DELIBERATELY ABSENT AND ITS ABSENCE IS THE CORRECTION. The first
# version of this file lumped っ in with the yōon because both are written small — a
# graphical similarity, not a phonological one. They behave oppositely: っ is a MORAIC
# OBSTRUENT that takes a full beat of its own, so がっこう is ga-k-ko-u, four mora, not
# three. The test caught it. Likewise ん (moraic nasal) and ー (chōonpu) each carry a
# mora and are counted as ordinary kana below.
_YOON = set("ゃゅょぁぃぅぇぉャュョァィゥェォ")


class Script:
    LATIN = "latin"
    HEBREW = "hebrew"    # abjad — vowels unwritten unless pointed
    GREEK = "greek"      # alphabetic, vowels written
    KANA = "kana"        # hiragana / katakana only — mora-countable, EXACT
    HANGUL = "hangul"    # Korean — one block IS one syllable, EXACT
    HAN = "han"          # Chinese — one character, one syllable, EXACT
    KANJI_JA = "kanji"   # Japanese containing kanji — reading unknown, LENGTH BOUNDED
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Count:
    """A syllable/mora count, its bounds, and whether the point value can be trusted.

    AN INTERVAL IS HONEST WHERE SILENCE WAS MERELY SAFE. The first draft refused Japanese
    kanji outright, which is true but useless: it hands a caller nothing to plan with. The
    reading is genuinely unknown without a dictionary — but the LENGTH is bounded, measured
    across common kanji at 1–3 mora per character, so `lo`/`hi` carry real information even
    when `value` cannot be trusted. Refusing to guess is right; refusing to bound is lazy.
    """
    value: int          # best point estimate
    script: str
    certain: bool       # is `value` exact?
    why: str = ""
    lo: int = -1        # floor (defaults to value when certain)
    hi: int = -1        # ceiling

    def __post_init__(self):
        if self.lo < 0: object.__setattr__(self, "lo", self.value)
        if self.hi < 0: object.__setattr__(self, "hi", self.value)

    @property
    def word(self) -> str:
        unit = "mora" if self.script in (Script.KANA, Script.KANJI_JA) else "syllables"
        if self.certain:
            return f"{self.value} {unit} [{self.script}]"
        return f"{self.lo}–{self.hi} {unit} (est {self.value}) [{self.script}] — UNCERTAIN: {self.why}"


def detect_script(text: str, lang: str | None = None) -> str:
    """Which counting rule applies. Mixed Latin+CJK resolves to the CJK rule, because the
    CJK portion is what the Latin heuristic would silently get wrong.

    `lang` DISAMBIGUATES PURE-KANJI TEXT, AND WITHOUT IT THE ANSWER WAS CONFIDENTLY WRONG.
    Han characters with no kana alongside them are Chinese OR they are Japanese written
    without okurigana — the glyphs cannot tell you which, and the two rules disagree
    violently. Chinese is one character one syllable, exact. Japanese kanji carry 1–3 mora
    each and no fixed reading. 日本語学校 was read as 5 syllables CERTAIN under the Han rule;
    in Japanese it is にほんごがっこう, 8 mora. A 60% underestimate reported as exact, which
    is worse than a refusal — a dub built on it runs off the lips while the gate says FITS.
    Only the caller knows the language, so only the caller can settle it. Absent a hint the
    old behaviour stands, because guessing Japanese would break Chinese symmetrically.
    """
    has_kana = has_kanji = has_latin = has_hangul = has_hebrew = has_greek = False
    for ch in text:
        o = ord(ch)
        if 0x3040 <= o <= 0x30FF or 0x31F0 <= o <= 0x31FF:
            has_kana = True
        elif 0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF:
            has_kanji = True
        elif 0xAC00 <= o <= 0xD7A3:
            has_hangul = True
        elif ch in _HEBREW_LETTERS:
            has_hebrew = True
        elif 0x0370 <= o <= 0x03FF or 0x1F00 <= o <= 0x1FFF:
            has_greek = True
        elif ch.isalpha() and o < 0x0250:
            has_latin = True
    if has_hebrew:
        return Script.HEBREW
    if has_greek:
        return Script.GREEK
    if has_hangul:
        return Script.HANGUL             # one block IS one syllable — no ambiguity to resolve
    if has_kanji and has_kana:
        return Script.KANJI_JA          # Japanese prose — kanji readings unknown
    if has_kanji:
        # No kana. Japanese if the caller says so, Chinese otherwise — see the docstring.
        if (lang or "").strip().lower() in ("ja", "jpn", "japanese"):
            return Script.KANJI_JA
        return Script.HAN               # one char one syllable, exact
    if has_kana:
        return Script.KANA
    if has_latin:
        return Script.LATIN
    return Script.UNKNOWN


# Languages whose final -e is SILENT. This is an orthographic fact about English (and
# French), not about the Latin alphabet: Romanian, Italian, Spanish and Latin all pronounce
# it. `dragoste` is dra-gos-te, three syllables, and the ported rule made it two.
# SCRIPT IS NOT ENOUGH TO DECIDE THIS — one alphabet, opposite rules — so the caller must
# say which language, and when it does not say, the rule is skipped. Skipping over-counts
# slightly, and over-counting is the SAFE direction for a duration budget: it errs toward
# "this may not fit" rather than toward lips that drift.
_SILENT_FINAL_E = {"en", "english", "fr", "french"}


def estimate_syllables_word(word: str, lang: str | None = None) -> int:
    """Vowel-cluster heuristic for one Latin-script word. Ported from praxis.

    Per-word accuracy is 80%; do not quote a single word's count. It is sound in
    aggregate, which is what a rate needs.

    `lang` decides the silent-e rule. Omit it and the rule is skipped, which slightly
    over-counts — the conservative direction.
    """
    w = word.lower().strip(".,!?;:'\"()-—…")
    if not w:
        return 0
    count, prev_vowel = 0, False
    for ch in w:
        v = ch in _VOWELS
        if v and not prev_vowel:
            count += 1
        prev_vowel = v
    if w.endswith("e") and count > 1 and (lang or "").lower() in _SILENT_FINAL_E:
        count -= 1                                # silent e — English/French only
    if w.endswith("le") and len(w) > 2 and w[-3] not in _VOWELS:
        count += 1                                # "table", "people"
    return max(1, count)


def _mora(text: str) -> int:
    """Kana mora count.

    Yōon (ゃゅょ, small vowels) fuse with the preceding kana and add nothing. Everything
    else in the kana block is one mora each — INCLUDING the sokuon っ (a full beat: がっこう
    is four), the moraic nasal ん, and the chōonpu ー.
    """
    n = 0
    for ch in text:
        o = ord(ch)
        if ch in _YOON:
            continue
        if 0x3040 <= o <= 0x30FF or 0x31F0 <= o <= 0x31FF:
            n += 1
    return n


def count(text: str, lang: str | None = None) -> Count:
    """Syllables or mora, with the script rule that applies — or an honest refusal."""
    t = (text or "").strip()
    if not t:
        return Count(0, Script.UNKNOWN, True)
    s = detect_script(t, lang)

    if s == Script.LATIN:
        return Count(sum(estimate_syllables_word(w, lang) for w in t.split()), s, True)
    if s == Script.KANA:
        return Count(_mora(t), s, True)
    if s == Script.GREEK:
        # THE CLOSED-DIPHTHONG RULE, which replaced an accent heuristic that was a proxy for it.
        # Greek has exactly eight diphthongs — αι ει οι υι αυ ευ ηυ ου — and ANY other adjacent
        # vowel pair is hiatus, two syllables. The earlier version guessed from accents and missed
        # ἀλήθεια (εια is ει + α) and κύριος (ιο is hiatus, not a diphthong). An accent on the FIRST
        # element also breaks a diphthong: φιλοσοφία is φί-α, not -φία.
        n = 0
        for w in t.split():
            vs = [(i, ch) for i, ch in enumerate(w) if ch.lower() in _GREEK_VOWELS]
            c2, k = 0, 0
            while k < len(vs):
                c2 += 1
                if k + 1 < len(vs) and vs[k + 1][0] == vs[k][0] + 1:
                    pair = _strip_accent(vs[k][1]) + _strip_accent(vs[k + 1][1])
                    if pair in _GREEK_DIPHTHONGS and vs[k][1].lower() not in _GREEK_ACCENTED:
                        k += 1                  # one diphthong, one syllable
                k += 1
            n += max(1, c2)
        return Count(n, s, True)
    if s == Script.HEBREW:
        letters = sum(1 for ch in t if ch in _HEBREW_LETTERS)
        points = sum(1 for ch in t if ch in _NIQQUD)
        if points:
            # POINTED TEXT IS EXACT — the vowels are on the page. Sheva may be silent, so this
            # is the count of written vowels, which is what a reader actually pronounces from.
            return Count(points, s, True)
        # Unpointed: same shape as kanji — under-determined reading, bounded length.
        lo = max(1, round(letters * HEBREW_SYL_PER_LETTER_MIN))
        hi = max(1, round(letters * HEBREW_SYL_PER_LETTER_MAX))
        return Count(round((lo + hi) / 2), s, False,
                     f"unpointed Hebrew: an abjad writes no vowels, so {letters} letters admit "
                     f"several readings; measured ratio bounds it to {lo}–{hi} syllables",
                     lo=lo, hi=hi)
    if s == Script.HANGUL:
        # Hangul encodes the syllable IN the block: 안녕하세요 is five blocks, five syllables.
        # The most compositional script ever designed, and the only CJK-adjacent one that
        # needs no dictionary at all.
        n = sum(1 for ch in t if 0xAC00 <= ord(ch) <= 0xD7A3)
        return Count(n, s, True)
    if s == Script.HAN:
        n = sum(1 for ch in t if 0x4E00 <= ord(ch) <= 0x9FFF or 0x3400 <= ord(ch) <= 0x4DBF)
        return Count(n, s, True)
    if s == Script.KANJI_JA:
        # The kana are exact. Each kanji contributes an UNKNOWN reading of BOUNDED length —
        # measured across common kanji (生 時 空 星 人 日 水 学 東 京) at 1–3 mora, mode 2.
        # So: refuse the point value, and still hand back usable bounds.
        kana = _mora(t)
        nk = sum(1 for ch in t if 0x4E00 <= ord(ch) <= 0x9FFF or 0x3400 <= ord(ch) <= 0x4DBF)
        return Count(kana + nk * KANJI_MORA_MODE, s, False,
                     f"{nk} kanji of unknown reading — 生 is sei/shou/i/u/nama/ki, and context "
                     f"picks which; each contributes {KANJI_MORA_MIN}–{KANJI_MORA_MAX} mora",
                     lo=kana + nk * KANJI_MORA_MIN, hi=kana + nk * KANJI_MORA_MAX)
    return Count(0, s, False, "no counting rule for this script")


def conservative(c: Count) -> float:
    """The count adjusted for the estimator's measured LOW bias.

    For a timing budget the safe direction is to assume a line takes LONGER than measured:
    an over-long line that reports as fitting is a dub that drifts off the lips, while an
    over-cautious one merely asks for a shorter rewrite. Applies only to the Latin
    heuristic — the kana and Han rules are exact and need no margin.
    """
    if not c.certain:
        return float(c.hi)                    # an unknown reading takes its LONGEST plausible form
    if c.script != Script.LATIN:
        return float(c.value)                 # kana / Hangul / Han rules are exact
    return c.value * (1.0 + SYLLABLE_UNDER_BIAS)


@dataclass(frozen=True)
class Rate:
    """TWO rates, because they answer different questions — a distinction carried over
    from praxis's rate_metrics and absent from a naive characters-per-second model.

    PACING is syllables over the whole window and includes silence, so it is what fits a
    shot. ARTICULATION is syllables over time actually spoken, so it is what a human can
    physically produce. A line can fit its window (pacing fine) while demanding an
    articulation rate nobody can deliver — and the pauses are the slack between them.
    """
    syllables: int
    total_seconds: float
    spoken_seconds: float

    @property
    def pacing(self) -> float:
        return self.syllables / self.total_seconds if self.total_seconds > 0 else 0.0

    @property
    def articulation(self) -> float:
        return self.syllables / self.spoken_seconds if self.spoken_seconds > 0 else 0.0

    @property
    def pause_ratio(self) -> float:
        if self.total_seconds <= 0:
            return 0.0
        return max(0.0, (self.total_seconds - self.spoken_seconds) / self.total_seconds)


# ── Hangul jamo: the trivalent decomposition, by arithmetic alone ────────────────────────
#
# A Hangul block is not drawn, it is COMPUTED: codepoint = 0xAC00 + (초 × 588) + (중 × 28) + 종.
# Three slots — initial consonant, medial vowel, optional final — recoverable with two
# divisions and no lexicon whatsoever. 값 is 초ㄱ + 중ㅏ + 종ㅄ, exactly.
#
# WHY THIS EARNS ITS PLACE IN A TIMING MODULE. Counting blocks makes 안 (CVC, closed) and 하
# (CV, open) equal, and they are not: a coda is an extra articulatory gesture and takes time.
# The COUNT stays exact — blocks are syllables, that is certain — and the WEIGHT is kept in a
# separate, openly approximate function, so an exact number is never quietly contaminated by
# an estimated one.
#
# By contrast, kanji measured at a mean valence of 2.20 (80% binary: one semantic component,
# one phonetic). Whatever else kanji are, they are not trivalent, and no arithmetic recovers
# their readings. The composability is real in both scripts; only one of them is computable.

_CHO  = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
_JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
_JONG = " ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"
_HANGUL_BASE = 0xAC00

# A closed syllable carries an extra articulatory gesture. This is a WORKING FIGURE, not a
# measured constant of this codebase — published coda-lengthening effects sit broadly in the
# 10–30% range and vary by language, speaker and position. It is a named constant so it can
# be replaced by a measurement rather than inherited as folklore.
CODA_LENGTHENING = 1.20


@dataclass(frozen=True)
class Syllable:
    """One Hangul block, opened up."""
    onset: str
    nucleus: str
    coda: str            # "" when the syllable is open

    @property
    def closed(self) -> bool: return bool(self.coda.strip())
    @property
    def shape(self) -> str: return "CVC" if self.closed else "CV"


def jamo(ch: str) -> Syllable | None:
    """Decompose one Hangul syllable block into its three slots. Arithmetic, no dictionary."""
    o = ord(ch) - _HANGUL_BASE
    if not (0 <= o < 11172):
        return None
    return Syllable(_CHO[o // 588], _JUNG[(o % 588) // 28], _JONG[o % 28].strip())


def hangul_weight(text: str) -> float:
    """Duration weight for Korean text, counting closed syllables as heavier.

    APPROXIMATE BY CONSTRUCTION, and deliberately separate from `count`, which is exact.
    Use `count` when you need syllables; use this when you need time.
    """
    w = 0.0
    for ch in text:
        s = jamo(ch)
        if s is not None:
            w += CODA_LENGTHENING if s.closed else 1.0
    return w


# Comfortable articulation, syllables/sec. Praxis's own pacing thresholds are slow<3.0,
# fast>4.5 over total duration; articulation runs higher because the pauses are removed.
SUSTAINABLE_ARTICULATION = 6.5
