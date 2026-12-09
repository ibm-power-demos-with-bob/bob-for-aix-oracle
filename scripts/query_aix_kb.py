#!/usr/bin/env python3
"""Query the local Hindsight knowledge bank that holds the AIX reference notes.

Usage:
    python3 scripts/query_aix_kb.py "how to enable a disabled MPIO path"
    python3 scripts/query_aix_kb.py --max-tokens 2000 --json "vmo large pages for Oracle SGA"

Environment:
    HINDSIGHT_URL    Hindsight API base URL (default: http://127.0.0.1:8888)
    HINDSIGHT_KB_ID  Knowledge bank id (default: aix-docs)

Exit codes: 0 = results printed, 1 = no result, 2 = Hindsight unreachable.
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

BASE_URL = os.environ.get("HINDSIGHT_URL", "http://127.0.0.1:8888").rstrip("/")
KB_ID = os.environ.get("HINDSIGHT_KB_ID", "aix-docs")


def search(query: str, max_tokens: int, budget: str) -> dict:
    """Run a semantic search on the knowledge bank and return the raw JSON."""
    payload = {"query": query, "max_tokens": max_tokens, "budget": budget}
    request = urllib.request.Request(
        f"{BASE_URL}/v1/default/knowledge-banks/{KB_ID}/search",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read().decode("utf-8"))


def render(result: dict) -> str:
    """Return the passages of a search result as plain text."""
    items = result.get("results") or result.get("passages") or []
    blocks = []
    for item in items:
        text = item.get("text") or item.get("content") or ""
        if not text.strip():
            continue  # image-only PDF page: nothing to read
        source = item.get("filename") or item.get("document_id") or ""
        page = item.get("page")
        label = f"{source}, page {page}" if page else source
        blocks.append(f"--- {label}\n{text}".rstrip())
    return "\n\n".join(blocks)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("query", help="natural-language question about AIX")
    parser.add_argument("--max-tokens", type=int, default=1500)
    parser.add_argument("--budget", default="mid", choices=["low", "mid", "high"])
    parser.add_argument("--json", action="store_true", help="print the raw JSON")
    args = parser.parse_args()

    try:
        result = search(args.query, args.max_tokens, args.budget)
    except (urllib.error.URLError, OSError) as exc:
        print(f"Hindsight is unreachable at {BASE_URL}: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(result, indent=2))
        return 0
    text = render(result)
    if not text:
        print("No result.", file=sys.stderr)
        return 1
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
