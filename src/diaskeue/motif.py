"""
motif.py — melody and molecule through one aligner, because they share one property.

THE PROPERTY, AND IT IS NOT A METAPHOR. In both music and molecular sequence, MEANING LIVES IN
THE RELATIONS AND NOT IN THE ABSOLUTE VALUES. Transpose a melody from C to F# and every pitch
changes while the tune is unmistakably the same tune, because what a listener tracks is the
sequence of INTERVALS. A sequence aligner comparing raw pitches would call those two melodies
almost entirely different — which is not a rounding error, it is the wrong answer to the
question anyone was asking.

Biology has the same shape from the other direction. Two proteins can differ at a third of
their residues and do the identical job, because many substitutions are CONSERVATIVE:
isoleucine for valine keeps the residue hydrophobic and roughly the same size, while
isoleucine for aspartate swaps a water-fearing side chain for a charged one and usually breaks
the fold. BLOSUM62 encodes exactly that, scoring I↔V at +3 and I↔D at −3, and an aligner
without a substitution matrix reports both as simply "not equal."

SO ONE UPGRADE FIXES BOTH: the kernel now takes a `score(x, y)` function instead of an equality
test. Music supplies interval distance, biology supplies a substitution matrix, and the
Needleman–Wunsch underneath does not change by a line. That is what a real kernel is for — not
that it can be pointed at two domains, but that a fix demanded by one is the fix the other
needed.

WHAT THIS HONESTLY IS AND IS NOT. It is correct, tested sequence machinery that biology and
musicology both actually use. It does not discover drugs, and no aligner ever has by itself.
The honest path from here to real science is the one Foldit and Phylo took — put the alignment
in front of many human eyes and let people beat the heuristic, which produced published protein
structures and published multiple-sequence alignments. That worked because the scoring was
correct and the win condition was checkable, which is what this file is for. BLOSUM62 values
below are the standard published matrix; the interval table is ordinary music theory.
"""

from __future__ import annotations

from .span import align

# ── music: the tune is the intervals ────────────────────────────────────────────────────

def intervals(pitches: list) -> list:
    """A melody as the steps between its notes. THIS is the transposition-invariant form —
    the same tune in any key yields the identical list."""
    return [b - a for a, b in zip(pitches, pitches[1:])]


# Semitone distance, folded into an octave, then scored by how near two intervals sit. A third
# against a fourth is a near miss; a third against a tritone is not. Ordinary theory, and it is
# the musical equivalent of a substitution matrix.
def interval_score(x: int, y: int, *, same=2.0, near=0.5, far=-2.0) -> float:
    if x == y:
        return same
    d = abs(x - y) % 12
    d = min(d, 12 - d)                      # inversion: 11 semitones apart is 1 apart
    return near if d <= 2 else far


def melody_score(a: list, b: list) -> float:
    """How alike are two melodies, ignoring key entirely."""
    s, _ = align(intervals(a), intervals(b), gap=-3, score=interval_score)
    return s


# ── biology: not every mismatch is the same mismatch ────────────────────────────────────

# A readable slice of BLOSUM62 — the published values, not invented ones. Symmetric.
_BLOSUM = {
    ("I", "I"): 4, ("V", "V"): 4, ("D", "D"): 6, ("L", "L"): 4, ("K", "K"): 5,
    ("I", "V"): 3,      # conservative: both hydrophobic, similar size
    ("I", "L"): 2,      # conservative
    ("I", "D"): -3,     # drastic: hydrophobic for charged
    ("K", "D"): -1,     # charged for charged, opposite sign
    ("L", "V"): 1,
    ("K", "I"): -3,
    ("K", "V"): -2,
    ("L", "D"): -4,
}


def blosum(x: str, y: str, *, default=-1.0) -> float:
    """Substitution score. Unknown pairs get a mild penalty rather than a confident one —
    a matrix that pretends to know every pair is worse than one that says so."""
    return float(_BLOSUM.get((x, y), _BLOSUM.get((y, x), default)))


def protein_score(a: str, b: str) -> float:
    s, _ = align(list(a), list(b), gap=-4, score=blosum)
    return s
