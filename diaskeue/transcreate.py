"""
transcreate.py — the stage that adapts a line to fit its own clock, on-prem.

This is the only stage where the machine is asked to CREATE rather than convert, and it
is the stage every cloud dubbing service bills for. It runs here against a local model
over an OpenAI-compatible endpoint, so a dub costs electricity and nothing else.

THE LOOP IS THE POINT — GENERATE, MEASURE, RETRY. A model told "keep it under 140
characters" will cheerfully hand back 190, in any language, at any size. So nothing is
trusted: every candidate is measured by `isochrony.fit`, and a candidate that overflows
is sent back with the ACTUAL overflow and a harder ceiling. The constraint is enforced
by arithmetic outside the model, never by the model's good intentions.

AND IT REFUSES RATHER THAN LIES. If the loop cannot make a line fit within its attempts,
`Transcreation.fits` stays False and the failure is returned intact, carrying its best
attempt and the overflow. It does not silently emit a line that will drift off the lips,
because a dub that desyncs is worse than a dub that reports it could not be made — one
you can fix, the other you ship and discover in front of an audience.
"""

from dataclasses import dataclass, field
import json
import urllib.request

from .isochrony import Fit, fit, target_chars

DEFAULT_ENDPOINT = "http://localhost:1235/v1/chat/completions"

SYSTEM = (
    "You adapt dialogue for dubbing. You are not translating; you are re-casting a line "
    "so it carries the same meaning AND can be spoken inside a fixed time window. "
    "Meaning and register first, then length. Return ONLY the adapted line: no quotes, "
    "no notes, no alternatives, no explanation."
)


@dataclass
class Transcreation:
    source: str
    target_lang: str
    budget_seconds: float
    text: str = ""
    fits: bool = False
    attempts: int = 0
    history: list = field(default_factory=list)   # every candidate + its verdict
    error: str | None = None

    @property
    def verdict(self) -> str:
        if self.error:
            return f"FAILED — {self.error}"
        if self.fits:
            return f"fitted in {self.attempts} attempt(s): {self.text!r}"
        # THE TWO FAILURES ARE NOT THE SAME FAILURE, and the first version of this
        # string reported both as "still overflows" — a message claiming a measurement
        # it never made. An empty model reply is a MODEL problem (budget, prompt,
        # endpoint); an overflowing candidate is a LANGUAGE problem (the line will not
        # compress that far). They have different fixes, so they get different words.
        if not self.history:
            return (f"REFUSED after {self.attempts} attempt(s) — the model returned NO "
                    f"usable line (never measured, so nothing overflowed). Check "
                    f"max_tokens: a reasoning model can spend the whole budget thinking.")
        return (f"REFUSED after {self.attempts} attempt(s) — {len(self.history)} candidate(s) "
                f"measured, all overflow; returning the closest unshipped rather than "
                f"desyncing the dub")


def _ask(prompt: str, model: str, endpoint: str, timeout: float) -> str:
    """One call to the local model. Reasoning models put thinking in `reasoning`;
    the answer we want is `content`, which may be absent if the budget ran out."""
    body = json.dumps({
        "model": model,
        "messages": [{"role": "system", "content": SYSTEM},
                     {"role": "user", "content": prompt}],
        "max_tokens": 3000,   # a reasoning model spends most of this thinking before it answers
        "temperature": 0.4,
    }).encode()
    req = urllib.request.Request(endpoint, data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.load(r)
    msg = d["choices"][0]["message"]
    return (msg.get("content") or "").strip()


def transcreate(source: str, target_lang: str, budget_seconds: float, *,
                model: str, endpoint: str = DEFAULT_ENDPOINT,
                max_attempts: int = 4, timeout: float = 180.0) -> Transcreation:
    """Adapt `source` into `target_lang` so it can be spoken in `budget_seconds`."""
    out = Transcreation(source=source, target_lang=target_lang,
                        budget_seconds=budget_seconds)
    ceiling = target_chars(budget_seconds, target_lang)
    if ceiling <= 0:
        out.error = "no time budget: nothing can be spoken in a zero-length window"
        return out

    best: Fit | None = None
    prompt = (f"Adapt this line into {target_lang}. It must be speakable in "
              f"{budget_seconds:.2f} seconds — at most {ceiling} characters.\n\n"
              f"Line: {source}")

    for attempt in range(1, max_attempts + 1):
        out.attempts = attempt
        try:
            cand = _ask(prompt, model, endpoint, timeout)
        except Exception as e:                       # network/timeout/shape — all reported
            out.error = f"{type(e).__name__}: {e}"
            return out
        if not cand:
            prompt += "\n\nYou returned nothing. Return ONLY the adapted line."
            continue

        f = fit(cand, budget_seconds, target_lang)
        out.history.append((cand, f.verdict))
        if best is None or f.est_seconds < best.est_seconds:
            best, out.text = f, cand

        if f.fits:
            out.text, out.fits = cand, True
            return out

        # measured, not scolded: hand back the real overflow and a harder ceiling
        harder = max(1, int(ceiling / max(f.compression_needed, 1.01)))
        prompt = (f"Adapt this line into {target_lang}.\n\n"
                  f"Your last attempt was {f.est_seconds:.2f}s but the window is only "
                  f"{budget_seconds:.2f}s — {f.overflow_seconds:.2f}s too long. "
                  f"Shorten it by about {f.compression_needed:.2f}x: at most {harder} "
                  f"characters. Keep the meaning and the register.\n\n"
                  f"Too long: {out.text}\nOriginal: {source}")

    return out
