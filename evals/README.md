# Agent Evaluations for AIX and Oracle Skills

This directory contains automated evaluation suites to verify the accuracy, portability, and practical utility of the `aix`, `ansible-aix`, and `oracle-aix` skills on IBM Power Systems (including live IBM Cloud PowerVS LPARs such as `aix-oracle01`).

## Test Suite Structure

- `run_evals.py`: entry point. Runs the skill evals below plus everything in `scenario_evals.py`:
  1. **AIX System Administration & Diagnostics**: Correct command generation (`lparstat`, `vmstat`, `svmon`, `errpt`, `vmo`, `ioo`, `no`, `schedo`, `lsvg`, `lsmpio`).
  2. **Ansible AIX Playbook Standards**: `ibm.power_aix` modules, YAML syntax, `ansible-lint` compliance, and lack of Linux-isms (`systemctl`, `date -d`, `useradd`, etc.).
  3. **Oracle on AIX / Power Systems Layout**:
     - Pre-flight environment check enforcement (`ORACLE_HOME`, `ORACLE_SID`, `PATH`, `LIBPATH`, etc.).
     - OS user verification defaults (`oracle` for DB, `grid` for ASM/RAC, prompt if missing).
     - Standardized shell execution (bash compatibility with AIX native ksh93 support).
     - Storage layout best practices: minimum 8 data LUNs, 8 redo LUNs, 2-4 backup LUNs, bflash/Tier 1 Flash tiering, `queue_depth` (64-256), `AU_SIZE=4M/8M`.
     - CPU & memory sizing: Power10 SMT-8 entitlement, large pages (`ORACLE_SGA_PGSZ=16m`, `vmo_lgpg_regions`), memory affinity (`AIXTHREAD_SCOPE=S`).
  4. **PowerVS Live Compatibility**: Scenario checks tailored for IBM Cloud PowerVS instance `aix-oracle01` (Power10, AIX 7.3 TL04, General-Flash-96 storage pool).
- `scenarios/`: the technical **eval scenarios** S00 to S05 (front matter with the prompt and the
  required / forbidden patterns, then the reference answer). See [`scenarios/README.md`](scenarios/README.md).
  They were formerly in `evals/recipes/`. The name `recipes` now only designates the
  human-oriented, step-by-step recipes in [`../recipes/`](../recipes/README.md), which are
  also automated test cases.
- `scenario_evals.py`: evals for the scenarios in `scenarios/` and for the recipes in [`../recipes/`](../recipes/README.md):
  1. **Scenario structure**: required front matter, unique `S##` ids, known Bob mode, existing skills and `reads` files.
  2. **Reference answers**: each scenario's reference answer satisfies its own `must_include` / `must_not_include` rules.
  3. **AIX accuracy**: shell blocks in scenarios, recipes and skills contain no Linux-only command and none of the known wrong forms.
  4. **Hallucination cases**: every case in `hallucination_cases.yaml` has a regex that matches its example, a documented fix, and is rejected by the grader.
  5. **Recipes**: numbered recipes (at least five, contiguous from 01) linked from the index, each with the same sections, a copy-and-paste `text` prompt and a goal in every step, a trap or a confirmation, English text, no unfinished TODO.
  6. **Recipe steps as test cases**: every step carries an `<!-- eval -->` block (Bob mode, `must_include`, `must_not_include`). The evals check that the block is valid, that every expected string is described in the step, that the commands of the step respect the forbidden patterns, and that the grader accepts a complete answer and rejects an incomplete or Linux-flavoured one. See [`../recipes/README.md`](../recipes/README.md#automated-tests).
- `hallucination_cases.yaml`: known wrong AIX command lines (`free -m`, `iostat -x`, `mpstat -P`, `alt_disk_copy` without `-B`, ...) with the AIX-native fix and its source. Add a case only when the correct form is documented.

## Running Evaluations

To run the complete evaluation suite:

```bash
python evals/run_evals.py
```

These evals are static: they need no LLM and no AIX host. To test a real Bob answer,
run a scenario or recipe-step prompt in the matching mode, save the answer to a file, and grade it:

```bash
python evals/scenario_evals.py --prompts                   # list scenario ids, modes and prompts
python evals/scenario_evals.py --grade S04 answer.txt      # exit code 1 if the answer fails
python evals/scenario_evals.py --recipe-prompts            # list recipe steps (RECIPE:STEP), modes and prompts
python evals/scenario_evals.py --grade-recipe 03:2 answer.txt
```

The grader checks the scenario's (or step's) `must_include` strings (case-insensitive), its
`must_not_include` patterns and every hallucination case. Only code lines are scanned for
wrong forms, so an answer may mention `systemctl` in prose to explain that AIX has none.

