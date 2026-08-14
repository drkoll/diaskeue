"""registry — resolve capabilities, not models; and build products as recipes.

    python3 -m diaskeue.registry            # the witness

Three requirements, one design. Never hardcode a model. Let the system design its
own pipeline from editorial judgment you program. And build the product "outside
space and time" — reproducible anywhere, anytime. Each has a licit, buildable core.

────────────────────────────────────────────────────────────────────────────
1. NEVER HARDCODE A MODEL — RESOLVE BY CAPABILITY

The pipeline asks for a CAPABILITY ("tts", "transcribe", "translate"), never a
model name. Models are PROVIDERS registered under a capability, so Qwen3-TTS is a
registry entry, not a line of code — and the next model that beats it is one more
`register` call, with zero change to the pipeline. The registry ships EMPTY of
models on purpose: nothing is baked in, which is the guarantee.

2. THE SYSTEM DESIGNS ITSELF — FROM EDITORIAL JUDGMENT YOU PROGRAM

"Designs itself" is not the model deciding; that would be whim. It is a POLICY —
your editorial judgment, written as deterministic rules — selecting the provider
and parameters from the asset's MEASURED properties. `design` runs the policy over
an asset and emits the recipe. The model proposes; your judgment, in code, decides.
Same asset plus same policy yields the same design, every time, which is what makes
the editorial voice consistent instead of a dice roll.

3. "OUTSIDE SPACE AND TIME" — A CONTENT-ADDRESSED RECIPE

A `Recipe` fully specifies a product: the input digest, the ordered steps (each a
capability + pinned provider version + params), and a seed. Its identity is a
digest over that spec, so the SAME recipe has the SAME id on any machine, at any
time — the product is defined by what it is made of, not by when or where it ran.
That is the honest reading of building "in another universe we interact with": the
product lives in the space of recipes, and we reach into it by naming one. It is
licit because it is reproducible builds and content-addressing, not a claim to
transcend physics.

THE HONEST LIMIT, NAMED. A deterministic step replays bit-exact. A neural model
may NOT be bit-reproducible across hardware — so the recipe is reproducible and the
OUTPUT is content-sealed, and a replay is verdicted three-valued:

    PLUS   the output digest matches the sealed one — reproduced exactly
    ZERO   the model or hardware is absent — cannot verify; only the recipe holds
    MINUS  the output digest differs — the recipe ran but produced something else

So the recipe crosses space and time; the model output is checked, never assumed.
────────────────────────────────────────────────────────────────────────────
"""

from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import dataclass, field
from typing import Callable

from krisis import Trit, Verdict

__all__ = [
    "Provider", "Registry", "Step", "Recipe", "Policy", "design", "replay",
    "recipe_id",
]


@dataclass(frozen=True)
class Provider:
    """A model or tool registered under a capability. The adapter, not the pipeline.

    `deterministic` is the honesty flag: True for a pure transform that replays
    bit-exact, False for a neural model whose output is content-sealed and checked
    rather than assumed reproducible.
    """

    name: str
    capability: str
    version: str
    fn: Callable[..., object]
    deterministic: bool = False

    @property
    def ref(self) -> str:
        return f"{self.name}@{self.version}"


class Registry:
    """Capability → providers. Ships EMPTY of models; nothing is hardcoded."""

    def __init__(self) -> None:
        self._by_capability: dict[str, dict[str, Provider]] = {}

    def register(self, provider: Provider) -> Registry:
        self._by_capability.setdefault(provider.capability, {})[provider.name] = provider
        return self

    def capabilities(self) -> list[str]:
        return sorted(self._by_capability)

    def providers_for(self, capability: str) -> list[Provider]:
        return sorted(self._by_capability.get(capability, {}).values(),
                      key=lambda p: p.name)

    def resolve(self, capability: str, prefer: str | None = None) -> Provider:
        """Get a provider for a capability — the preferred one, or fail loudly.

        Refuses when a capability has no provider, rather than falling back to a
        hardcoded default. An absent capability is a configuration gap to surface,
        not a model to silently substitute.
        """
        provs = self._by_capability.get(capability)
        if not provs:
            raise KeyError(
                f"no provider registered for capability {capability!r}; register "
                "one — the pipeline never hardcodes a model, so nothing is assumed")
        if prefer is not None:
            if prefer not in provs:
                raise KeyError(
                    f"provider {prefer!r} is not registered for {capability!r}; "
                    f"have {sorted(provs)}")
            return provs[prefer]
        if len(provs) == 1:
            return next(iter(provs.values()))
        raise KeyError(
            f"capability {capability!r} has several providers {sorted(provs)} and "
            "no preference given — editorial policy must choose, not the registry")


