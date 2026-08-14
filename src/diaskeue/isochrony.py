"""
isochrony.py — the invariant that separates transcreation from translation.

A dub must FIT THE CLOCK. Spanish expands roughly 1.25x over English, so a literal
translation of ten seconds of English overflows its own window by about two and a half
seconds — and once the audio is longer than the shot, the lips drift and no amount of
downstream lip-sync repairs it. The transcreate stage must therefore ADAPT the line:
shorten, rephrase, re-cast it so it carries the meaning AND fits the mouth. That
adaptation is the "creation" in transcreation, and this module is its judge.

WHAT THIS MODULE IS: the measurement and the verdict. It does not translate. It tells
you, for a candidate line, whether it fits the budget and by how much it misses, so a
generator can be held to the constraint instead of trusted to respect it.

THE HONEST PART: speech rate is a real, measured, LANGUAGE-SPECIFIC quantity, not a
universal constant. The defaults below are ordinary localization figures and they are
approximations — a fast speaker, a dense technical line, or a language not in the table
will be wrong. So `fit()` reports the rate it used and every verdict carries its own
assumptions. A timing engine that hides its constants is a timing engine you cannot
debug at 3am when the dub drifts.
"""

from dataclasses import dataclass

# Characters per second of comfortable, intelligible speech. Ordinary localization
# working figures — approximations, and named as such so they can be measured and
# replaced per-speaker rather than inherited as folklore.
SPEECH_RATE = {
    "en": 15.0,
    "es": 15.5,   # slightly faster syllable rate, but longer words — see EXPANSION
    "fr": 14.5,
    "de": 14.0,   # long compounds
    "it": 15.5,
    "pt": 15.0,
    "ja": 9.0,    # kana density: far fewer characters per second
    "zh": 7.0,    # one character carries a whole syllable/morpheme
}
DEFAULT_RATE = 15.0

# Typical text-length expansion FROM English, TO the target. Used only to predict
# overflow before a translation exists (for budgeting); once you have a real candidate,
# measure the candidate instead of trusting the ratio.
EXPANSION_FROM_EN = {
    "es": 1.25, "fr": 1.28, "de": 1.20, "it": 1.22,
    "pt": 1.25, "ja": 0.60, "zh": 0.35,
}


# Language NAMES map to codes. This exists because of a real bug caught in the first
# live run: `speech_rate("Spanish")` sliced to "sp", missed the table, and silently used
# the default. For Spanish that is a 3% error; for Japanese (9.0) or Chinese (7.0) it is
# off by seventy percent, and every line would be judged against a rate belonging to a
# different language. It was found ONLY because `Fit.verdict` prints the constant it
# used — which is the entire argument for surfacing assumptions instead of hiding them.
_NAMES = {
    "english": "en", "spanish": "es", "castilian": "es", "french": "fr", "german": "de",
    "italian": "it", "portuguese": "pt", "brazilian": "pt", "japanese": "ja",
    "chinese": "zh", "mandarin": "zh",
}


def normalize_lang(lang: str) -> str:
    """A name or a code in; a code out. Unknown input is returned as given, so an
    unrecognised language stays visible in the verdict rather than disguising itself
    as a known one."""
    s = (lang or "").strip().lower()
    if s in _NAMES:
        return _NAMES[s]
    return s[:2]


def speech_rate(lang: str) -> float:
    """Characters per second for a language. Unknown languages fall back to a generic
    Latin-script rate — which is WRONG for CJK, so an unknown CJK label will read too
    fast. The rate is reported in every verdict precisely so that shows up."""
    return SPEECH_RATE.get(normalize_lang(lang), DEFAULT_RATE)


def speakable_chars(seconds: float, lang: str) -> float:
    """How many characters of `lang` fit comfortably in `seconds` of speech."""
    if not (seconds and seconds > 0):
        return 0.0
    return seconds * speech_rate(lang)


