from diaskeue.motif import intervals, melody_score, protein_score, blosum
from diaskeue.span import align


def test_transposition_is_invisible_to_intervals():
    """THE DECISIVE TEST. Ode to Joy in C and the same tune a tritone up share not one pitch,
    and are the same melody. An aligner on raw pitches says they are almost entirely
    different; on intervals it says they are identical."""
    joy_c  = [64, 64, 65, 67, 67, 65, 64, 62]
    joy_fs = [p + 6 for p in joy_c]                 # transposed a tritone — no shared pitch
    assert not set(joy_c) & set(joy_fs)
    assert intervals(joy_c) == intervals(joy_fs)    # identical in the invariant form

    raw, _ = align(joy_c, joy_fs)                   # pitch-wise: near-total mismatch
    assert raw < 0
    assert melody_score(joy_c, joy_fs) > raw        # interval-wise: recovered


def test_a_different_tune_still_scores_worse_than_a_transposition():
    """Invariance must not make everything look alike — the test that stops the fix from
    being a cheat."""
    joy   = [64, 64, 65, 67, 67, 65, 64, 62]
    other = [60, 72, 61, 71, 62, 70, 63, 69]        # wild leaps, nothing like it
    assert melody_score(joy, [p + 6 for p in joy]) > melody_score(joy, other)


def test_conservative_substitution_beats_a_drastic_one():
    """BLOSUM62's actual point: I->V keeps the residue hydrophobic (+3); I->D swaps it for a
    charged one (-3). A binary aligner calls both simply 'not equal'."""
    assert blosum("I", "V") == 3
    assert blosum("I", "D") == -3
    assert protein_score("IIKLV", "VIKLI") > protein_score("IIKLV", "DIKLD")


def test_unknown_pairs_are_mildly_penalised_not_confidently_scored():
    assert blosum("X", "Z") == -1.0
    assert blosum("V", "I") == blosum("I", "V")     # symmetric


def test_graded_scoring_did_not_break_the_binary_path():
    """`eq` still works — every existing caller keeps its behaviour."""
    s, pairs = align(list("ACGT"), list("ACGT"))
    assert s == 4 and all(x == y for x, y in pairs)
