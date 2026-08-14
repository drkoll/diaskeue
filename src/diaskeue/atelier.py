"""atelier — the creator's workshop: ingest, tag, transform, seal, and verify.

    python3 -m diaskeue.atelier            # the witness

The orchestration backbone of a transcreation engine — the layer that turns the
transform stages (transcreate, prosody, isochrony) into a system a creator uses to
manage ALL their assets. It composes what already exists: brightchain for
provenance, krisis for the three-valued verdict, and any `Transform` for the work.

────────────────────────────────────────────────────────────────────────────
"METADATA INTRACTABLE FROM THE ASSET" — WHAT IS AND IS NOT POSSIBLE

The honest ceiling, measured before it was designed. No metadata is truly
inextractable from arbitrary transforms — you can always re-photograph a screen
(the analog hole), and that is information theory, not a bug to fix. So the engine
does not promise inextractable; it promises three real, stacked bindings and states
exactly what each survives:

  SEAL      content-address. TAMPER-EVIDENT: you cannot alter the bytes without
            breaking the digest, so any change is provable. It can be stripped —
            but a stripped asset simply has no provenance (an honest ZERO), it does
            not falsely pass. This is the layer atelier guarantees.
  MANIFEST  a C2PA/XMP block embedded in the file. Travels WITH it, until a
            platform strips it on upload. Present when it survives. (brightchain-c2pa)
  WATERMARK a payload in the signal itself. Survives mild transforms; degrades with
            each one and dies to the analog hole. A named layer, not a promise.

So the provenance verdict is three-valued, exactly like everything in the family:

    PLUS   the seal verifies — this is provably the sealed asset
    ZERO   the metadata was stripped — no provenance, but no proof of tampering
    MINUS  the seal mismatches — the asset was altered after it was sealed

Value is not "unbreakable metadata" (impossible); it is provenance a stranger can
CHECK, and honesty about which verdict each layer supports.

────────────────────────────────────────────────────────────────────────────
THE PIPELINE, AND WHO IS IN CONTROL

    ingest → tag (head to toe) → transform → seal the derivation → verify

Every stage is local and every stage is sealed, so the creator owns a reversible,
audited lineage of every asset and every edit — the input, the output, the tool,
the time. The heavy transforms (ASR, translation, dub transcreation) are PLUGGABLE:
`diaskeue.transcreate` runs a local model with the generate-measure-retry loop that
refuses rather than lies, and any deterministic transform drops in the same slot.
The engine is the pipeline and the provenance; the models are stages you choose.
────────────────────────────────────────────────────────────────────────────
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

# brightchain is the provenance layer; krisis is the verdict. Both are family
# dependencies, resolved from the local tree until published.
from brightchain.event import AssetRef, Event, digest_bytes
from brightchain.journal import Journal
from krisis import Trit, Verdict

__all__ = [
    "Asset", "Transform", "ingest", "run", "provenance", "Derivation",
    "uppercase", "reverse_words",
]


@dataclass
class Asset:
    """A content-addressed asset with head-to-toe tags. The identity is the digest."""

    digest: str
    media_type: str
    body: bytes
    tags: dict[str, object] = field(default_factory=dict)
    name: str = ""

    def tag(self, lens: str, value: object) -> Asset:
        """Attach one lens of metadata. Returns self so tags chain."""
        self.tags[lens] = value
        return self


def ingest(body: bytes, *, media_type: str = "text/plain", name: str = "") -> Asset:
    """Content-address a blob and seed its metadata. The head of the pipeline.

    The digest IS the identity — the same bytes are the same asset at any path, and
    the path is never the identity, which is the defect this avoids.
    """
    if not isinstance(body, (bytes, bytearray)):
        raise TypeError("ingest takes bytes; encode text first")
    body = bytes(body)
    d = digest_bytes(body)
    a = Asset(d, media_type, body, name=name)
    a.tag("lens.bytes", len(body))
    a.tag("lens.media_type", media_type)
    return a


# A Transform is any callable: (Asset, text_in) -> (text_out, is_synthetic).
Transform = Callable[["Asset", str], "tuple[str, bool]"]


def uppercase(asset: Asset, text: str) -> tuple[str, bool]:
    """A trivial, deterministic transform — proves the pipeline without a model."""
    return text.upper(), False        # a mechanical edit is not synthetic


def reverse_words(asset: Asset, text: str) -> tuple[str, bool]:
    """Another deterministic transform, to show stages compose."""
    return " ".join(reversed(text.split())), False


@dataclass
class Derivation:
    """The sealed record of one transform: input asset → output asset, with the tool."""

    source: Asset
    result: Asset
    tool: str
    synthetic: bool
    event_id: str


def run(asset: Asset, transform: Transform, *, tool: str, actor: str,
        journal: Journal, text: str | None = None) -> Derivation:
    """Apply a transform and SEAL the input→output derivation. The pipeline's spine.

    The source and result are both content-addressed and both recorded on the
    event, so the lineage is exact: this output came from that input via this tool.
    A synthetic result is flagged on the asset so a downstream C2PA export can
    disclose it (brightchain-c2pa reads exactly this).
    """
    src_text = text if text is not None else asset.body.decode("utf-8", "replace")
    out_text, synthetic = transform(asset, src_text)
    out_body = out_text.encode("utf-8")
    result = ingest(out_body, media_type=asset.media_type,
                    name=f"{asset.name}.{tool}" if asset.name else tool)
    result.tag("lens.derived_from", asset.digest)
    result.tag("lens.tool", tool)
    if synthetic:
        result.tag("lens.synthetic", True)

    ev = Event(
        event_type="transcreated" if synthetic else "transformed",
        actor=actor,
        subject_id=result.digest,
        payload={"tool": tool, "synthetic": synthetic,
                 "source_bytes": len(asset.body), "result_bytes": len(out_body)},
        assets=[
            AssetRef(asset.digest, role="input", media_type=asset.media_type),
            AssetRef(result.digest, role="output", media_type=result.media_type),
        ],
    )
    eid = journal.append(ev)
    return Derivation(asset, result, tool, synthetic, eid)


def provenance(asset_bytes: bytes, sealed_digest: str) -> Verdict:
    """Verify an asset against its seal. Three-valued: PLUS / ZERO / MINUS.

    PLUS   the bytes hash to the sealed digest — provably the sealed asset.
    MINUS  they hash to something else — the asset was altered after sealing.
    ZERO   there is no sealed digest to check against — stripped, no provenance,
           but no proof of tampering either.
    """
    if not sealed_digest:
        return Verdict(Trit.ZERO,
                       "no seal on record — this asset has no provenance, which is "
                       "not the same as proof it was tampered with")
    actual = digest_bytes(asset_bytes)
    if actual == sealed_digest:
        return Verdict(Trit.PLUS, "the bytes match the sealed digest exactly",
                       value=actual)
    return Verdict(Trit.MINUS,
                   f"seal mismatch — sealed {sealed_digest[:20]}… but the bytes now "
                   f"hash to {actual[:20]}…; the asset was altered after sealing",
                   value=actual)


def _witness() -> int:
    import os
    import tempfile

    fails: list[str] = []
    n = 0

    def check(label: str, cond: bool, detail: str = "") -> None:
        nonlocal n
        n += 1
        print(("  PASS  " if cond else "  FAIL  ") + label
              + ("" if cond else f" — {detail}"))
        if not cond:
            fails.append(label)

    def refuses(label: str, fn) -> None:
        try:
            fn()
            check(label, False, "the operation was ALLOWED")
        except Exception:
            check(label, True)

    P, Z, M = Trit.PLUS, Trit.ZERO, Trit.MINUS
    j = Journal(os.path.join(tempfile.mkdtemp(), "atelier.jsonl"))

    print("\nDIASKEUE ATELIER WITNESS — ingest, tag, transform, seal, verify\n")

    print("INGEST CONTENT-ADDRESSES AND TAGS HEAD TO TOE")
    a = ingest(b"the quick brown fox", name="line.txt")
    check("the asset's identity is its content digest", a.digest.startswith("sha256:"))
    check("it is tagged with its byte length and media type",
          a.tags["lens.bytes"] == 19 and a.tags["lens.media_type"] == "text/plain")
    check("the same bytes ingest to the same identity",
          ingest(b"the quick brown fox").digest == a.digest)
    check("different bytes get a different identity",
          ingest(b"a different line").digest != a.digest)
    refuses("ingesting non-bytes is refused", lambda: ingest("a string"))

    print("\nA TRANSFORM SEALS THE INPUT→OUTPUT DERIVATION")
    d = run(a, uppercase, tool="uppercase", actor="creator:drian", journal=j)
    check("the result is a new content-addressed asset",
          d.result.digest != a.digest and d.result.body == b"THE QUICK BROWN FOX")
    check("the result records what it was derived from",
          d.result.tags["lens.derived_from"] == a.digest)
    check("the derivation sealed an event with both assets",
          len([e for e in j.iter_events() if e.event_id == d.event_id]) == 1)
    ev = [e for e in j.iter_events() if e.event_id == d.event_id][0]
    check("the sealed event carries input and output asset refs",
          {r.role for r in ev.assets} == {"input", "output"})
    check("a mechanical transform is NOT flagged synthetic", not d.synthetic)

    print("\nSTAGES COMPOSE — a pipeline of transforms, each sealed")
    d2 = run(d.result, reverse_words, tool="reverse", actor="creator:drian", journal=j)
    check("the second stage derives from the first's output",
          d2.result.tags["lens.derived_from"] == d.result.digest)
    check("two derivations are now on the ledger",
          sum(1 for _ in j.iter_events()) == 2)

    print("\nPROVENANCE IS THREE-VALUED — the honest core")
    v = provenance(d.result.body, d.result.digest)
    check("unaltered bytes verify against the seal — PLUS", v.tag is P, v.why)
    tampered = bytearray(d.result.body); tampered[0] ^= 1
    vt = provenance(bytes(tampered), d.result.digest)
    check("a one-bit change is caught — MINUS", vt.tag is M, vt.why)
    vs = provenance(d.result.body, "")
    check("a stripped asset with no seal is ZERO, not a false pass", vs.tag is Z, vs.why)
    check("MINUS (tampered) and ZERO (stripped) are DISTINCT — the whole point",
          vt.tag is not vs.tag)

    print("\nA SYNTHETIC TRANSFORM IS FLAGGED FOR DISCLOSURE (C2PA reads this)")
    def fake_dub(asset, text):
        return "[AI-voiced] " + text, True
    d3 = run(a, fake_dub, tool="tts", actor="creator:drian", journal=j)
    check("a generative transform flags the result synthetic",
          d3.result.tags.get("lens.synthetic") is True)
    check("and the sealed event names it transcreated, not transformed",
          [e for e in j.iter_events() if e.event_id == d3.event_id][0].event_type
          == "transcreated")

    print("\nTHE FAMILY INVARIANT HOLDS")
    refuses("bool(a provenance verdict) raises rather than reading False",
            lambda: bool(provenance(a.body, a.digest)))

    print()
    if fails:
        print(f"FAILED — {len(fails)} of {n} check(s):")
        for f in fails:
            print("  · " + f)
        return 1
    print("DIASKEUE ATELIER WITNESS HOLDS — assets are content-addressed and tagged,\n"
          "  every transform seals its input→output lineage, provenance is three-valued\n"
          "  (verified / stripped / tampered — the last two kept distinct), and a\n"
          "  synthetic transform is flagged for disclosure. The creator owns the chain.")
    return 0


if __name__ == "__main__":
    sys.exit(_witness())
