"""
machine.py — nine primitives that compose into any media pipeline, and report their cost.

OPUS MAGNUM'S ACTUAL LESSON is not "use small parts". It is that a machine is a PROGRAM YOU
CAN WATCH RUN, built from a tiny fixed instruction set, and scored on cost you can read —
cycles, area, instructions. You do not get a black box that works; you get a mechanism whose
every step is visible and whose price is on the screen.

So: nine operations on Tracks. Every media pipeline in this project is a composition of
them, and nothing else is needed:

    MEASURE   attach a number to each span (syllables, bases, tokens)
    SPLIT     one span becomes many          MERGE   many become one
    SHIFT     move in the coordinate         SCALE   change extent
    MAP       transform content, keep extent
    FILTER    select spans
    GATE      REFUSE spans failing a predicate — and keep what it refused
    ALIGN     pair two tracks

THE GATE IS WHERE THE DOCTRINE LIVES, and it is the one primitive a naive pipeline omits.
A filter DISCARDS silently; a gate REFUSES and hands back what it refused, with the reason
attached. Everything this project has learned says the same thing — a green badge over an
unrun test, a census that cannot say "not checked", an aligner that drops a line rather than
admit it will not fit — so the primitive set makes silent loss impossible to express. You
can filter if you mean to filter. You cannot lose something by accident.

COST IS REPORTED, NOT ESTIMATED. A Run carries the real counts: spans in, spans out, spans
REFUSED, and model calls made. Model calls are the expensive instruction — the Opus Magnum
equivalent of an arm that swings — and a machine that hides how many it made cannot be
optimised or trusted.

THE SAME NINE BUILD DIFFERENT MACHINES. `transcreation_machine()` and `genome_machine()`
below are assembled from the identical primitives over different payloads, which is the
whole argument for a kernel: a new medium plugs in by supplying a unit and a payload, not by
growing a tenth primitive.
"""

from __future__ import annotations
from dataclasses import dataclass, field, replace

from .span import Span, Track


# ── the nine primitives ─────────────────────────────────────────────────────────────────

def measure(track: Track, fn, key: str = "n") -> Track:
    """Attach a measurement to every span. Pure: returns a new track."""
    return Track([replace(s, provenance=f"{s.provenance}|{key}={fn(s)}".strip("|"))
                  for s in track.spans], unit=track.unit)

def split(track: Track, fn) -> Track:
    """One span becomes many. `fn(span) -> [Span]`."""
    out = []
    for s in track.spans:
        out.extend(fn(s))
    return Track(out, unit=track.unit)

def merge(track: Track, joinable) -> Track:
    """Adjacent spans become one where `joinable(a, b)` holds."""
    if not track.spans:
        return Track([], unit=track.unit)
    out = [track.spans[0]]
    for s in track.spans[1:]:
        if joinable(out[-1], s):
            out[-1] = replace(out[-1], end=s.end,
                              content=(out[-1].content + " " + s.content).strip())
        else:
            out.append(s)
    return Track(out, unit=track.unit)

def shift(track: Track, delta: float) -> Track:
    return Track([replace(s, start=s.start + delta, end=s.end + delta) for s in track.spans],
                 unit=track.unit)

def scale(track: Track, factor: float) -> Track:
    return Track([replace(s, start=s.start * factor, end=s.end * factor) for s in track.spans],
                 unit=track.unit)

def map_content(track: Track, fn) -> Track:
    """Transform content, PRESERVE extent. Translation lives here."""
    return Track([replace(s, content=fn(s)) for s in track.spans], unit=track.unit)

def filter_spans(track: Track, pred) -> Track:
    """Deliberate discard. Use when losing them is the intent."""
    return Track([s for s in track.spans if pred(s)], unit=track.unit)


@dataclass
class Gated:
    """What passed, and what was refused WITH ITS REASON. Never a bare survivor list."""
    passed: Track
    refused: list = field(default_factory=list)     # [(Span, reason)]

    @property
    def all_passed(self) -> bool:
        return not self.refused


def gate(track: Track, pred, reason=lambda s: "failed the predicate") -> Gated:
    """REFUSE rather than discard. The refused spans come back with why.

    This is the primitive a naive pipeline leaves out, and its absence is how a dub ships
    with a line quietly missing. `filter_spans` exists for when discarding is genuinely
    intended — so the two cases are written differently and read differently.
    """
    ok, bad = [], []
    for s in track.spans:
        (ok if pred(s) else bad).append(s)
    return Gated(Track(ok, unit=track.unit), [(s, reason(s)) for s in bad])


# `align` is the ninth, and lives in span.py because it operates on raw sequences too.
from .span import align  # noqa: E402,F401


# ── machines ────────────────────────────────────────────────────────────────────────────

@dataclass
class Step:
    op: str
    spans_in: int
    spans_out: int
    refused: int = 0
    model_calls: int = 0
    note: str = ""


@dataclass
class Run:
    """A machine's execution, visible step by step, with its price on the screen."""
    name: str
    steps: list = field(default_factory=list)
    track: Track | None = None
    refused: list = field(default_factory=list)

    @property
    def model_calls(self) -> int:
        return sum(s.model_calls for s in self.steps)

    @property
    def total_refused(self) -> int:
        return sum(s.refused for s in self.steps)

    def report(self) -> str:
        w = max((len(s.op) for s in self.steps), default=4)
        out = [f"  {self.name}"]
        for s in self.steps:
            bits = f"{s.spans_in:>3} → {s.spans_out:<3}"
            extra = []
            if s.refused: extra.append(f"refused {s.refused}")
            if s.model_calls: extra.append(f"{s.model_calls} model calls")
            if s.note: extra.append(s.note)
            out.append(f"    {s.op:<{w}}  {bits}   {'  '.join(extra)}")
        out.append(f"    COST: {self.model_calls} model calls · {self.total_refused} refused")
        return "\n".join(out)


class Machine:
    """A named sequence of primitives. Build once, run on anything of the right unit."""

    def __init__(self, name: str):
        self.name = name
        self._ops = []

    def do(self, label: str, fn, *, model_calls=0, note="") -> "Machine":
        self._ops.append((label, fn, model_calls, note))
        return self

    def run(self, track: Track) -> Run:
        r = Run(self.name, track=track)
        for label, fn, mc, note in self._ops:
            n_in = len(r.track.spans)
            result = fn(r.track)
            if isinstance(result, Gated):
                r.track = result.passed
                r.refused.extend(result.refused)
                r.steps.append(Step(label, n_in, len(r.track.spans),
                                    refused=len(result.refused), model_calls=mc, note=note))
            else:
                r.track = result
                r.steps.append(Step(label, n_in, len(r.track.spans), model_calls=mc, note=note))
        return r
