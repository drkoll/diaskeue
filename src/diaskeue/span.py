"""
span.py — the belt item. One shape every medium reduces to.

THE GAP THIS FILLS, FOUND BY READING RATHER THAN GUESSING. The corpus already holds three
universal schemas — Ephemeris (when/where/hue), Schemamonkfish (seven fields describing a
thing's nature), Pandektes (subject-predicate-object triples, and honest that it is
universal in FORM only). All three describe IDENTITY and ASSERTION. None of them carries
EXTENT, and extent is the one thing every medium actually shares:

    audio   spans seconds          video   spans frames
    text    spans characters       genome  spans base pairs
    tokens  span positions         samples span sample indices

praxis discovered this too — Word/Segment/Timeline — and then hardcoded `start`/`end` to
seconds, which is why its timeline code cannot align a genome and its aligner cannot cut a
video. Same operation, two implementations, because the unit was baked into the type.

WHY ONE KERNEL BEATS A SUITE OF SINGLE-USE TOOLS, STATED AS A TESTABLE CLAIM RATHER THAN A
SLOGAN: alignment, overlap, merging and density are operations on ORDERED SPANS. They do not
care what is inside the span. Needleman-Wunsch aligning two genomes and Needleman-Wunsch
aligning a transcript to a subtitle track are THE SAME FUNCTION over different payloads —
and `test_span.py` proves it by running one aligner over DNA and dialogue and asserting both.
A suite of single-use tools reimplements that function per medium and diverges per medium.

UNITS ARE CARRIED, NEVER ASSUMED. A Span knows what its numbers mean, so adding seconds to
frames RAISES rather than silently producing a number. Conversion is explicit and needs the
missing constant (fps, sample rate) supplied — because 24fps and 25fps disagree by 4%, and a
dub built on the wrong one drifts a second every half-minute.

AND EXTENT CAN BE UNCERTAIN, which is inherited doctrine, not a new idea. `prosody.count`
already returns an interval for Japanese kanji and unpointed Hebrew, where the reading is
under-determined but the length is bounded. A Span carries the same option: `certain=False`
with real `lo`/`hi` bounds. Refusing to guess is right; refusing to bound is lazy.
"""

from __future__ import annotations
from dataclasses import dataclass, field, replace


class Unit:
    SECONDS = "s"
    FRAMES = "frame"
    SAMPLES = "sample"
    CHARS = "char"
    BASES = "bp"
    TOKENS = "tok"


class UnitMismatch(Exception):
    """Raised rather than coerced. Two extents in different units are not comparable until
    someone supplies the constant that relates them, and guessing that constant is how a dub
    drifts a second every half-minute."""


@dataclass(frozen=True)
class Span:
    """An extent in some unit, with what occupies it and how much it can be trusted."""
    start: float
    end: float
    unit: str = Unit.SECONDS
    content: str = ""
    certain: bool = True
    lo: float | None = None          # when uncertain, the real bounds on `end`
    hi: float | None = None
    provenance: str = ""

    def __post_init__(self):
        if self.end < self.start:
            object.__setattr__(self, "end", self.start)

    @property
    def length(self) -> float:
        return self.end - self.start

    def same_unit(self, other: "Span") -> None:
        if self.unit != other.unit:
            raise UnitMismatch(
                f"{self.unit} vs {other.unit}: supply the conversion constant explicitly "
                f"(fps, sample rate) — 24fps and 25fps differ by 4%")

    def overlaps(self, other: "Span") -> bool:
        self.same_unit(other)
        return self.end > other.start and self.start < other.end

    def contains(self, t: float) -> bool:
        return self.start <= t < self.end

    def to(self, unit: str, *, fps: float | None = None, rate: float | None = None) -> "Span":
        """Convert extent to another unit. The needed constant must be SUPPLIED — this
        function will not invent 24fps for you."""
        if unit == self.unit:
            return self
        pairs = {(Unit.SECONDS, Unit.FRAMES): fps, (Unit.FRAMES, Unit.SECONDS): (1 / fps) if fps else None,
                 (Unit.SECONDS, Unit.SAMPLES): rate, (Unit.SAMPLES, Unit.SECONDS): (1 / rate) if rate else None}
        k = pairs.get((self.unit, unit))
        if k is None:
            raise UnitMismatch(f"no constant supplied to convert {self.unit} -> {unit}")
        return replace(self, start=self.start * k, end=self.end * k, unit=unit)


