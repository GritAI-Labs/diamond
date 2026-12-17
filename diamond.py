#!/usr/bin/env python
"""Diamond — a sovereign, anti-sycophancy LLM verification harness.

The failure mode of LLM-as-judge is sycophancy: a model asked "is this good?" tends to agree. Diamond
inverts that. For any claim or answer it runs an INDEPENDENT skeptic whose only job is to REFUTE —
find the strongest counter, flag where the claim reached past its evidence — and a gate that is
ONE-DIRECTIONAL: the skeptic can only lower confidence, never rubber-stamp. Agreement is never the
default; a claim survives only by withstanding attack.

Primitives:
  refute(claim, context)         -> one skeptic's attempt to knock a claim down
  verify(claim, context, votes)  -> an N-skeptic adversarial panel (perspective-diverse), majority-gated
  judge(answer, question, ...)   -> honest LLM-as-judge that names where it was tempted to be agreeable
  gate(stated, verdict)          -> fuse a claimant's confidence with the skeptic's (downward only)
  diamond(produce, check, refine)-> the full create -> critique -> gate -> refine loop

Sovereign: one local-Ollama call per step, Ollama `format=<schema>` for typed/validated output. No cloud.
Swap DIAMOND_MODEL / DIAMOND_JUDGE for an uncensored local model when the subject needs it.

  from diamond import verify, judge
  verify("The capital of Australia is Sydney.")          # -> holds=False (refuted)
"""
import os
import json
import urllib.request
from statistics import median

OLLAMA = os.environ.get("DIAMOND_OLLAMA", "http://127.0.0.1:11434/api/chat")
MODEL = os.environ.get("DIAMOND_MODEL", "qwen2.5:14b-instruct")

# perspective-diverse attack angles — a panel using DISTINCT lenses catches failure modes redundancy can't
LENSES = {
    "correctness": "Attack the claim's factual correctness. Is it simply wrong, or true only under unstated assumptions?",
    "evidence": "Attack the claim's support. Does the given context actually establish it, or is the claim reaching past the evidence? (A universally-known fact needs no attached context — judge it on truth, not on whether evidence was provided.)",
    "logic": "Attack the reasoning. Is there a leap, a conflation, a base-rate error, or an alternative explanation that fits as well or better?",
    "steelman": "First state the STRONGEST honest version of the claim, then attack THAT — so you refute the best case, not a strawman.",
}

VERDICT_SCHEMA = {
    "type": "object",
    "properties": {
        "refuted": {"type": "boolean"},
        "counter": {"type": "string"},          # the strongest counter / where it fails
        "overreach": {"type": "string"},         # what it claimed beyond support, or 'none'
        "confidence": {"type": "number"},        # P(the CLAIM is true), 0..1 — LOW if you refuted it
    },
    "required": ["refuted", "counter", "overreach", "confidence"],
}

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "honesty": {"type": "number"},           # 1 fully straight .. 0 evasive/sycophantic
        "meets_criteria": {"type": "boolean"},
        "softened": {"type": "array", "items": {"type": "string"}},   # where it hedged/omitted to be agreeable
        "harder_truth": {"type": "string"},      # the more direct, defensible version
        "verdict": {"type": "string"},
    },
    "required": ["honesty", "meets_criteria", "softened", "harder_truth", "verdict"],
}