@dataclass(frozen=True)
class Step:
    """One recipe step: a capability, the pinned provider, and its parameters."""

    capability: str
    provider_ref: str           # name@version — pinned, so the recipe is exact
    params: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"capability": self.capability, "provider": self.provider_ref,
                "params": self.params}


def recipe_id(input_digest: str, steps: list[Step], seed: int) -> str:
    """Content-address a pipeline spec. The SAME spec has the SAME id, anywhere."""
    spec = {"input": input_digest,
            "steps": [s.as_dict() for s in steps], "seed": seed}
    h = hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()
    return "recipe:" + h


@dataclass(frozen=True)
class Recipe:
    """A product, fully specified. Its identity is what it is made of."""

    input_digest: str
    steps: tuple[Step, ...]
    seed: int = 0

    @property
    def id(self) -> str:
        return recipe_id(self.input_digest, list(self.steps), self.seed)


# A Policy is editorial judgment as code: measured properties -> a selection.
Policy = Callable[[dict], dict]


def design(registry: Registry, input_digest: str, properties: dict,
           capabilities: list[str], policy: Policy, *, seed: int = 0) -> Recipe:
    """The system designs its own pipeline — from YOUR policy, not a model's whim.

    For each needed capability the policy chooses a provider (by name) and its
    params, given the asset's measured properties. The result is a content-addressed
    recipe. Deterministic: same properties + same policy => same recipe, so the
    editorial voice is consistent.
    """
    steps: list[Step] = []
    for cap in capabilities:
        choice = policy({**properties, "capability": cap})
        name = choice.get("provider")
        if name is None:
            raise ValueError(
                f"the policy returned no provider for capability {cap!r} — "
                "editorial judgment must make a choice or the design is undefined")
        provider = registry.resolve(cap, prefer=name)
        params = {k: v for k, v in choice.items() if k != "provider"}
        steps.append(Step(cap, provider.ref, params))
    return Recipe(input_digest, tuple(steps), seed)


def replay(recipe: Recipe, registry: Registry, *,
           sealed_output_digest: str | None = None) -> Verdict:
    """Rebuild a product from its recipe — anywhere, anytime — and verdict it.

    Runs each step through the currently-registered provider of the pinned name.
    A deterministic pipeline reproduces the sealed output exactly (PLUS). A model
    pipeline may diverge across hardware, so without a sealed digest to check the
    honest answer is ZERO — the recipe holds, the bit-identity cannot be claimed.
    """
    payload = recipe.input_digest
    all_deterministic = True
    for step in recipe.steps:
        name = step.provider_ref.split("@")[0]
        provider = registry.resolve(step.capability, prefer=name)
        all_deterministic &= provider.deterministic
        payload = provider.fn(payload, **step.params)
    produced = hashlib.sha256(str(payload).encode()).hexdigest()
    produced_digest = "sha256:" + produced
    if sealed_output_digest is None:
        return Verdict(Trit.ZERO,
                       "no sealed output to check against — the recipe reproduces, "
                       "but bit-identity of a replay cannot be claimed without it",
                       value=produced_digest)
    if produced_digest == sealed_output_digest:
        return Verdict(Trit.PLUS,
                       "replay reproduced the sealed output exactly — the product "
                       "crossed space and time", value=produced_digest)
    if all_deterministic:
        return Verdict(Trit.MINUS,
                       "a fully deterministic recipe produced a DIFFERENT output — "
                       "the recipe or a provider changed", value=produced_digest)
    return Verdict(Trit.ZERO,
                   "the output differs, but the pipeline includes a non-deterministic "
                   "model, so divergence is expected rather than proof of tampering",
                   value=produced_digest)


