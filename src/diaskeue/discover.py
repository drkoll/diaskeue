"""
discover.py — the apparatus: propose freely, judge deterministically, keep only what beats.

WHY THIS SHAPE IS THE ONLY ONE AN LLM CAN DO SCIENCE IN LICITLY. A language model generates
hypotheses at volume and cannot verify one. Any loop where it also judges produces confident
nonsense that compounds — the same closed circle as a registry auditing a member that audits
the registry. So the apparatus is fixed: PROPOSE (cheap, fallible, anything) → JUDGE
(deterministic, cannot be argued with) → RECORD (append-only, failures included). The proposer
may be a model, a heuristic, a person, or a coin. It does not matter, which is exactly the
property that makes it safe to open to strangers.

AND THE PROBLEM HAS TO BE ONE WHERE THAT IS HONEST. Pairwise global alignment is SOLVED —
Needleman–Wunsch is provably optimal, so searching for a better answer is searching for
something that does not exist. MULTIPLE sequence alignment is different: finding the optimal
MSA is NP-hard, every tool in real use is a heuristic, and PROGRESSIVE alignment — the standard
approach — has a known and specific weakness. It merges sequences in a fixed order, an early
mistake is frozen into every later step, and a different order can score strictly better on the
same objective.

That is not a hypothetical gap. It is why Phylo put multiple-sequence alignment in front of
human players and got published improvements out of it: the heuristic is beatable, beating it is
hard, and CHECKING whether you beat it is one cheap sum. Hard to produce, trivial to verify — the
only shape where a crowd of strangers can contribute work nobody has to referee.

THE JUDGE HERE IS SUM-OF-PAIRS, the standard MSA objective: score every pair of residues in
every column and add them up. It is deterministic, it is public, and it has no opinion about who
proposed the alignment or why.

HONEST SCOPE: sum-of-pairs is one objective among several and optimising it is not the same as
biological truth — a higher-scoring alignment can be biologically wrong, and real practice uses
structure and phylogeny too. This searches merge ORDERS, which is one known weakness and not the
only one. It does not discover anything on its own; it is the bench the discovery happens on.
"""

from __future__ import annotations
from itertools import permutations

from .span import align
from .motif import blosum

GAP = "-"


# ── the judge ───────────────────────────────────────────────────────────────────────────

def sum_of_pairs(rows: list, *, gap_penalty: float = -4.0) -> float:
    """The standard MSA objective. Every column, every pair, added up.

    Deterministic and cheap: this is the half of the problem that must be easy, or nobody can
    check a stranger's work without redoing it.
    """
    if not rows:
        return 0.0
    width = len(rows[0])
    if any(len(r) != width for r in rows):
        return float("-inf")            # a ragged alignment is not an alignment
    total = 0.0
    for c in range(width):
        col = [r[c] for r in rows]
        for i in range(len(col)):
            for j in range(i + 1, len(col)):
                x, y = col[i], col[j]
                if x == GAP and y == GAP:
                    continue            # two gaps cost nothing; they are not a claim
                total += gap_penalty if (x == GAP or y == GAP) else blosum(x, y)
    return total


# ── the heuristic everyone actually uses, and its known weakness ────────────────────────

def _merge(profile: list, seq: str) -> list:
    """Add one sequence to an existing block, aligning it against the block's first row."""
    _, pairs = align(list(profile[0]), list(seq), gap=-4, score=blosum)
    out = [""] * len(profile)
    added = ""
    pi = 0
    for a, b in pairs:
        if a is None:                       # gap in the whole existing block
            for k in range(len(profile)):
                out[k] += GAP
            added += b
        else:
            for k in range(len(profile)):
                out[k] += profile[k][pi]
            added += b if b is not None else GAP
            pi += 1
    return out + [added]


def progressive(seqs: list, order: tuple | None = None) -> list:
    """Merge in a fixed order — the standard approach, and an early mistake is frozen in."""
    idx = order or tuple(range(len(seqs)))
    block = [seqs[idx[0]]]
    for i in idx[1:]:
        block = _merge(block, seqs[i])
    # restore the caller's row order so scores are comparable across different merge orders
    restored = [None] * len(seqs)
    for slot, original in enumerate(idx):
        restored[original] = block[slot]
    return restored


# ── the search: propose, judge, keep only what beats ────────────────────────────────────

def search(seqs: list, *, budget: int = 120) -> dict:
    """Try merge orders; keep the best. Every attempt is recorded, wins and losses alike.

    The proposer here is exhaustive-then-truncated, which is the dullest generator possible
    and exactly the point: the apparatus does not depend on the proposer being clever. Swap in
    a model, a player, or a random walk and the judge is unmoved.
    """
    n = len(seqs)
    baseline_rows = progressive(seqs)
    baseline = sum_of_pairs(baseline_rows)

    attempts, best, best_rows, best_order = 0, baseline, baseline_rows, tuple(range(n))
    log = []
    for order in permutations(range(n)):
        if attempts >= budget:
            break
        attempts += 1
        rows = progressive(seqs, order)
        s = sum_of_pairs(rows)
        log.append({"order": order, "score": s, "beat_baseline": s > baseline})
        if s > best:
            best, best_rows, best_order = s, rows, order
    return {"baseline": baseline, "best": best, "gain": best - baseline,
            "order": best_order, "rows": best_rows, "attempts": attempts,
            "improvements": sum(1 for e in log if e["beat_baseline"]), "log": log}
