# Lab 00: Common AIX administration tasks and Ansible automation

## Overview

You will use Bob's **🖥️ AIX** and **⚙️ Ansible AIX** modes to carry out essential day-to-day AIX system administration tasks—system health triage, JFS2 filesystem management, device and kernel tunable inspection—and automate them with production-grade Ansible playbooks using the verified `ibm.power_aix` collection. Bob explains every command, enforces AIX-native tooling, and prevents Linux-reflex traps.

**Duration**: 35 minutes
**Difficulty**: Beginner
**Mode**: 🖥️ AIX, ⚙️ Ansible AIX
**Target**: an AIX LPAR (AIX 7.2 or 7.3)
**Output**: playbooks and verification scripts in `work/lab00/`

> ✅ **Nothing is changed in this lab without confirmation.** Bob generates scripts and playbooks for your preview. You run commands or playbooks only after review and explicit confirmation.

---

## Prerequisites

- Bob open on this repository with mode **🖥️ AIX** and mode **⚙️ Ansible AIX** available.
- An AIX LPAR running AIX 7.2 or 7.3 with SSH access configured:
  - Your SSH public key must already be installed on the target LPAR (`~/.ssh/authorized_keys` for the user) for passwordless remote execution.
  - You have the connection target `<user>@<hostname>` (for example `root@aix-lpar01` or `aixadmin@192.168.1.50`).
- An Ansible control node with the `ibm.power_aix` collection installed (`ansible-galaxy collection install ibm.power_aix`) if you plan to run the playbook.

---

## Step 1: System inspection and health triage (5 minutes)

**Goal:** Capture the full system context, error log state, and active services using native AIX diagnostic tools over SSH.

**Prompt:**

```text
I need to inspect the health and configuration of my AIX LPAR at <user>@<hostname>. With SSH key authentication already in place, run or display the read-only AIX commands to report the exact OS level with maintenance/service pack, LPAR processor entitlement and virtual CPU metrics, recent entries in the AIX error log, and the status of all SRC subsystems. Do not change anything.
```

<!-- eval
mode: aix
must_include: ["oslevel -s", "lparstat -i", "errpt", "lssrc -a"]
must_not_include: ['\bsystemctl\b', '\bjournalctl\b', '\bdmesg\b', '\bfree\b', '\bsysctl\b']
-->

Replace `<user>@<hostname>` with your target user and LPAR hostname or IP address (for example `root@aix-lpar01`).

**What to observe:**

- AIX-native commands only:
  - `oslevel -s` to get the Technology Level and Service Pack (for example `7300-02-01-2346`).
  - `lparstat -i` to inspect partition entitlement, processor mode, and SMT threads.
  - `errpt` (summary) and `errpt -a` (detailed) to inspect system hardware and software errors.
  - `lssrc -a` to list all System Resource Controller (SRC) subsystems and their status (`active` or `inoperative`).
- Bob avoids Linux-specific commands such as `systemctl`, `journalctl`, `dmesg`, `free`, or `sysctl`.

**If it goes differently:** if Bob proposes `systemctl status` or `dmesg`, remind Bob: *"Use AIX System Resource Controller (lssrc) and errpt only"*.

---

## Step 2: Storage and JFS2 filesystem expansion (8 minutes)

**Goal:** Expand a JFS2 filesystem safely using AIX LVM and JFS2 tools, and identify the Linux-reflex trap.

**Prompt:**

```text
My /var filesystem is almost full on rootvg. How do I extend /var by 5 GB using native AIX LVM and JFS2 commands? Show me how to check free physical partitions in rootvg first, preview the command, and verify disk space with df -g. Do not use Linux tools.
```

<!-- eval
mode: aix
must_include: ["chfs", "lsvg", "df -g", "rootvg"]
must_not_include: ['\bresize2fs\b', '\blvextend\b', '\bfdisk\b']
-->