def predicted_ratio(source_lang: str, target_lang: str) -> float:
    """Fraction of the window a literal translation is expected to occupy.

    >1 predicts OVERFLOW (the lips drift). <1 predicts UNDERFLOW (dead air). Both are
    real and both break a take.

    BIDIRECTIONAL BY CONSTRUCTION. The first version bailed to 1.0 for any non-English
    source — a one-handed table that could see English→Spanish expansion and was blind
    to Spanish→English contraction, silently predicting a perfect fit for a direction it
    had never measured. Every ratio here is expressed relative to English and then
    divided, so any pair in the table works, either way round.

    This is a BUDGETING estimate from published ratios, not a measurement. Once a real
    candidate exists, measure the candidate with `fit` and ignore this.
    """
    s, t = normalize_lang(source_lang), normalize_lang(target_lang)
    if s == t:
        return 1.0
    # expansion FROM English; English itself is the unit
    e_s = 1.0 if s == "en" else EXPANSION_FROM_EN.get(s)
    e_t = 1.0 if t == "en" else EXPANSION_FROM_EN.get(t)
    if e_s is None or e_t is None:
        return 1.0                       # unknown pair — no prediction, not a false one
    length_ratio = e_t / e_s             # target text length relative to source text
    r_s, r_t = speech_rate(s), speech_rate(t)
    if r_t <= 0 or r_s <= 0:
        return 1.0
    # time = chars / rate, compared against the source's own duration
    return length_ratio * (r_s / r_t)


# Kept so existing callers do not silently break; the new name says what it does.
def predicted_overflow(source_text: str, source_lang: str, target_lang: str) -> float:
    return predicted_ratio(source_lang, target_lang)


# A line need not fill its window exactly, but it must not leave a hole. Below this
# fraction of the budget the mouth is still moving over silence — dead air, which breaks
# a dub as surely as overflow does. 0.85 is a working figure, not a law of nature; it is
# a parameter of `fit` so a demanding job can tighten it.
DEFAULT_FLOOR = 0.85


class Verdict:
    """THREE states, because there are three facts.

    The first version of this module had a boolean `fits`, and it was HALF A CONSTRAINT:
    it enforced a ceiling and no floor, so a four-second line in a ten-second window came
    back True while leaving six seconds of dead air. 'Fits' was quietly carrying two very
    different situations — properly filled, and hollow — and a caller could not tell them
    apart. Overflow and underflow have opposite fixes (shorten vs. expand), so they get
    opposite names.
    """
    SHORT = "SHORT"    # underfills — dead air under a moving mouth
    FITS = "FITS"      # inside the band
    LONG = "LONG"      # overflows — the lips drift
    UNCERTAIN = "UNCERTAIN"  # the reading is under-determined and its interval straddles a bound


@dataclass(frozen=True)
class Fit:
    """A verdict, carrying the assumptions that produced it."""
    text: str
    budget_seconds: float
    lang: str
    rate_used: float           # the assumption, surfaced — never hidden
    est_seconds: float
    state: str                 # Verdict.SHORT | FITS | LONG
    floor_seconds: float       # the low bound actually applied
    overflow_seconds: float    # >0 only when LONG
    underflow_seconds: float   # >0 only when SHORT — the size of the hole
    compression_needed: float  # >1 only when LONG
    expansion_needed: float    # >1 only when SHORT

    @property
    def fits(self) -> bool:
        return self.state == Verdict.FITS

    @property
    def verdict(self) -> str:
        if self.state == Verdict.FITS:
            head = (f"FITS — {self.est_seconds:.2f}s of {self.budget_seconds:.2f}s "
                    f"(floor {self.floor_seconds:.2f}s)")
        elif self.state == Verdict.LONG:
            head = (f"OVERFLOWS by {self.overflow_seconds:.2f}s "
                    f"({self.est_seconds:.2f}s into a {self.budget_seconds:.2f}s window); "
                    f"shorten {self.compression_needed:.2f}x")
        else:
            head = (f"SHORT by {self.underflow_seconds:.2f}s — {self.est_seconds:.2f}s under a "
                    f"{self.floor_seconds:.2f}s floor: dead air while the mouth moves; "
                    f"expand {self.expansion_needed:.2f}x")
        return f"{head} @ {self.rate_used:.1f} chars/s [{self.lang}]"


