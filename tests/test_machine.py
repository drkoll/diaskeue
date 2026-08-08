from diaskeue.span import Span, Track, Unit
from diaskeue.machine import (Machine, measure, split, merge, shift, scale,
                              map_content, filter_spans, gate, Gated)
from diaskeue.isochrony import fit
from diaskeue.prosody import count

# ── THE GATE IS THE PRIMITIVE THAT MAKES SILENT LOSS INEXPRESSIBLE ──────────────────────

def test_gate_REFUSES_and_hands_back_what_it_refused():
    t = Track([Span(0, 5, Unit.SECONDS, "fits"), Span(5, 6, Unit.SECONDS, "far too long a line")])
    g = gate(t, lambda s: len(s.content) < 10, reason=lambda s: f"{len(s.content)} chars")
    assert len(g.passed.spans) == 1
    assert len(g.refused) == 1 and "chars" in g.refused[0][1]
    assert not g.all_passed

def test_filter_discards_deliberately_and_says_so_by_its_name():
    t = Track([Span(0, 1, Unit.SECONDS, "a"), Span(1, 2, Unit.SECONDS, "bbbb")])
    assert len(filter_spans(t, lambda s: len(s.content) == 1).spans) == 1   # loss is the intent

def test_a_machine_reports_what_it_refused_rather_than_shrinking_quietly():
    t = Track([Span(0, 5, Unit.SECONDS, "ok"), Span(5, 6, Unit.SECONDS, "way way way too long")])
    m = Machine("gated").do("gate", lambda tr: gate(tr, lambda s: len(s.content) < 6))
    r = m.run(t)
    assert r.total_refused == 1 and len(r.refused) == 1
    assert "refused 1" in r.report()

# ── THE SAME NINE PRIMITIVES BUILD DIFFERENT MACHINES ───────────────────────────────────

def test_transcreation_and_genome_machines_share_the_primitive_set():
    speech = Track([Span(0, 6, Unit.SECONDS, "Our coverage number cannot flatter you")])
    dub = (Machine("dub")
           .do("split",    lambda t: split(t, lambda s: [s]))
           .do("measure",  lambda t: measure(t, lambda s: count(s.content).value, "syl"))
           .do("translate",lambda t: map_content(t, lambda s: "Nuestra cobertura no miente"),
               model_calls=1)
           .do("fit-gate", lambda t: gate(t, lambda s: fit(s.content, s.length, "Spanish").fits,
                                          reason=lambda s: fit(s.content, s.length, "Spanish").verdict)))
    dna = Track([Span(0, 3, Unit.BASES, "ATG"), Span(3, 6, Unit.BASES, "CCG")], unit=Unit.BASES)
    genome = (Machine("orf")
              .do("merge",   lambda t: merge(t, lambda a, b: b.start == a.end))
              .do("measure", lambda t: measure(t, lambda s: len(s.content), "bp"))
              .do("gc-gate", lambda t: gate(t, lambda s: s.content.count("G") + s.content.count("C") >= 2,
                                            reason=lambda s: "GC too low")))
    rd, rg = dub.run(speech), genome.run(dna)
    assert rd.model_calls == 1 and rg.model_calls == 0     # cost is REPORTED, not estimated
    assert len(rg.track.spans) == 1                        # two codons merged into one ORF
    for r in (rd, rg):
        assert "COST:" in r.report()

def test_every_step_is_visible_you_can_watch_it_run():
    t = Track([Span(0, 2, Unit.SECONDS, "one"), Span(2, 4, Unit.SECONDS, "two")])
    r = (Machine("visible")
         .do("shift", lambda tr: shift(tr, 10))
         .do("scale", lambda tr: scale(tr, 2))
         .run(t))
    assert [s.op for s in r.steps] == ["shift", "scale"]
    assert r.track.spans[0].start == 20                    # (0+10)*2
    assert all(s.spans_in == s.spans_out == 2 for s in r.steps)

# ── PRIMITIVES ARE PURE ─────────────────────────────────────────────────────────────────

def test_primitives_do_not_mutate_their_input():
    t = Track([Span(0, 1, Unit.SECONDS, "x")])
    before = (t.spans[0].start, t.spans[0].end, t.spans[0].content)
    shift(t, 5); scale(t, 3); map_content(t, lambda s: "changed")
    assert (t.spans[0].start, t.spans[0].end, t.spans[0].content) == before

def test_merge_joins_only_what_the_predicate_allows():
    t = Track([Span(0, 1, Unit.SECONDS, "a"), Span(1, 2, Unit.SECONDS, "b"),
               Span(5, 6, Unit.SECONDS, "c")])
    m = merge(t, lambda x, y: y.start == x.end)            # contiguous only
    assert len(m.spans) == 2 and m.spans[0].content == "a b"