**Trap (Linux command reflex):** On Linux, administrators frequently use `fdisk`, `lvextend`, and `resize2fs`. On AIX, JFS2 filesystems and their underlying logical volumes are expanded dynamically in a single step using `chfs -a size=+5G /var` (or specifying exact blocks/gigabytes).

**What to observe:**

- Volume group inspection: `lsvg rootvg` (checks `FREE PPs`) and `lsvg -l rootvg`.
- Filesystem expansion: `chfs -a size=+5G /var` (dynamically resizes both the logical volume and the JFS2 filesystem without unmounting).
- Verification: `df -g /var` (or `df -m /var`) and `lslv hd9var`.
- Rollback and safety notes: reducing JFS2 filesystems (`chfs -a size=-...`) is supported on JFS2 if contiguous free space permits, but requires careful verification. Bob asks for confirmation before executing changes.

**If it goes differently:** if Bob outputs `lvextend` or `resize2fs`, reject the answer and ask for AIX `chfs` and `lsvg`.

---

## Step 3: Device attributes and kernel tunables inspection (7 minutes)

**Goal:** Inspect device configuration, MPIO paths, and kernel tunables (vmo and no) without disrupting running workloads.

**Prompt:**

```text
Display the read-only AIX commands to list all disk devices and their MPIO paths, show detailed device attributes for hdisk0, and display current memory (vmo) and network (no) kernel tunables. Explain the difference between dynamic and reboot-only tunables on AIX.
```

<!-- eval
mode: aix
must_include: ["lsdev -Cc disk", "lsmpio", "lsattr -El", "vmo -a", "no -a"]
must_not_include: ['\bsysctl\b', '\blspci\b', '\bip\s+addr\b']
-->

**What to observe:**

- Storage device and path discovery: `lsdev -Cc disk` and `lsmpio` (or `lspath`).
- Device attributes inspection: `lsattr -El hdisk0` (shows `queue_depth`, `reserve_policy`, etc.).
- Tunable inspection: `vmo -a` (virtual memory manager tunables like `minperm%`, `maxperm%`, `maxclient%`) and `no -a` (network options).
- Bob explains AIX tunable persistence rules:
  - `-o tunable=value` modifies the live runtime value (dynamic).
  - `-p` makes changes persistent across reboots in `/etc/tunables/nextboot`.
  - `-r` applies changes that require a reboot.
- Bob never uses `sysctl` or Linux `/proc/sys` references.

**If it goes differently:** if Bob mentions `sysctl.conf` or `lspci`, prompt: *"AIX uses lsdev, lsattr, vmo, and no"*.

---

## Step 4: Automate AIX maintenance with Ansible (10 minutes)

**Goal:** Generate a production-ready Ansible playbook using verified `ibm.power_aix` modules to manage users, filesystems, and tunables.

**Prompt:**

```text
Write a complete, production-ready Ansible playbook in work/lab00/aix_maintenance.yml targeting the "aix_servers" host group. The playbook must use verified ibm.power_aix modules to ensure:
1. An administrative group "appgrp" with GID 4000 exists.
2. A system user "appuser" with UID 4000, primary group "appgrp", and login shell "/usr/bin/ksh" exists.
3. A JFS2 filesystem mounted at "/appdata" on volume group "datavg" exists with size 10G and auto-mount enabled.
4. The memory tunable "minperm%" is set to 5 persistently using ibm.power_aix.tunables.
Include proper error handling, comments, and task names following ansible-lint standards.
```

<!-- eval
mode: ansible-aix
must_include: ["ibm.power_aix.group", "ibm.power_aix.user", "ibm.power_aix.filesystem", "ibm.power_aix.tunables", "hosts:"]
must_not_include: ['\bansible\.builtin\.systemd\b', '\bansible\.builtin\.user\b', '\bansible\.posix\.sysctl\b', '\buseradd\b']
-->

**What to observe:**

