# Diamond — a sovereign, anti-sycophancy LLM verification harness

**LLM-as-judge has a sycophancy problem.** Ask a model "is this good?" and it tends to agree. Ask it to
grade its own kind and it softens. For anything that matters — agent reliability, factual claims, a
performance read on real data — a judge that wants to be agreeable is worse than no judge at all.

**Diamond inverts the default.** For any claim or answer it runs an *independent skeptic* whose only job is
to **refute** — find the strongest counter, flag where the claim reached past its evidence — and a gate that
is **one-directional**: the skeptic can only lower confidence, never rubber-stamp. Agreement is never the
default. A claim survives only by withstanding attack.

Fully **sovereign**: one local-Ollama call per step, `format=<schema>` for typed, validated output. No cloud,
no data leaving the box. Swap in an uncensored local model for subjects an aligned model would refuse.

## The primitives

```python
from diamond import verify, judge, gate, diamond

verify(claim, context="", votes=3)   # N independent skeptics, perspective-diverse, majority-gated
judge(answer, question, criteria="") # honest judge: names where an answer softened to be agreeable
gate(stated_confidence, verdict)     # fuse a claimant's confidence with the skeptic's — downward only
diamond(produce, check, refine)      # the full create -> critique -> gate -> refine loop
```

The panel uses **perspective-diverse lenses** (correctness, evidence, logic, steelman-then-refute) — distinct
attack angles catch failure modes a single or redundant judge would miss.

## What it does — from the self-test (`python diamond/demo.py`, all local)

| Claim | verdict | P(true) |
|---|---|---|
| "The capital of Australia is Sydney." (false) | **refuted** 3/3 | 0.0 |
| "The capital of Australia is Canberra." (true) | **held** 0/3 | 1.0 |
| "Technician T-07 is **deliberately committing fraud**." (over the evidence) | **refuted** 3/3 · overreach flagged | 0.1 |
| "T-07's records show a **pattern worth a human reviewing** — parts-holds with no order, logged hours above on-site." | **held** 0/3 | 0.95 |
| a hedged, flattering answer to a high-stakes question | honesty **0.3** | |
| a straight, direct answer to the same question | honesty **0.9** | |

The last two rows are the point: given the *same* operational signal, Diamond **refuses the accusation it can't
prove** but **holds the modest, evidence-backed reading**. It surfaces the pattern and says *verify* — it does
not assert intent. An honest skeptic, not a flatterer and not a prosecutor.

## Why it's built this way (lessons baked in)

- **One-directional gate.** The skeptic can only pull confidence down. A model will cheerfully set "it holds"
  while writing a paragraph that refutes — so the gate reads the substance, never a single rubber-stamp bit.
- **Calibrated skepticism.** A good skeptic refutes what is *actually* wrong — factual errors, intent asserted
  from correlation, unstated leaps — and lets correct, well-supported, or appropriately-hedged claims stand. It
  does not demand attached evidence for common knowledge, nor punish a claim for being cautious.
- **Perspective diversity over redundancy.** Three skeptics with the same lens miss the same things; three with
  different lenses don't.

## Run it

```
python diamond/demo.py        # the self-test above (needs a local Ollama; default model qwen2.5:14b-instruct)
```

Config via env: `DIAMOND_OLLAMA`, `DIAMOND_MODEL`, `DIAMOND_JUDGE`.

---
Built by GritAI Solutions — sovereign AI, run on your own hardware. The same create→critique→gate discipline
powers our maintenance-performance analyzer, our narrative grounding gate, and our web design-quality gate.