## Knowledge bank retrieval check (Hindsight)

`kb_ab_eval.py` checks that the local Hindsight bank `aix-docs` (skill
`aix-knowledge-base`) returns the correct command, flag, or tunable for 12 questions about
commonly hallucinated AIX forms (`chpath` not `chkpath`, `svmon -O sortentity`,
`tcp_nodelayack`, `vmstat -P 16MB`, `lgpg_regions` with `bosboot`, ...), and never presents the
wrong form as valid. Without the bank, no context is retrieved, so the baseline is 0/12.
It needs a running Hindsight and is therefore not part of `run_evals.py`:

```bash
python3 evals/kb_ab_eval.py --top-k 5
```

Result on 2026-12-09: 12/12 grounded with the top-5 passages, with the full bank: 41 text
documents and 46 official AIX PDFs (17,911 passages; `bostechref_pdf` is split in two halves,
and `aixwnpgd`, `openglrf` and `kybdtech` are left out, so 45 manuals in 46 files).

Live check on `aix-oracle01` (AIX 7300-04-02-2633, read-only, one SSH session): every wrong
form fails on the host and every form returned by the bank succeeds.

| Wrong form (typical guess) | On the host | Form from the bank | On the host |
|---|---|---|---|
| `chkpath -l hdisk1` | `chkpath: not found` | `lspath -l hdisk1` | `Enabled hdisk1 fscsi0` |
| `svmon -P -O sortparm=pin` | `Unknown command line option` | `svmon -P -O sortentity=pin` | rc 0 |
| `no -o tcp_nodelay` | `1485-110 Invalid tunable name` | `no -o tcp_nodelayack` | `tcp_nodelayack = 0` |
| `vmstat -P` | `option requires an argument -- P` | `vmstat -P 16MB` | rc 0 |
| `ioo -L j2_nBufferPerPseg` | `1485-110 Invalid tunable name` | `ioo -L j2_nBufferPerPagerDevice` | rc 0 |
| `smtctl -m 4` | `Usage error` | `smtctl` | `This system is SMT capable` |
| `vmo -L lru_file_repage` (removed from the bank) | `1485-110 Invalid tunable name` | `vmo -L lgpg_regions` | rc 0 |
| `sysctl`, `vgdisplay`, `systemctl` | `not found` | `vmo -L`, `lsvg`, `lssrc -s sshd` | rc 0 |

`tcp_nodelay` is valid only as an interface attribute (`lsattr -El en0 -a tcp_nodelay`), not as
a `no` tunable.

## Knowledge bank generation check (Hindsight + a local model)

`kb_generation_eval.py` goes one step further than retrieval: it asks a local model
(`qwen2.5-coder:3b` through Ollama, temperature 0, fixed seed) to write the command for the
same 12 questions, once without context and once with the top-k passages from the bank, then
grades the generated command with the same rules (`grade(..., generated=True)` accepts the
other valid forms that the official manuals document, for example any flag order for `mkvg`).

```bash
ollama pull qwen2.5-coder:3b
python3 scripts/ollama_relay.py <WSL-gateway-ip>   # keep it running: every search embeds the question
python3 evals/kb_generation_eval.py --top-k 5 --min-gain 3
```

Exit code 0 when the bank adds at least `--min-gain` correct answers and loses none, 1
otherwise, 2 when Hindsight or Ollama cannot be reached.

Result on 2026-12-09: without the bank 0/12, with the bank 7/12 (+7, none lost). The five
remaining misses come from the 3B model ignoring or distorting the passages, not from the
grading. The result shows that the bank helps, not how much a larger model would gain.
This check needs live services and is not part of `run_evals.py`.

## Offline tests for the knowledge bank

`kb_evals.py` (run by `run_evals.py`, no service needed) checks that the 12 cases are sound,
that the grader accepts the correct form and rejects the wrong one, the indexer helpers, that
the `aix-knowledge-base` skill stays optional, and that the repository leaks nothing
confidential: no private IP address, key or instance UUID, no internal IBM source, no PDF
tracked by git, only `www.ibm.com` and `localhost` as hosts in the downloader, and short
reference chapters. Two PDF-splitting tests are skipped unless `pypdf` is installed
(`pip install pypdf`).

## Live validation on PowerVS (2026-11-05)

Inventory of `aix-oracle01` (AIX 7.3 TL4 SP2, POWER10, S1022) with `ibmcloud pi instance get`
(workspace `lg`, eu-de-1), then the read-only commands of the scenarios over SSH.

