from diaskeue.discover import search, progressive, sum_of_pairs, GAP


def test_the_search_finds_nothing_when_there_is_nothing_to_find():
    """THE MOST IMPORTANT PROPERTY. A search that always reports an improvement is a search
    that is lying. On near-identical sequences progressive alignment is already right and
    every merge order agrees, so the honest answer is a gain of exactly zero."""
    seqs = ["IIKLVDKL", "IVKLVDKL", "IIKLVVDKL", "VIKLIDKL"]
    r = search(seqs)
    assert r["gain"] == 0.0
    assert r["improvements"] == 0
    assert r["attempts"] == 24               # it really did look at every order


def test_merge_order_bites_on_divergent_sequences():
    """The documented weakness of progressive alignment, reproduced. An early merge is frozen
    into every later step, so a different order can score strictly better on the SAME
    objective — which is why this is beatable work and not a solved problem."""
    seqs = ["IIKLVDKL", "DDVV", "IKLVDK", "VVDDLL"]
    r = search(seqs)
    assert r["gain"] > 0
    assert r["improvements"] > 0
    assert r["order"] != tuple(range(len(seqs)))     # the default order was not the best


def test_the_judge_is_deterministic_and_indifferent_to_who_proposed():
    seqs = ["IIKLVDKL", "DDVV", "IKLVDK", "VVDDLL"]
    a, b = search(seqs), search(seqs)
    assert a["best"] == b["best"] and a["order"] == b["order"]


def test_a_ragged_alignment_is_refused_not_scored():
    """Rows of different length are not an alignment, and scoring one would invent a number."""
    assert sum_of_pairs(["IIK", "IIKL"]) == float("-inf")
    assert sum_of_pairs([]) == 0.0


def test_every_row_survives_the_merge():
    """No sequence may be dropped or reordered — the output must be re-identifiable with the
    input, or a 'better' score could come from silently losing a row."""
    seqs = ["IIKLVDKL", "DDVV", "IKLVDK", "VVDDLL"]
    rows = progressive(seqs)
    assert len(rows) == len(seqs)
    for original, row in zip(seqs, rows):
        assert row.replace(GAP, "") == original


def test_two_gaps_in_a_column_cost_nothing():
    """A column of gaps is not a claim about anything, so it must not be penalised — otherwise
    padding would be scored as evidence."""
    assert sum_of_pairs(["-", "-"]) == 0.0