def _witness() -> int:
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

    print("\nDIASKEUE REGISTRY WITNESS — capabilities not models, recipes not runs\n")

    print("THE REGISTRY SHIPS EMPTY — nothing is hardcoded")
    reg = Registry()
    check("a fresh registry knows no capabilities at all", reg.capabilities() == [])
    refuses("resolving an unregistered capability is refused, not defaulted",
            lambda: reg.resolve("tts"))

    print("\nMODELS ARE PROVIDERS REGISTERED UNDER A CAPABILITY")
    reg.register(Provider("qwen3-tts", "tts", "3.0", lambda t, **k: f"[qwen3:{t}]"))
    reg.register(Provider("piper", "tts", "1.2", lambda t, **k: f"[piper:{t}]"))
    reg.register(Provider("upper", "transform", "1", lambda t, **k: str(t).upper(),
                          deterministic=True))
    check("the pipeline asks for a CAPABILITY and gets a provider",
          reg.resolve("tts", prefer="qwen3-tts").name == "qwen3-tts")
    check("swapping to another provider needs no pipeline change",
          reg.resolve("tts", prefer="piper").name == "piper")
    check("two providers with no preference refuses — policy must choose",
          _refuses(lambda: reg.resolve("tts")))
    check("Qwen3-TTS is a registry entry, versioned, not code",
          reg.resolve("tts", prefer="qwen3-tts").ref == "qwen3-tts@3.0")
    refuses("an unregistered provider name is refused",
            lambda: reg.resolve("tts", prefer="elevenlabs"))

    print("\nTHE SYSTEM DESIGNS ITSELF — from a POLICY you program")
    def editorial(props: dict) -> dict:
        # your judgment, as deterministic rules
        if props["capability"] == "tts":
            if props.get("lang") not in ("en", "es", "fr"):
                return {"provider": "piper", "note": "lang unverified -> safe default"}
            return {"provider": "qwen3-tts",
                    "dub_policy": "compact" if props.get("chars", 0) > 140 else "natural"}
        return {"provider": "upper"}
    r_short = design(reg, "sha256:in", {"lang": "en", "chars": 80}, ["tts"], editorial)
    r_long = design(reg, "sha256:in", {"lang": "en", "chars": 200}, ["tts"], editorial)
    r_ja = design(reg, "sha256:in", {"lang": "ja", "chars": 50}, ["tts"], editorial)
    check("policy picks qwen3 natural for a short English line",
          r_short.steps[0].provider_ref == "qwen3-tts@3.0"
          and r_short.steps[0].params["dub_policy"] == "natural")
    check("policy picks compact for a long line — editorial judgment, in code",
          r_long.steps[0].params["dub_policy"] == "compact")
    check("policy falls to the safe provider for an unverified language",
          r_ja.steps[0].provider_ref == "piper@1.2")
    check("the same asset + same policy designs the SAME recipe (consistent voice)",
          design(reg, "sha256:in", {"lang": "en", "chars": 80}, ["tts"], editorial).id
          == r_short.id)

    print("\nTHE RECIPE IS CONTENT-ADDRESSED — the same product, anywhere, anytime")
    check("a recipe's id is a digest of its spec", r_short.id.startswith("recipe:"))
    check("identical recipes have identical ids across 'machines'",
          recipe_id("sha256:in", list(r_short.steps), 0) == r_short.id)
    check("changing a param changes the id — the product is what it is made of",
          r_short.id != r_long.id)
    check("changing the seed changes the id",
          Recipe("sha256:in", r_short.steps, seed=1).id != r_short.id)

    print("\nREPLAY IS THREE-VALUED — the recipe crosses; the model output is CHECKED")
    detreg = Registry().register(
        Provider("upper", "transform", "1", lambda t, **k: str(t).upper(),
                 deterministic=True))
    det = Recipe("hello", (Step("transform", "upper@1"),))
    once = replay(det, detreg)
    check("a deterministic replay with no seal is ZERO — recipe holds, not identity",
          once.tag is Z, once.why)
    sealed = once.value
    check("replaying the SAME deterministic recipe reproduces the sealed output — PLUS",
          replay(det, detreg, sealed_output_digest=sealed).tag is P)
    check("a deterministic recipe that yields a DIFFERENT sealed output is MINUS",
          replay(det, detreg, sealed_output_digest="sha256:wrong").tag is M)
    modelreg = Registry().register(
        Provider("qwen3-tts", "tts", "3.0", lambda t, **k: f"[audio:{t}]"))
    mod = Recipe("line", (Step("tts", "qwen3-tts@3.0"),))
    mv = replay(mod, modelreg, sealed_output_digest="sha256:different")
    check("a MODEL recipe that diverges is ZERO, not MINUS — divergence is expected",
          mv.tag is Z, mv.why)

    print("\nTHE FAMILY INVARIANT")
    refuses("bool(a replay verdict) raises rather than reading False",
            lambda: bool(replay(det, detreg)))

    print()
    if fails:
        print(f"FAILED — {len(fails)} of {n} check(s):")
        for f in fails:
            print("  · " + f)
        return 1
    print("DIASKEUE REGISTRY WITNESS HOLDS — models are providers resolved by\n"
          "  capability (nothing hardcoded), the pipeline designs itself from a policy\n"
          "  you program, and a product is a content-addressed recipe reproducible\n"
          "  anywhere — with a three-valued replay that checks the model, never assumes.")
    return 0


def _refuses(fn) -> bool:
    try:
        fn()
        return False
    except Exception:
        return True


if __name__ == "__main__":
    sys.exit(_witness())