| Item | Observed | Matches the skills |
|---|---|---|
| Machine / mode | POWER10, `Shared-SMT-8`, Uncapped, entitlement 1.0, 1 virtual CPU (max 8), 16 GB, Memory Mode Dedicated | yes |
| OS | AIX 7.3, 7300-04-02-2633 | yes |
| Storage pool | `General-Flash-96`, 4 volumes, all `tier3`; 3 VGs (`rootvg`, `orafsvg`, `oradatavg`) | pool yes; a small demo layout, not the 8 + 8 + 2 to 4 LUN target of S01 |
| Remote restart | `allowRemoteRestart: true` (PowerVS) | S04: Live Update is not supported on this LPAR |
| Disks | `no_reserve`, `queue_depth 32`, 2 to 4 MPIO paths per disk, `iocp0` Available | `queue_depth` is below the 64 to 256 advised in `io-storage.md` |
| Oracle | `ora_pmon_orcl` and a listener run as `oracle` from `/u01/19c/database/home`; user `grid` does not exist | consistent with a single-instance, non-RAC install |

Commands confirmed on the host: `svmon -G`, `vmstat -v`, `lsps -a`, `lssrc -s sshd`, `lsmpio`,
`lsmpio -q`, `lspath -F "name parent"`, `genld -u`, `smtctl`, `vmo -L lgpg_regions`,
`vmo -L v_pinshm`, `schedo -L vpm_throughput_mode`, `ioo -a`, `iostat -D`, `mpstat -s`,
`mpstat -v`, `lparstat`, `lparstat -i`, `vmstat`, `fcstat fcs0`, `lsattr -El hdisk2 -a queue_depth`,
`emgr -l`, `installp -s`, `lppchk -v`, `lsmksysb`, `odmget errnotify` (the stanza fields of
S05 exist), `nmon -m <dir>`. The `perl -MPOSIX` timestamp for `errpt -s` is accepted by `errpt`.
Confirmed as wrong on AIX: `date -d`, `free`, `iostat -x`, `mpstat -P`.

Findings fixed in the repository:

- `lsuser -a <attrs> oracle grid` fails ("Usage: lsuser"): AIX `lsuser` takes ONE comma-separated
  list (`oracle,grid`). Corrected in the skills and scenarios.
- A bare `geninstall -k` is not a usage query: it starts the Live Update verification (and
  wrote `/var/adm/ras/liveupdate/lvupdate.data` on this LPAR). The `aix` skill now says so.
- Remote restart is not reported by `lparstat -i`; S04 now says where to read it.
- `/etc/oraInst.loc` does not exist here: the inventory pointer is `/u01/oraInventory/oraInst.loc`
  (installer run with `-invPtrLoc`). The skills and scenarios now fall back to
  `find /u01 -maxdepth 3 -name oraInst.loc`.
- S03 uses `/backup`, which does not exist on this LPAR (`/u01` 50 GB, `orafsvg` has about
  10 GB free): the scenario's `df -g` check must come first. This is expected for a generic scenario.

Change-making commands replayed with the owner's agreement, each one cleaned up afterwards:

- S00 user flow: `mkuser pgrp=staff groups=staff home=/home/bobtest shell=/usr/bin/ksh bobtest`,
  `lsuser -f`, `pwdadm -f ADMCHG` all work as written; the temporary account was removed with
  `rmuser -p`. `rmuser` leaves the home directory (it kept the `.profile` created by `mkuser`),
  so a scenario that removes a user must say to remove the home directory by hand.
- S00 service flow: `stopsrc -s` / `startsrc -s` / `lssrc -s` were run on a throw-away SRC
  subsystem (`mkssys` / `rmssys`), not on `sshd`. `lssrc -s` shows `active` then `inoperative`
  as the scenario expects. `sshd` stayed `active` with the same PID throughout.
- Previews: `install_all_updates -d <dir> -p -Y` reports "Device ... could not be accessed" for a
  missing directory and changes nothing; `emgr -p -e <file>` starts an "EFIX MANAGER PREVIEW".

Not run on the host, because they change the system or need resources it lacks: `mksysb`
(no `/backup`), `alt_disk_copy` (no free disk), `geninstall -k -d`, `opatch`, tunable changes,
and a restart of the real `sshd`.

Ansible snippets of S03 and S04 were checked outside the LPAR: `ansible-lint --profile production`
passes on both, and every parameter used exists in `ansible-doc` for `ibm.power_aix.backup`,
`ibm.power_aix.alt_disk` and the `live_kernel_update` role (collection installed with
`ansible-galaxy` in a virtualenv on WSL).

