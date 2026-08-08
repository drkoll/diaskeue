import pytest
from diaskeue.span import Span, Track, Unit, UnitMismatch, align

# ── THE CLAIM: one aligner, wildly different media ──────────────────────────────────────

def test_the_SAME_aligner_handles_dna_and_dialogue():
    dna = align(list("ACGTACGT"), list("ACGTCGT"))          # a deletion
    sub = align("we hold these truths".split(), "we hold truths".split())
    assert dna[0] > 0 and sub[0] > 0
    assert any(p[1] is None for p in dna[1])                # gap found in the genome
    assert any(p[1] is None for p in sub[1])                # gap found in the dialogue
    # identical function object, no per-medium variant
    assert align.__name__ == "align"

def test_align_with_a_custom_equality_for_fuzzy_media():
    # subtitles vs ASR: case and punctuation differ, the words do not
    a = ["We", "hold", "these", "truths."]
    b = ["we", "hold", "these", "truths"]
    score, _ = align(a, b, eq=lambda x, y: x.lower().strip(".") == y.lower().strip("."))
    assert score == 4

# ── UNITS ARE CARRIED, NEVER ASSUMED ────────────────────────────────────────────────────

def test_mixing_units_raises_instead_of_silently_computing():
    s = Span(0, 1, Unit.SECONDS)
    f = Span(0, 24, Unit.FRAMES)
    with pytest.raises(UnitMismatch):
        s.overlaps(f)

def test_conversion_demands_the_constant_rather_than_inventing_it():
    s = Span(0, 2, Unit.SECONDS)
    with pytest.raises(UnitMismatch):
        s.to(Unit.FRAMES)                       # no fps given -> refuse
    assert s.to(Unit.FRAMES, fps=24).end == 48
    assert s.to(Unit.FRAMES, fps=25).end == 50  # 24 vs 25 really is a 4% difference

def test_a_track_refuses_a_foreign_span():
    with pytest.raises(UnitMismatch):
        Track([Span(0, 1, Unit.SECONDS), Span(0, 5, Unit.BASES)], unit=Unit.SECONDS)

# ── THE SAME STRUCTURE OVER FOUR MEDIA ──────────────────────────────────────────────────

def test_one_track_type_serves_audio_video_text_and_genome():
    audio  = Track([Span(0, 1.5, Unit.SECONDS, "hello"), Span(2.0, 3.0, Unit.SECONDS, "world")])
    video  = Track([Span(0, 48, Unit.FRAMES, "shot A"), Span(48, 96, Unit.FRAMES, "shot B")], unit=Unit.FRAMES)
    text   = Track([Span(0, 5, Unit.CHARS, "Hello"), Span(6, 11, Unit.CHARS, "world")], unit=Unit.CHARS)
    genome = Track([Span(0, 3, Unit.BASES, "ATG"), Span(3, 6, Unit.BASES, "CCG")], unit=Unit.BASES)
    for t in (audio, video, text, genome):
        assert t.extent > 0
        assert isinstance(t.gaps(), list)
    assert len(audio.gaps()) == 1 and audio.gaps()[0].length == 0.5   # dead air
    assert len(video.gaps()) == 0                                     # contiguous shots
    assert len(genome.gaps()) == 0

def test_density_is_the_rate_law_medium_agnostic():
    speech = Track([Span(0, 2, Unit.SECONDS, "hello there")])
    dna    = Track([Span(0, 6, Unit.BASES, "ATGCCG")], unit=Unit.BASES)
    assert speech.density(lambda s: len(s.content.split())) == 1.0    # words per second
    assert dna.density(lambda s: len(s.content)) == 1.0               # bases per base

# ── UNCERTAIN EXTENT, INHERITED FROM PROSODY ────────────────────────────────────────────

def test_a_span_may_be_bounded_rather_than_exact():
    # same doctrine as prosody's kanji interval: refuse to guess, still bound it
    s = Span(0, 10, Unit.SECONDS, "東京に行きます", certain=False, lo=7, hi=13)
    assert not s.certain and s.lo < s.hi

def test_absurd_extents_clamp_instead_of_going_negative():
    assert Span(5, 1).length == 0.0
    assert Track([]).extent == 0.0
    assert Track([]).density(lambda s: 1) == 0.0