@dataclass
class Track:
    """An ordered sequence of spans in ONE unit. The belt."""
    spans: list = field(default_factory=list)
    unit: str = Unit.SECONDS

    def __post_init__(self):
        for s in self.spans:
            if s.unit != self.unit:
                raise UnitMismatch(f"track is {self.unit}, span is {s.unit}")
        self.spans.sort(key=lambda s: s.start)

    @property
    def extent(self) -> float:
        return (self.spans[-1].end - self.spans[0].start) if self.spans else 0.0

    def at(self, t: float):
        return [s for s in self.spans if s.contains(t)]

    def between(self, a: float, b: float):
        probe = Span(a, b, self.unit)
        return [s for s in self.spans if s.overlaps(probe)]

    def gaps(self):
        """The silence between spans — dead air in audio, uncovered regions in a genome."""
        out = []
        for x, y in zip(self.spans, self.spans[1:]):
            if y.start > x.end:
                out.append(Span(x.end, y.start, self.unit, content="", provenance="gap"))
        return out

    def density(self, per) -> float:
        """Content per unit of extent. `per` measures one span's payload — syllables for
        speech, bases for DNA, tokens for text. This is the rate law, medium-agnostic."""
        if self.extent <= 0:
            return 0.0
        return sum(per(s) for s in self.spans) / self.extent


# ── the operation that proves the claim ─────────────────────────────────────────────────

def align(a: list, b: list, *, match=1, mismatch=-1, gap=-2, eq=None, score=None):
    """Needleman–Wunsch global alignment over ANY two sequences.

    THIS IS THE WHOLE ARGUMENT FOR ONE KERNEL. Aligning two genomes and aligning a
    transcript against a subtitle track are the same computation over different payloads —
    so it is written once and exercised in the tests on DNA and on dialogue with the
    identical function. A suite of single-use tools writes this twice and lets the copies
    drift.

    `score(x, y) -> float` REPLACES THE EQUALITY PREDICATE, AND THE DIFFERENCE IS NOT
    COSMETIC. With only `eq` every mismatch costs the same, which makes this unusable for
    the work it was built to serve. In proteins a substitution matrix is the whole method:
    BLOSUM62 scores I↔V at +3 because both are hydrophobic and the swap is conservative, and
    I↔D at −3 because one is hydrophobic and the other charged. A binary aligner cannot tell
    those apart, so it reports a near-identical protein and a garbled one as equally distant
    — which is not a limitation at the edges, it is the measurement being wrong in the middle.

    The same gap closes music. A melody is a sequence, but two intervals are not merely equal
    or unequal: a third and a fourth are near neighbours and a third and a tritone are not.
    Graded scoring is what lets one kernel serve both, and `eq` is kept so existing callers
    keep working.

    Returns (score, pairs) where a pair is (a_item | None, b_item | None); None marks a gap.
    """
    if score is None:
        _eq = eq or (lambda x, y: x == y)
        def score(x, y):
            return match if _eq(x, y) else mismatch
    n, m = len(a), len(b)
    M = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1): M[i][0] = M[i - 1][0] + gap
    for j in range(1, m + 1): M[0][j] = M[0][j - 1] + gap
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            d = M[i - 1][j - 1] + score(a[i - 1], b[j - 1])
            M[i][j] = max(d, M[i - 1][j] + gap, M[i][j - 1] + gap)
    pairs, i, j = [], n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and M[i][j] == M[i - 1][j - 1] + score(a[i - 1], b[j - 1]):
            pairs.append((a[i - 1], b[j - 1])); i, j = i - 1, j - 1
        elif i > 0 and M[i][j] == M[i - 1][j] + gap:
            pairs.append((a[i - 1], None)); i -= 1
        else:
            pairs.append((None, b[j - 1])); j -= 1
    pairs.reverse()
    return M[n][m], pairs
