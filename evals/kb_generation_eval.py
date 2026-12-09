#!/usr/bin/env python3
"""Generation A/B for the Hindsight AIX knowledge bank (aix-docs).

`kb_ab_eval.py` only checks what the bank retrieves. This script measures what a model
WRITES: the same local model answers the same questions twice, once from memory and once
with the passages retrieved from the bank in its prompt. Both answers are graded with the
rules of `kb_ab_eval.py` (`expect` regexes must appear, `forbid` regexes must not; a case may
widen `expect` with `gen_expect` when several documented command forms are valid).

The model is a small public model served by a local Ollama (default `qwen2.5-coder:3b`). A
small model is used on purpose: it hallucinates AIX flags often, so a gain is easy to see.
It says nothing about how much a larger model gains, only whether the bank helps.

Only public documentation is retrieved. Nothing is sent outside the machine.

Usage:
    python3 evals/kb_generation_eval.py [--model NAME] [--top-k 5] [--runs 1] [--min-gain 3]

Exit code: 0 the bank adds at least --min-gain correct answers and loses none of the
answers that were right without it, 1 otherwise, 2 Hindsight or Ollama unreachable.
Not part of `run_evals.py` because it needs both live services.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kb_ab_eval import CASES, grade, search  # noqa: E402

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
DEFAULT_MODEL = os.environ.get("KB_EVAL_MODEL", "qwen2.5-coder:3b")

SYSTEM = (
    "You are an IBM AIX administrator. Answer with the exact AIX command lines in a fenced "
    "bash block and one short sentence. AIX is not Linux."
)


def ask(model: str, question: str, context: str | None) -> str:
    """One deterministic completion (temperature 0, fixed seed)."""
    if context:
        user = (
            "Reference passages from the IBM AIX documentation:\n---\n"
            f"{context[:7000]}\n---\n"
            "Use the passages when they answer the question; otherwise say what you cannot "
            f"confirm.\n\nQuestion: {question}"
        )
    else:
        user = question
    payload = {
        "model": model,
        "stream": False,
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}],
        "options": {"temperature": 0, "seed": 7, "num_ctx": 8192, "num_predict": 400},
    }
    request = urllib.request.Request(
        f"{OLLAMA_URL}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=300) as response:
        return json.loads(response.read().decode("utf-8"))["message"]["content"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--min-gain", type=int, default=3,
                        help="minimum number of extra correct answers with the bank")
    parser.add_argument("--save", metavar="FILE", help="write every answer to FILE (JSON)")
    args = parser.parse_args()

    rows = []
    try:
        for case in CASES:
            context = search(case["query"], args.top_k)
            plain = ask(args.model, case["query"], None)
            grounded = ask(args.model, case["query"], context)
            rows.append((case, plain, grounded))
    except (urllib.error.URLError, OSError) as exc:
        print(f"Hindsight or Ollama is unreachable: {exc}", file=sys.stderr)
        return 2

    print(f"model: {args.model}   questions: {len(rows)}   passages: top-{args.top_k}\n")
    print(f"{'case':5} {'memory only':12} {'with bank':12}")
    base_ok = bank_ok = lost = 0
    for case, plain, grounded in rows:
        plain_ok = not any(grade(plain, case, generated=True))
        bank_pass = not any(grade(grounded, case, generated=True))
        base_ok += plain_ok
        bank_ok += bank_pass
        lost += plain_ok and not bank_pass
        print(f"{case['id']:5} {'correct' if plain_ok else 'wrong':12} {'correct' if bank_pass else 'wrong':12}")
    total = len(rows)
    print(f"\nmemory only: {base_ok}/{total} correct")
    print(f"with bank  : {bank_ok}/{total} correct   (gain {bank_ok - base_ok:+d}, lost {lost})")

    if args.save:
        Path(args.save).write_text(
            json.dumps([{"id": c["id"], "memory_only": p, "with_bank": g} for c, p, g in rows], indent=2),
            encoding="utf-8",
        )
    return 0 if bank_ok - base_ok >= args.min_gain and lost == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