def fit(text: str, budget_seconds: float, lang: str, floor: float = DEFAULT_FLOOR) -> Fit:
    """Does this line fill its window — neither overflowing it nor leaving a hole?

    BOTH BOUNDS ARE CHECKED. A ceiling alone is half a constraint: it catches the dub
    that drifts off the lips and misses the one that runs out of words while the mouth
    keeps moving. Both break the take; they simply need opposite repairs.

    Never raises on absurd input: a zero or negative budget admits nothing, and empty
    text occupies no time. A timing gate that throws is a timing gate someone wraps in
    try/except and stops consulting.
    """
    rate = speech_rate(lang)
    n = len(text or "")
    est = (n / rate) if rate > 0 else 0.0
    budget = budget_seconds if (budget_seconds and budget_seconds > 0) else 0.0
    lo = budget * max(0.0, min(floor, 1.0))

    if budget <= 0:
        # No window: nothing can be spoken into it, and empty text does not rescue that.
        return Fit(text or "", 0.0, lang, rate, est, Verdict.LONG, 0.0,
                   est, 0.0, float("inf"), 1.0)
    if n == 0:
        # THE EMPTY LINE IS THE PUREST DEAD AIR — the whole window is a hole. The old
        # version called this a pass, which is how silence gets shipped as dialogue.
        return Fit("", budget, lang, rate, 0.0, Verdict.SHORT, lo,
                   0.0, lo, 1.0, float("inf"))

    if est > budget:
        return Fit(text, budget, lang, rate, est, Verdict.LONG, lo,
                   est - budget, 0.0, est / budget, 1.0)
    if est < lo:
        return Fit(text, budget, lang, rate, est, Verdict.SHORT, lo,
                   0.0, lo - est, 1.0, (lo / est) if est > 0 else float("inf"))
    return Fit(text, budget, lang, rate, est, Verdict.FITS, lo, 0.0, 0.0, 1.0, 1.0)


def target_chars(budget_seconds: float, lang: str) -> int:
    """The character ceiling a generator must write under. What you put in the prompt."""
    return max(0, int(speakable_chars(budget_seconds, lang)))


# ═══════════════════════════════════════════════════════════════════════════════════════
# PROSODIC FIT — the same judgement, measured in the unit speech actually takes time in.
#
# EVERYTHING ABOVE COUNTS CHARACTERS, AND CHARACTERS ARE A BAD CLOCK. "Strength" is eight
# characters and one syllable; "idea" is four characters and three. A character-per-second
# model prices those backwards, and the error is not small — it is the difference between a
# line that lands and a line that runs off the lips. `prosody` already counts the real unit
# for seven scripts (exact for kana, hangul and han; a measured-bias heuristic for Latin;
# bounded intervals where the reading is genuinely under-determined), and until now nothing
# consulted it. This is the wire.
#
# AND THE UNCERTAIN COUNT MUST PRODUCE AN UNCERTAIN VERDICT. Japanese kanji and unpointed
# Hebrew have no single reading without a dictionary, so `prosody.count` returns an INTERVAL.
# If that interval straddles the budget — 2 mora fits, 6 mora overflows, and the text could
# be either — then FITS is a lie and LONG is a lie. The honest answer is a fourth state,
# UNCERTAIN, carrying the straddle so a caller can send that one line to a human instead of
# shipping a coin-flip. A three-valued verdict over a two-valued measurement was the whole
# reason this module got a SHORT state; the same discipline applies one level down.

from . import prosody

# Syllables (or mora) per second of running speech. Cross-language speech-rate figures of
# the kind reported by Pellegrino, Coupé & Marsico (2011) — APPROXIMATIONS and quoted as
# such, exactly like SPEECH_RATE above. Languages differ far more in syllable rate than in
# information rate: Spanish and Japanese run fast with light syllables, English and German
# slower with heavy ones, which is precisely why a single chars/sec constant cannot work.
SYLLABLE_RATE = {
    "en": 6.19, "fr": 7.18, "de": 5.97, "it": 6.99,
    "ja": 7.84, "zh": 5.18, "es": 7.82, "pt": 7.00,
    "el": 6.50, "he": 6.50, "ro": 6.80,
}
DEFAULT_SYLLABLE_RATE = 6.5


def syllable_rate(lang: str) -> float:
    """Syllables per second, reported in every verdict so a wrong language is visible."""
    return SYLLABLE_RATE.get(normalize_lang(lang), DEFAULT_SYLLABLE_RATE)