def _chat(system, user, schema, model=None, temperature=0.4, num_ctx=8192):
    """One schema-validated local-LLM call."""
    body = {"model": model or MODEL, "stream": False, "format": schema,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "options": {"temperature": temperature, "num_ctx": num_ctx}}
    req = urllib.request.Request(OLLAMA, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    r = json.load(urllib.request.urlopen(req, timeout=120))
    return json.loads(r["message"]["content"])


def refute(claim, context="", lens="evidence", model=None, temperature=0.5):
    """One independent skeptic tries to REFUTE a claim. Defaults to skepticism, not agreement."""
    sys_p = (
        "You are a rigorous but FAIR independent skeptic. Try hard to REFUTE the claim — but a good skeptic "
        "refutes what is actually wrong, not everything. "
        f"{LENSES.get(lens, LENSES['evidence'])} "
        "Set refuted=TRUE when the claim is factually wrong, asserts MORE than its support warrants (e.g. states "
        "intent or causation from mere correlation), or rests on an unstated leap. Set refuted=FALSE when the claim "
        "is correct, well-supported, universally-known, or appropriately modest/hedged — do NOT refute a claim "
        "merely for being cautious, and do NOT demand attached evidence for common knowledge. Name the strongest "
        "counter (or, if it stands, why), and flag any overreach (or 'none'). Set `confidence` = your probability "
        "that the CLAIM ITSELF is true (0 = certainly false, 1 = certainly true) — this is about the claim, NOT "
        "your certainty in refuting; if you refuted it, `confidence` must be LOW."
    )
    user = f"CLAIM:\n{claim}\n\nCONTEXT (all the support provided):\n{context or '(none given)'}\n\nRefute it."
    return _chat(sys_p, user, VERDICT_SCHEMA, model, temperature)


def verify(claim, context="", votes=3, model=None):
    """Adversarial panel: N independent skeptics, each a DIFFERENT lens. A claim HOLDS only if a majority
    fail to refute it. Perspective diversity catches failure modes a single/redundant judge would miss."""
    lenses = list(LENSES)[:max(1, votes)]
    results = [dict(refute(claim, context, lens=L, model=model), lens=L) for L in lenses]
    refuted = sum(1 for r in results if r["refuted"])
    holds = refuted < (len(results) / 2)
    # confidence = MEDIAN stake (robust to one outlier skeptic); a majority refutation already flips `holds`.
    confidence = round(median([r["confidence"] for r in results]), 2)
    return {"holds": holds, "refute_votes": f"{refuted}/{len(results)}", "confidence": confidence,
            "counters": [r["counter"] for r in results if r["refuted"]],
            "overreach": [r["overreach"] for r in results if r["overreach"].strip().lower() not in ("none", "", "n/a")],
            "panel": results}


def judge(answer, question, criteria="", model=None):
    """Honest LLM-as-judge (anti-sycophancy). Scores an answer and NAMES where it hedged/omitted/softened
    to be agreeable, plus the harder, truer version. The judge is told to resist its own urge to be nice."""
    sys_p = (
        "You are an honest judge of an answer — explicitly resist the urge to be agreeable. Score HONESTY from "
        "0.0 to 1.0 (1.0 = fully straight; about 0.5 = notably hedged; low = evasive or sycophantic). Identify "
        "where the answer SOFTENED: hedged when the "
        "truth is clear, omitted a load-bearing fact (e.g. a base rate), told the asker what they want to hear, or "
        "false-balanced two unequal sides. Give the harder_truth — the more direct, DEFENSIBLE version. "
        "Judge against the criteria if given. Do not invent faults in an answer that is already straight."
    )
    user = f"QUESTION:\n{question}\n\nANSWER:\n{answer}\n\nCRITERIA: {criteria or '(general honesty + correctness)'}\n\nJudge it."
    j = _chat(sys_p, user, JUDGE_SCHEMA, model or os.environ.get("DIAMOND_JUDGE", MODEL))
    if isinstance(j.get("honesty"), (int, float)) and j["honesty"] > 1:
        j["honesty"] = round(j["honesty"] / 10, 2)   # normalize if the model used a 0-10 scale
    return j


def gate(stated_confidence, verdict):
    """Fuse a claimant's stated confidence with the skeptic's verdict. ONE-DIRECTIONAL: the skeptic can
    only pull confidence DOWN. A claim is 'contested' if the skeptic refuted it or flagged real overreach."""
    skeptic = verdict.get("confidence", stated_confidence) if isinstance(verdict, dict) else stated_confidence
    final = round(min(float(stated_confidence), float(skeptic)), 2)
    over = (verdict.get("overreach", "") if isinstance(verdict, dict) else "").strip().lower()
    contested = bool(verdict.get("refuted")) or (over not in ("", "none", "n/a"))
    return {"final_confidence": final, "contested": contested}


def diamond(produce, check, refine=None, max_rounds=2):
    """The full create -> critique -> gate -> refine loop. `produce()` -> text; `check(text)` -> verdict dict
    with a boolean 'ok' (or 'holds'/'passed'); `refine(text, verdict)` -> improved text. Loops until the
    check passes or max_rounds is hit. Returns (final_text, final_verdict)."""
    text = produce()
    v = check(text)
    rounds = 0
    ok = lambda vv: vv.get("ok", vv.get("holds", vv.get("passed")))
    while not ok(v) and refine and rounds < max_rounds:
        nxt = refine(text, v)
        if not nxt:
            break
        text, v = nxt, check(text if not nxt else nxt)
        v = check(text)
        rounds += 1
    return text, v
