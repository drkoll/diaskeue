# Diaskeue

*διασκευή — the adaptation of a work for a new audience.*

An on-premises transcreation and dubbing engine. It runs on your own hardware, calls no
cloud service, and costs electricity.

---

## The one idea

**A dub must fit the clock.**

Spanish runs about 1.25× longer than English. Translate ten seconds of English literally
and you get twelve and a half seconds of Spanish — which overflows the shot, and the lips
drift, and no amount of downstream lip-sync repairs it. The line has to be *re-cast*:
shortened, rephrased, carried across so it holds the meaning **and** fits the mouth.

That adaptation is the "creation" in transcreation, and it is the only hard part. Everything
else in a dubbing pipeline is plumbing.

## Both directions, because a ceiling is half a constraint

Overflow is the famous failure. The quiet one is its mirror: a line that runs *short* leaves
dead air under a moving mouth, and it breaks a take just as badly. They need opposite repairs,
so they get opposite names.

```
EN → ES   ratio 1.21   expansion    → overflow risk
ES → EN   ratio 0.83   contraction  → dead-air risk
EN → JA   ratio 1.00   duration-neutral
```

That last one is arithmetic, not luck: Japanese uses ~60% of the characters at ~60% of the
speech rate, and the two cancel.

```python
from diaskeue.isochrony import fit

fit("x" * 187, 10.0, "Spanish").verdict
# OVERFLOWS by 2.06s (12.06s into a 10.00s window); shorten 1.21x @ 15.5 chars/s [Spanish]

fit("x" * 60, 10.0, "English").verdict
# SHORT by 4.50s — 4.00s under an 8.50s floor: dead air while the mouth moves; expand 2.12x
```

## Every verdict carries its own assumptions

Notice `@ 15.5 chars/s [Spanish]` at the end of each line. Speech rate is a real, measured,
language-specific quantity — not a universal constant — so the number that produced the
judgement is printed *with* the judgement.

This is not decoration. On the first live run the constant read `15.0` for Spanish when the
table says `15.5`, which exposed a bug: `"Spanish"` was being sliced to `"sp"`, missing the
table, and silently falling back to a generic rate. For Spanish that is a 3% error. For
Japanese it would have been **67%** — every line judged against a rate belonging to a
different language, every line overflowing, and the engine reporting all of them as fine.

A timing engine that hides its constants is a timing engine you cannot debug at 3am when the
dub drifts.

## The generator is measured, never trusted

Ask any model to "keep it under 93 characters" and it will hand back 190 — in any language,
at any size. So the constraint is enforced by arithmetic *outside* the model:

```
generate → measure → too long by 2.06s, shorten 1.21x, ceiling now 76 → generate → measure → fits
```

A candidate that will not fit within its attempts is **returned unshipped**, carrying its
best attempt and the exact overflow. It does not quietly emit a line that will desync,
because a dub that drifts is worse than a dub that reports it could not be made — one you
can fix, the other you discover in front of an audience.

## Status

| stage | state |
|---|---|
| **transcreate** — adapt a line to its time budget | **working** |
| **isochrony** — the fit/short/long judgement | **working**, 10 tests |
| transcribe — audio → timed transcript (Whisper) | not yet |
| voice — timed text → speech in the speaker's timbre | not yet |
| mux — recombine to video (ffmpeg) | not yet |
| lip-sync — reshape the mouth to new phonemes | not yet |

The middle stage — the one every cloud dubbing service bills for — is done.

## Running it

```bash
python -m pytest tests/ -q
```

The transcreate stage expects an OpenAI-compatible endpoint on `localhost:1235`. Any local
server works; point it wherever you like:

```python
from diaskeue.transcreate import transcreate

r = transcreate("Our coverage number cannot flatter you.", "Spanish", 6.0,
                model="/path/to/your/model", endpoint="http://localhost:1235/v1/chat/completions")
print(r.verdict)
```

Reasoning models emit their thinking before their answer — give `max_tokens` real room or
you will get empty replies and a refusal that correctly tells you so.

## Honest scope

Speech rates are ordinary localization working figures and they are approximations. A fast
speaker, a dense technical line, or a language absent from the table will be wrong. The
rate is reported in every verdict precisely so that shows up rather than hiding.

`predicted_ratio` is a *budgeting* estimate from published expansion figures. Once a real
candidate exists, measure the candidate and ignore the prediction.

Character count is a proxy for duration. It is a good one for Latin scripts and a rougher
one elsewhere. Phoneme-level timing would be better and is not built.

---

## The atelier — the asset engine on top of the transforms

`diaskeue.atelier` is the orchestration layer that turns the transform stages into
a system a creator uses to **manage all their assets**. The pipeline:

```
ingest → tag (head to toe) → transform → seal the derivation → verify
```

```python
from diaskeue.atelier import ingest, run, provenance, uppercase
from brightchain.journal import Journal

asset = ingest(b"the quick brown fox", name="line.txt")   # content-addressed + tagged
deriv = run(asset, uppercase, tool="uppercase", actor="creator:you", journal=Journal())
provenance(deriv.result.body, deriv.result.digest)         # PLUS — verified
```

Every transform seals its **input → output** lineage on a brightchain journal, so
the creator owns a reversible, audited record of every asset and every edit — the
input, the output, the tool, the time. Transforms are pluggable: `transcreate`
(local-model dubbing, constraint enforced outside the model) is the real one; any
deterministic callable drops into the same slot.

### "Metadata intractable from the asset" — the honest ceiling

No metadata is truly inextractable from arbitrary transforms — you can always
re-photograph a screen (the analog hole), and that is information theory, not a bug.
So the engine promises three stacked bindings and states what each survives:

| layer | guarantee | survives |
|---|---|---|
| **SEAL** (content-address) | tamper-**evident** | any edit is provable; can be stripped, but a stripped asset just has no provenance |
| **MANIFEST** (C2PA/XMP in file) | travels with the file | until a platform strips it on upload (`brightchain-c2pa`) |
| **WATERMARK** (in the signal) | survives re-encode | degrades each transform; dies to the analog hole |

So provenance is **three-valued**, like everything in the family:

```
PLUS   the seal verifies — provably the sealed asset
ZERO   the metadata was stripped — no provenance, but no proof of tampering
MINUS  the seal mismatches — the asset was altered after sealing
```

The value is not unbreakable metadata (impossible) — it is **provenance a stranger
can check**, with `MINUS` (tampered) and `ZERO` (stripped) kept honestly distinct.
A synthetic transform is flagged so a C2PA export discloses it.

### Who is in control

Everything is local and everything is sealed. The heavy models (ASR, translation,
dub transcreation) are stages you choose — run them on your own hardware or against
an endpoint you point at. The engine is the pipeline and the provenance; the models
are pluggable, and the creator owns the chain.
