---
name: Bug report
about: Wrong, invented, or non-AIX answer from a skill, mode, rule, recipe, or script
title: "[BUG] <short summary>"
labels: bug
assignees: ""
---

<!--
Tip: let Bob fill this in for you. In Bob, ask:
  "Create a GitHub issue from this template for the problem in this task, using gh."
Then review the text before submitting.

Remove the comments and any section that does not apply. Do not paste secrets
(passwords, tokens, hostnames you must not disclose, Oracle MOS content).
-->

## Summary

<!-- One or two sentences: what went wrong? -->

## Affected component

<!-- Check all that apply -->

- [ ] Skill: `aix` / `ansible-aix` / `oracle-aix` / `lab-author`
- [ ] Mode: AIX / Ansible AIX / Oracle on AIX/Power / AIX/Oracle Review
- [ ] Rule (`.bob/rules-*/`)
- [ ] Recipe or lab (`recipes/`)
- [ ] Eval scenario or runner (`evals/`)
- [ ] Script (`scripts/`) or CI (`.github/workflows/`)
- [ ] Documentation (README, AGENTS.md)
- [ ] Other:

File(s) involved, if known:

## Bob task export (JSON) — required for answer-quality bugs

<!--
The exported task lets us see the exact prompt, the mode, the skills that were loaded,
the tool calls, and the answer.

Bob Shell:   /export json bob-task.json
Bob IDE:     use the task export option in the chat/task history. If your version has
             no JSON export, say so and attach the Markdown export or a screenshot.

Attach the file to this issue. If GitHub refuses a .json attachment, zip it first, or
paste it inside a collapsed <details> block or a secret gist and link it here.

Before you share it, review the file and redact anything private: hostnames, IP
addresses, user names, passwords, tokens, and proprietary Oracle content.
-->

- [ ] Task export attached (JSON)
- [ ] Not possible (explain why):

## How to reproduce

<!-- Numbered steps that someone else can follow from a clean checkout. -->

1. Open the repository in Bob (version: ).
2. Select the mode: 
3. Enter this exact prompt:

   ```text
   <paste the prompt>
   ```

4. Observe: 

## Expected behavior

<!-- What should Bob have answered or done? Cite the AIX command, man page, or IBM doc page if you can. -->

## Actual behavior

<!-- What happened instead? Quote the wrong command, flag, tunable, or module parameter. -->

```text
<paste the relevant part of the answer or error output>
```

## Environment

<!-- Fill in what you know. For AIX-side facts, run the commands on the target LPAR. -->

| Item | Value |
| --- | --- |
| Bob product and version | <!-- IDE or Shell, version (`bob --version` for Shell) --> |
| Model used | |
| Mode | |
| Skills loaded in the task | |
| Repository commit | <!-- `git rev-parse --short HEAD` --> |
| Host OS running Bob | <!-- Windows / macOS / Linux --> |
| Shell used by Bob | <!-- bash / PowerShell / other --> |

AIX target (if the problem involves a real system):

```bash
oslevel -s
prtconf | head -30
lparstat -i | head -30
```

```text
<paste output here>
```

For Oracle on AIX: Oracle version and patch level (`opatch lspatches`), RAC or single
instance, ASM or JFS2.

For Ansible AIX: `ansible --version`, `ansible-galaxy collection list ibm.power_aix`.

## Validation output (for repository bugs)

<!-- Run these from the repository root and paste any failures. -->

```bash
python scripts/validate.py
python evals/run_evals.py
```

```text
<paste output here>
```

## Additional context

<!-- Related issues, links to IBM docs or MOS notes (link them, do not paste MOS content), workarounds. -->
