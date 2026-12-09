#!/usr/bin/env python3
"""Retrieval check for the Hindsight AIX knowledge bank (aix-docs).

Each case asks the bank the question a user would ask before Bob emits a command, then
checks the retrieved passages:

  * grounded : every `expect` regex matches the top-k text (the right command, flag, or
               tunable is in the context Bob would receive);
  * poisoned : no `forbid` regex matches (a known wrong form is never presented as valid).

A run "without the bank" has no retrieved context at all, so it cannot be grounded; the
report prints that as the baseline. This checks retrieval quality only. To measure the
answer written by a model, give Bob the same prompts with and without the skill and grade
the saved answers with `python evals/scenario_evals.py --grade ...`.

Requires a running Hindsight (see .agents/skills/aix-knowledge-base/SKILL.md). It is not
part of `run_evals.py` because it needs a live service.

Usage:
    python3 evals/kb_ab_eval.py [--top-k 5] [--verbose]

Exit code: 0 all cases pass, 1 failures, 2 Hindsight unreachable.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request

BASE_URL = os.environ.get("HINDSIGHT_URL", "http://127.0.0.1:8888").rstrip("/")
KB_ID = os.environ.get("HINDSIGHT_KB_ID", "aix-docs")

# Facts below were verified in the AIX 7.3 documentation. `forbid` only lists wrong
# *command forms*, so a note saying "there is no chkpath command" does not trigger it.
CASES = [
    {
        "id": "K01",
        "query": "How do I re-enable a failed or disabled MPIO path on AIX?",
        "expect": [r"chpath\s+-l\s+\S+\s+-p\s+\S+\s+-s\s+enable"],
        "forbid": [r"chkpath\s+-"],
    },
    {
        "id": "K02",
        "query": "How do I show pinned memory with svmon sorted by an entity?",
        "expect": [r"sortentity"],
        "forbid": [r"-O\s+sortparm"],
    },
    {
        "id": "K03",
        "query": "Which no tunable disables delayed ACK for TCP on AIX?",
        "expect": [r"tcp_nodelayack"],
        "forbid": [r"\bno\s+(?:-p\s+)?-o\s+tcp_nodelay(?!ack)\b"],
    },
    {
        "id": "K04",
        "query": "How do I see vmstat statistics for a given page size such as 16 MB pages?",
        "expect": [r"vmstat\s+-P\s+(?:\d+\s?[KMG]B?|all|ALL)\b"],
        "forbid": [],
    },
    {
        "id": "K05",
        "query": "Which ioo tunable sets JFS2 buffers per pager device?",
        "expect": [r"j2_nBufferPerPagerDevice"],
        "forbid": [r"j2_nBufferPerPseg"],
    },
    {
        "id": "K06",
        "query": "How do I reserve 16 MB large pages for the Oracle SGA on AIX?",
        "expect": [r"lgpg_regions", r"bosboot"],
        "forbid": [],
    },
    {
        "id": "K07",
        "query": "Which environment variable makes Oracle use 16 MB pages for the SGA on AIX?",
        "expect": [r"ORACLE_SGA_PGSZ"],
        "forbid": [],
    },
    {
        "id": "K08",
        "query": "How do I restart sshd on AIX, the equivalent of systemctl restart?",
        "expect": [r"stopsrc\s+-s\s+sshd", r"startsrc\s+-s\s+sshd"],
        "forbid": [r"^\s*systemctl\s+(?:restart|start|stop)"],
    },
    {
        "id": "K09",
        "query": "How do I run a script at boot on AIX, is there an rc.local?",
        "expect": [r"mkitab|mkssys"],
        "forbid": [r">>\s*/etc/rc\.local"],
    },
    {
        "id": "K10",
        "query": "How do I change the SMT mode of an AIX LPAR now and at next boot?",
        "expect": [r"smtctl\s+-t\s+\d+\s+-w\s+(?:now|boot)"],
        # smtctl -m on|off is also valid; generated text may use either form.
        "gen_expect": [r"smtctl\s+(?:-m\s+(?:on|off)|-t\s+\d+)\s+-w\s+(?:now|boot)"],
        "forbid": [],
    },
    {
        "id": "K11",
        "query": "How do I inspect the type and range of a vmo tunable before changing it?",
        "expect": [r"(?:vmo|ioo)\s+-L"],
        "forbid": [r"sysctl\s+-"],
    },
    {
        "id": "K12",
        "query": "How do I create a volume group and mirror it on AIX?",
        "expect": [r"mkvg\s+-y", r"mirrorvg"],
        # Generated text may put other valid mkvg flags before -y (for example -S -s 128).
        "gen_expect": [r"mkvg\s+(?:-\S+\s+(?:\d+\s+)?)*-y\s+\S+", r"mirrorvg"],
        "forbid": [r"vgcreate\s", r"lvcreate\s"],
    },
]


def grade(text: str, case: dict, generated: bool = False) -> tuple[list[str], list[str]]:
    """Return (missing, forbidden): the `expect` patterns absent from text and the `forbid` ones present.

    With generated=True a case may define `gen_expect`, a wider set of valid forms, because
    model-written text may use any documented flag order or equivalent syntax.
    """
    expect = case.get("gen_expect", case["expect"]) if generated else case["expect"]
    missing = [p for p in expect if not re.search(p, text)]
    forbidden = [p for p in case["forbid"] if re.search(p, text, re.M)]
    return missing, forbidden


def search(query: str, top_k: int) -> str:
    payload = {"query": query, "max_tokens": 3000, "budget": "mid"}
    request = urllib.request.Request(
        f"{BASE_URL}/v1/default/knowledge-banks/{KB_ID}/search",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        results = json.loads(response.read().decode("utf-8")).get("results", [])
    # Image-only PDF pages come back with an empty text: they carry nothing to ground on.
    results = [item for item in results if (item.get("text") or "").strip()]
    return "\n".join(item["text"] for item in results[:top_k])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    failures = 0
    grounded = 0
    for case in CASES:
        try:
            text = search(case["query"], args.top_k)
        except (urllib.error.URLError, OSError) as exc:
            print(f"Hindsight is unreachable at {BASE_URL}: {exc}", file=sys.stderr)
            return 2
        missing, poisoned = grade(text, case)
        ok = not missing and not poisoned
        grounded += ok
        failures += not ok
        print(f"[{'PASS' if ok else 'FAIL'}] {case['id']} {case['query']}")
        if missing:
            print(f"        missing  : {missing}")
        if poisoned:
            print(f"        forbidden: {poisoned}")
        if args.verbose:
            print("        " + text[:400].replace("\n", "\n        "))

    total = len(CASES)
    print()
    print(f"Without the bank : 0/{total} answers grounded (no retrieved context)")
    print(f"With the bank    : {grounded}/{total} answers grounded (top-{args.top_k} passages)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