@dataclass(frozen=True)
class ProsodicFit:
    """A verdict measured in syllables, carrying its bounds and its assumptions."""
    text: str
    budget_seconds: float
    lang: str
    count: object                 # prosody.Count — the unit, the script, the certainty
    rate_used: float              # syllables/sec
    est_seconds: float            # from the conservative (bias-corrected) count
    lo_seconds: float             # from count.lo — the fastest plausible reading
    hi_seconds: float             # from count.hi — the slowest
    state: str
    floor_seconds: float

    @property
    def fits(self) -> bool:
        return self.state == Verdict.FITS

    @property
    def decided(self) -> bool:
        """False when the reading is under-determined and the interval straddles a bound.
        A caller that treats UNCERTAIN as FITS has thrown away the only warning it got."""
        return self.state != Verdict.UNCERTAIN

    @property
    def verdict(self) -> str:
        unit = f"{self.count.word}"
        tail = f" @ {self.rate_used:.2f} syll/s [{normalize_lang(self.lang)}] · {unit}"
        if self.state == Verdict.FITS:
            return (f"FITS — {self.est_seconds:.2f}s of {self.budget_seconds:.2f}s "
                    f"(floor {self.floor_seconds:.2f}s){tail}")
        if self.state == Verdict.LONG:
            return (f"OVERFLOWS by {self.hi_seconds - self.budget_seconds:.2f}s "
                    f"({self.est_seconds:.2f}s into {self.budget_seconds:.2f}s){tail}")
        if self.state == Verdict.SHORT:
            return (f"SHORT by {self.floor_seconds - self.hi_seconds:.2f}s — dead air{tail}")
        return (f"UNCERTAIN — the reading is under-determined: {self.lo_seconds:.2f}s–"
                f"{self.hi_seconds:.2f}s straddles a {self.budget_seconds:.2f}s window "
                f"(floor {self.floor_seconds:.2f}s). Send this line to a human{tail}")


def fit_prosodic(text: str, budget_seconds: float, lang: str,
                 floor: float = DEFAULT_FLOOR) -> ProsodicFit:
    """Does this line fill its window, measured in syllables rather than characters?

    Never raises. A non-positive budget admits nothing; empty text is the purest dead air
    and reads SHORT, never a pass.
    """
    c = prosody.count(text, lang)
    rate = syllable_rate(lang)
    budget = budget_seconds if (budget_seconds and budget_seconds > 0) else 0.0
    lo_s = c.lo / rate if rate > 0 else 0.0
    hi_s = c.hi / rate if rate > 0 else 0.0
    est_s = prosody.conservative(c) / rate if rate > 0 else 0.0
    floor_s = budget * max(0.0, min(floor, 1.0))

    if budget <= 0:
        return ProsodicFit(text or "", 0.0, lang, c, rate, est_s, lo_s, hi_s, Verdict.LONG, 0.0)
    if c.value == 0 and c.hi == 0:
        return ProsodicFit(text or "", budget, lang, c, rate, 0.0, 0.0, 0.0, Verdict.SHORT, floor_s)

    # THE STRADDLE TEST COMES FIRST, because a decided verdict over an undecided measurement
    # is the flattery this whole project refuses. Only when the WHOLE interval lands in one
    # band may a definite state be returned.
    if not c.certain and not (hi_s <= budget and lo_s >= floor_s):
        both_long = lo_s > budget
        both_short = hi_s < floor_s
        if not (both_long or both_short):
            return ProsodicFit(text, budget, lang, c, rate, est_s, lo_s, hi_s,
                               Verdict.UNCERTAIN, floor_s)

    if est_s > budget or (not c.certain and lo_s > budget):
        return ProsodicFit(text, budget, lang, c, rate, est_s, lo_s, hi_s, Verdict.LONG, floor_s)
    if est_s < floor_s:
        return ProsodicFit(text, budget, lang, c, rate, est_s, lo_s, hi_s, Verdict.SHORT, floor_s)
    return ProsodicFit(text, budget, lang, c, rate, est_s, lo_s, hi_s, Verdict.FITS, floor_s)


def target_syllables(budget_seconds: float, lang: str) -> int:
    """The syllable ceiling a generator must write under — what goes in the prompt, and a
    far better instruction than a character count for exactly the reason above."""
    if not (budget_seconds and budget_seconds > 0):
        return 0
    return max(0, int(budget_seconds * syllable_rate(lang)))