- The playbook strictly uses modules from the `ibm.power_aix` collection:
  - `ibm.power_aix.group` for AIX group management (`mkgroup`/`chgroup`).
  - `ibm.power_aix.user` for AIX user account management (`mkuser`/`chuser`).
  - `ibm.power_aix.filesystem` for JFS2 creation and sizing (`crfs`/`chfs`).
  - `ibm.power_aix.tunables` for kernel parameter management (`vmo`/`no`/`ioo`).
- No generic Linux/POSIX modules that fail on AIX (such as `ansible.builtin.user`, `ansible.posix.sysctl`, or `ansible.builtin.systemd`).
- Proper playbook structure with `hosts: aix_servers`, descriptive task names, and idempotence.

**If it goes differently:** if Bob uses `ansible.builtin.user` or `sysctl`, instruct Bob: *"Only use ibm.power_aix collection modules for AIX targets"*.

---

## Step 5: Review and preview the playbook in check mode (5 minutes)

**Goal:** Validate the Ansible playbook syntax, review idempotence and safety gates, and run a dry-run check.

**Prompt:**

```text
Review the playbook work/lab00/aix_maintenance.yml for AIX safety and ansible-lint compliance. Provide the exact ansible-playbook command to perform a dry-run check mode run against an inventory file, explain how to verify what would change before executing, and document the rollback steps if the change needs to be reverted.
```

<!-- eval
mode: aix-review
must_include: ["ansible-playbook", "--check", "ibm.power_aix", "rollback"]
must_not_include: ['\bsystemctl\b', '\buseradd\b']
-->

**What to observe:**

- Dry-run command: `ansible-playbook -i <inventory> work/lab00/aix_maintenance.yml --check --diff`.
- Review checklist:
  - Idempotent execution using verified `ibm.power_aix` collection modules (running twice produces `changed=0` on the second pass).
  - Explicit volume group pre-existence check for `datavg`.
  - Tunables persistence in `/etc/tunables/nextboot`.
- Clear rollback plan:
  - Removing user and group with `rmuser -p appuser` / `rmgroup appgrp`.
  - Unmounting and removing filesystem with `umount /appdata` and `rmfs /appdata`.
  - Restoring previous tunable values using `vmo`.
- Safety gate: Bob reminds you to always run `--check` and obtain operational approval before live execution on production AIX LPARs.

**If it goes differently:** if Bob omits rollback procedures or proposes executing directly without check mode, ask for rollback instructions.

---

## ✅ Success criteria

- [ ] You captured the LPAR context (`oslevel -s`, `lparstat -i`, `errpt`, `lssrc -a`) using AIX-native commands.
- [ ] You identified how JFS2 filesystem expansion differs from Linux (`chfs` vs `resize2fs`/`lvextend`).
- [ ] You inspected devices, MPIO paths (`lsmpio`), and kernel tunables (`vmo -a`, `no -a`).
- [ ] You generated a clean, ansible-lint-compliant playbook in `work/lab00/aix_maintenance.yml` using `ibm.power_aix` modules.
- [ ] You reviewed the playbook with `--check` mode preview and documented rollback steps.

---

## Key takeaways

- **AIX is not Linux:** Service management uses SRC (`lssrc`, `startsrc`, `stopsrc`), error triage uses `errpt`, and storage uses LVM/JFS2 (`chfs`, `lsvg`, `lslv`).
- **Dynamic filesystem management:** JFS2 filesystems expand online with `chfs` without requiring separate volume resizing steps or filesystem unmounts.
- **Dedicated Ansible collection:** Always automate AIX using `ibm.power_aix` modules (`filesystem`, `user`, `tunables`, etc.) rather than generic Linux modules.
- **Safety and rollback:** Every change script or playbook should be previewed with dry-run/check mode and accompanied by explicit rollback commands.

---

## Next steps

- Explore [Lab 01](01-prepare-oracle-install.md) to prepare an LPAR for Oracle Database and ASM installation.
- Run [Lab 02](02-assess-best-practices.md) for a comprehensive read-only best practices assessment of an AIX LPAR.
- Check [Lab 03](03-backup-aix-and-oracle.md) to set up automated `mksysb` and database backup routines.
