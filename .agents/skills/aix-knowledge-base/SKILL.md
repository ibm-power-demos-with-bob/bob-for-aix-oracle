---
name: aix-knowledge-base
description: >-
  Use before generating or reviewing IBM AIX commands, flags, kernel tunables, or
  Oracle-on-AIX settings when accuracy matters. Retrieves verified reference
  passages from a local Hindsight knowledge bank (aix-docs) so commands are
  grounded instead of recalled from memory. Covers starting Hindsight with Podman
  in WSL, querying the bank (script or MCP), and re-indexing. Trigger phrases:
  "Hindsight", "knowledge base", "aix-docs", "check this AIX command", "does this
  flag exist on AIX", "verify the tunable", "ground the answer", "search AIX docs",
  "index AIX documentation".
---

# AIX Knowledge Base (Hindsight) Skill

A local [Hindsight](https://github.com/vectorize-io/hindsight) knowledge bank named
`aix-docs` holds verified AIX 7.3 reference notes, the public AIX 7.3 PDF manuals, and the
skills, rules, and recipes of this repository. Querying it before writing a command
reduces invented flags (for example `chkpath`, `no -o tcp_nodelay`, `svmon -O sortparm`).

Embeddings, reranking, and storage are local. **No LLM key is needed** for
knowledge banks.

## This skill is optional

Nothing else in the repository depends on it. The `aix`, `oracle-aix`, and `ansible-aix`
skills work without it and only point here as an optional extra.

1. Check once per task that the bank answers (health check below). Exit code 2 from
   `python3 scripts/query_aix_kb.py`, or a connection error, means Hindsight is **not running**.
2. If it is not running, do **not** start it unasked and do not block the task. Tell the
   user the answer is not grounded in the bank, then verify each uncertain command on the
   system (`man <cmd>`, `<cmd> -?`, `vmo -L <tunable>`). Never invent a flag to fill a gap.
3. If it answers, query before emitting any command you are not sure of, and prefer the
   passage over memory when they disagree.

## Confidentiality

The bank holds **public** material only: the AIX 7.3 documentation and PDFs published on
ibm.com/docs, plus this repository. Keep it that way.

- Never index IBM-internal documents, customer data, hostnames, addresses, keys, passwords,
  instance identifiers, or output copied from a customer system.
- Use the public documentation search (`ibm_docs_multi_blue`, `instance="prod"`), never an
  internal collection or portal, to verify a command before it goes into a reference note.
- The downloaded PDFs stay in `work/` (ignored by git). Do not commit them or paste long
  manual passages into the repository; write short original notes instead.
- `python evals/run_evals.py` fails if a private address, key, instance identifier,
  internal source, or PDF is committed.

## When to Query

Query the bank **before answering** when the answer contains any of:

- an AIX command with options you are not 100% sure of (`svmon`, `vmstat`, `lspath`,
  `chpath`, `smtctl`, `mklv`, `chfs`, `emgr`, `nim`, ...);
- a tunable name for `vmo`, `ioo`, `no`, or `schedo`, or its restricted/reboot type;
- an Oracle-on-AIX setting (`ORACLE_SGA_PGSZ`, `lgpg_regions`, `LDR_CNTRL`, AIO, ASM);
- a procedure order (for example `bosboot` after `vmo -r`).

Skip the query for trivial, well-known commands (`lsvg`, `df -g`, `errpt`).

## Query

```bash
python3 scripts/query_aix_kb.py "how to re-enable a failed MPIO path"
python3 scripts/query_aix_kb.py --max-tokens 2500 "vmo large pages for Oracle SGA"
python3 scripts/query_aix_kb.py --json "svmon pinned memory sort"
```

Environment: `HINDSIGHT_URL` (default `http://127.0.0.1:8888`), `HINDSIGHT_KB_ID`
(default `aix-docs`). Exit code 2 means Hindsight is not running.

With the MCP server registered (see below), call the `search_knowledge_bank` tool
instead; the bank id is fixed by the URL `/mcp/kb/aix-docs/`.

### Query tips

- Ask a **short natural-language question** about one topic, not a whole task.
- Run one query per command or tunable you are about to emit.
- Prefer the passage text over memory when they disagree. If the bank has no answer,
  say so and show how to verify on the system (`man <cmd>`, `vmo -L <tunable>`,
  `<cmd> -?`). Never invent a flag to fill the gap.
- The bank holds curated notes plus the public PDF manuals, but only the PDFs actually
  indexed (see the limits below). Absence of a hit is not proof that a command does not
  exist.

## Start Hindsight (Podman in WSL)

```bash
podman pull ghcr.io/vectorize-io/hindsight:latest
podman run -d --name hindsight -p 8888:8888 -p 9999:9999 \
  -e HINDSIGHT_API_LLM_API_KEY=dummy \
  -e HINDSIGHT_API_KB_EMBEDDINGS_PROVIDER=text \
  -v hindsight-text-data:/home/hindsight/.pg0 \
  ghcr.io/vectorize-io/hindsight:latest
```

- `HINDSIGHT_API_KB_EMBEDDINGS_PROVIDER=text` is important for PDFs. The default knowledge
  bank embedder is a multimodal model (EmbeddingGemma 2) that embeds every PDF page as an
  image on CPU: a 38-page PDF took 11 to 13 minutes, so the 48 official PDFs (about
  14,000 pages) would take days. The `text` provider embeds the PDF text layer with the
  small local model: a 258-page PDF took 203 s, and retrieval quality on the PDF pages was
  the same on the questions tried. The AIX manuals are text, so nothing is lost.
- **GPU option (NVIDIA on the Windows host, through Ollama).** Hindsight publishes no CUDA
  image: its documented CUDA route is a custom build (`docker/docker-compose/cuda/`) that
  needs the NVIDIA Container Toolkit and only speeds up in-process PyTorch models. Podman
  in WSL has no toolkit here, so offload embeddings instead to an OpenAI-compatible server
  that already owns the GPU, for example Ollama on Windows with `nomic-embed-text`
  (`ollama pull nomic-embed-text`). The knowledge bank reads a dedicated text-embedder
  setting. Ollama listens on Windows loopback only, so the container cannot reach it
  directly: run `python scripts/ollama_relay.py <wsl-gateway-ip>` on Windows (a plain TCP
  relay from that address, port 11435, to `127.0.0.1:11434`; the gateway IP is the
  `default via` address of `ip route` in WSL). Keep it running for as long as the bank is
  queried, because every search embeds the question through Ollama. Then:

  ```bash
  podman run -d --name hindsight -p 8888:8888 -p 9999:9999 \
    -e HINDSIGHT_API_LLM_API_KEY=dummy \
    -e HINDSIGHT_API_KB_EMBEDDINGS_PROVIDER=text \
    -e HINDSIGHT_API_KB_TEXT_EMBEDDINGS_PROVIDER=openai \
    -e HINDSIGHT_API_KB_TEXT_EMBEDDINGS_OPENAI_BASE_URL=http://<wsl-gateway-ip>:11435/v1 \
    -e HINDSIGHT_API_KB_TEXT_EMBEDDINGS_OPENAI_MODEL=nomic-embed-text \
    -e HINDSIGHT_API_KB_TEXT_EMBEDDINGS_OPENAI_API_KEY=ollama \
    -e HINDSIGHT_API_KB_TEXT_EMBEDDINGS_OPENAI_BATCH_SIZE=64 \
    -e "HINDSIGHT_API_KB_TEXT_EMBEDDINGS_QUERY_PREFIX=search_query: " \
    -e "HINDSIGHT_API_KB_TEXT_EMBEDDINGS_PASSAGE_PREFIX=search_document: " \
    -v hindsight-ollama-data:/home/hindsight/.pg0 \
    ghcr.io/vectorize-io/hindsight:latest
  ```

  Measured on an RTX A1000 Laptop (4 GB): the GPU embeds about 30 passages per second on its
  own, but a single PDF upload is limited by the page rendering and the ingest pipeline
  (about 1.8 pages per second), so upload **several PDFs at once** (four parallel
  `index_aix_knowledge.py --pdf-only --only <name>` processes gave about 4 to 5 pages per
  second overall). Hindsight refuses a PDF above 2000 pages (`bostechref_pdf.pdf` has 2494).
  The relay must stay up while the container runs; the Ollama model must stay pulled.
- The data volume keeps the bank across restarts. Restart an existing container with
  `podman start hindsight`; it needs about 45 seconds to be ready.
- Changing the embedder needs a new volume: vectors from two models cannot be mixed.
- API: `http://127.0.0.1:8888` (reachable from Windows). Control plane: port 9999.
- The dummy LLM key only causes a non-blocking 401 for memory banks (retain/reflect),
  which this skill does not use.

Health check:

```bash
curl -s http://127.0.0.1:8888/v1/default/knowledge-banks/aix-docs
```

The JSON must show `ready_count` equal to `document_count` and `failed_count` of 0.

## Register the MCP Server (optional)

Add to `.bob/mcp.json` under `mcpServers`:

```json
"hindsight-aix-docs": {
  "type": "streamable-http",
  "url": "http://127.0.0.1:8888/mcp/kb/aix-docs/",
  "disabled": false,
  "alwaysAllow": ["search_knowledge_bank"]
}
```

## (Re)index the Bank

```bash
python3 scripts/index_aix_knowledge.py                 # notes + repository content
python3 scripts/index_aix_knowledge.py --pdfs          # ... and every official AIX PDF
python3 scripts/index_aix_knowledge.py --pdf-only --only commands --only network_pdf
python3 scripts/index_aix_knowledge.py --pdf-only --list
```

The script creates the bank if needed, writes the hand-verified reference chapters,
and ingests this repository's skills, rules, and recipes. Unchanged documents are
skipped, so it is safe to re-run after editing a skill. Run it from WSL: the Windows
Python may sit behind a TLS-intercepting proxy.

`--pdfs` reads the official list at
`https://www.ibm.com/docs/en/aix/7.3.0?topic=aix-pdfs` (48 PDFs, about 93 MB: the AIX
commands, operating system, device, network, performance and security manuals, technical
references, and the 7.3.x release notes), downloads each one into `work/aix-pdfs/`
(ignored by git) and uploads it to Hindsight. A PDF already in the bank is skipped, so an
interrupted run resumes where it stopped. `curl` must be installed: IBM's edge refuses
the Python HTTP client, and the script does not impersonate a browser.

A PDF passage is one page, so a search hit carries the page number (`page` in the JSON,
printed by `query_aix_kb.py --json`). Tell the user the manual and page when you rely on
one.

Indexing on CPU runs at about 1.3 pages per second even with the `text` provider (about
3 hours for the 48 PDFs). With the GPU option above and four PDFs uploaded in parallel, about
15,000 pages took about 1 hour 20 minutes. Run `--pdfs` in the background; it resumes where
it stopped. A PDF above 2000 pages is split automatically when `pypdf` is installed
(`pip install pypdf`). Do not assume every PDF is in the bank: check
`GET /v1/default/knowledge-banks/aix-docs/documents` before claiming that a manual was
searched. PDFs made of page images only (such as `aixwnpgd.pdf`) have no text layer and add
noise, so skip them (`aixwnpgd`, `openglrf` and `kybdtech` were left out of the bank).

The hand-written reference chapters are curated notes: short, original, and each command
checked against the official documentation. The PDFs are the full public manuals.

## Rules for Adding Reference Content

1. Add only commands and flags **verified in the official IBM documentation**
   (AIX 7.3 on ibm.com/docs, or `man` on a live system).
2. Record corrections explicitly (for example "There is no `chkpath` command").
3. Never index unverified claims; remove them from the chapter instead.
4. Keep chapters in `REFERENCE_CHAPTERS` in
   [the indexing script](../../../scripts/index_aix_knowledge.py), in English.

## Validation

Three levels of evidence, from cheapest to most telling (details in `evals/README.md`):

| Check | Needs | What it proves |
|---|---|---|
| `python evals/run_evals.py` (`evals/kb_evals.py`) | nothing live | The grading rejects every known wrong form, the skill stays optional, and nothing confidential or copied is committed |
| `python evals/kb_ab_eval.py` | Hindsight | The bank returns the right command in the top-5 passages (12 of 12) |
| `python evals/kb_generation_eval.py` | Hindsight and Ollama | A model writes more correct commands with the passages than without (small public model: 0 of 12 alone, 7 of 12 with the bank, none lost) |

The generation check uses a small model on purpose, so it shows that the bank helps, not
by how much a larger model would gain. See `evals/README.md` for how to run each check.
