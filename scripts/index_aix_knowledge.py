#!/usr/bin/env python3
"""Index AIX documentation and workspace skills into Hindsight Knowledge Bank.

Connects to Hindsight running on http://localhost:8888 and populates the
'aix-docs' knowledge bank with comprehensive AIX administration, kernel tunables,
LVM, SRC, MPIO, error diagnostics, Ansible ibm.power_aix, and Oracle on AIX
best practices.

With --pdfs it also downloads every PDF listed on the official "AIX PDFs" page
(https://www.ibm.com/docs/en/aix/7.3.0?topic=aix-pdfs) and uploads each one to
Hindsight, which splits and embeds PDFs natively. PDFs are cached under work/aix-pdfs/
and a PDF already present in the bank (same file name) is skipped, so the run can be
interrupted and resumed.

Usage:
    python3 scripts/index_aix_knowledge.py                    # notes + repository content
    python3 scripts/index_aix_knowledge.py --pdfs             # ... and every official PDF
    python3 scripts/index_aix_knowledge.py --pdf-only --only commands --list
    python3 scripts/index_aix_knowledge.py --pdf-only --only network_pdf --only rdma_pdf

Run it from WSL: the Windows Python may sit behind a TLS-intercepting proxy.
"""

from __future__ import annotations

import argparse
import html.parser
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HINDSIGHT_URL = os.environ.get("HINDSIGHT_URL", "http://localhost:8888")
BANK_ID = os.environ.get("HINDSIGHT_KB_ID", "aix-docs")

# IBM Docs content API behind https://www.ibm.com/docs/en/aix/7.3.0?topic=aix-pdfs
# (the page itself is a JavaScript application). IBM's edge answers 403 to the Python,
# Wget and browser-like User-Agents but serves curl, so downloads run the real `curl`
# binary. The script does not fake any client identity.
PDF_INDEX_URL = "https://www.ibm.com/docs/api/v1/content/ssw_aix_73/navigation/aixpdfs.html"
PDF_CACHE_DIR = ROOT / "work" / "aix-pdfs"
PDF_TIMEOUT_SECONDS = 3600  # one PDF can take a long time to split and embed


def make_request(endpoint: str, method: str = "GET", data: dict | None = None) -> dict:
    url = f"{HINDSIGHT_URL}{endpoint}"
    req_data = json.dumps(data).encode("utf-8") if data is not None else None
    headers = {"Content-Type": "application/json"} if req_data else {}
    req = urllib.request.Request(url, data=req_data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8")
        print(f"HTTP Error {e.code} on {url}: {body}", file=sys.stderr)
        raise


def ensure_knowledge_bank() -> None:
    print(f"[*] Ensuring Knowledge Bank '{BANK_ID}' exists at {HINDSIGHT_URL}...")
    try:
        bank = make_request(f"/v1/default/knowledge-banks/{BANK_ID}")
        print(f"    Knowledge bank '{BANK_ID}' already exists.")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            print(f"    Creating knowledge bank '{BANK_ID}'...")
            bank = make_request("/v1/default/knowledge-banks", method="POST", data={"bank_id": BANK_ID})
            print(f"    Created knowledge bank: {bank}")
        else:
            raise


# Core reference knowledge documents to ingest
REFERENCE_CHAPTERS = [
    {
        "document_id": "aix-ref-lvm-jfs2",
        "filename": "aix-ref-lvm-jfs2.md",
        "tags": ["aix", "lvm", "jfs2", "storage", "filesystem"],
        "text": """# AIX Logical Volume Manager (LVM) and JFS2 Reference

## Volume Group (VG) Management
- **Create VG**: `mkvg -y <vgname> -s <pp_size_mb> -B <hdiskX>` (Scalable/Big VG: `mkvg -B` or `mkvg -S -s 128 -y datavg hdisk1 hdisk2`)
- **Extend VG**: `extendvg <vgname> <hdiskY>` (Add physical volume to existing VG)
- **Reduce VG**: `reducevg <vgname> <hdiskY>` (Remove physical volume; must be free of allocated PPs)
- **Change VG**:
  - `chvg -a y <vgname>` (Auto-varyon on boot)
  - `chvg -Q n <vgname>` (Disable quorum when mirroring disks)
  - `chvg -g <vgname>` (Examine disks for size increases e.g. SAN LUN expansion)
- **Vary on / Vary off**: `varyonvg <vgname>`, `varyoffvg <vgname>`
- **Export / Import**: `exportvg <vgname>`, `importvg -y <vgname> <hdiskX>`
- **Display**: `lsvg`, `lsvg <vgname>`, `lsvg -p <vgname>` (disks in VG), `lsvg -l <vgname>` (LVs in VG)
- **Physical Volume Display**: `lspv`, `lspv <hdiskX>`, `lspv -p <hdiskX>` (PP map), `lspv -l <hdiskX>` (LVs on PV)

## Logical Volume (LV) Management
- **Create LV**: `mklv -y <lvname> -t <type> <vgname> <num_pps> [hdisk...]`
  - Example: `mklv -y u01lv -t jfs2 datavg 80 hdisk1`
- **Extend LV**: `extendlv <lvname> <additional_pps>`
- **Reduce LV**: `rmlv <lvname>` (LVs cannot be shrunk online; backup, recreate, restore)
- **Display LV**: `lslv <lvname>`, `lslv -l <lvname>`, `lslv -m <lvname>`
- **Mirroring**:
  - `mklvcopy <lvname> <copies=2|3> <hdisk...>`
  - `syncvg -v <vgname>` or `syncvg -l <lvname>` (Synchronize stale partitions)
  - `mirrorvg -c 2 -m <vgname> <hdisk...>` (Mirror entire volume group)
  - `unmirrorvg <vgname> <hdisk...>`

## Enhanced JFS2 (Journaled File System)
- **Create JFS2**: `crfs -v jfs2 -g <vgname> -a size=<size> -m <mount_point> -A yes`
  - Inline log: `crfs -v jfs2 -g datavg -a size=100G -a logname=INLINE -m /u01 -A yes`
- **Extend JFS2 (Online)**: `chfs -a size=+50G /u01` or `chfs -a size=200G /u01`
- **Mount & Options**:
  - `mount -o cio /u01` (Concurrent I/O for Oracle DB datafiles / logs)
  - `mount -o rw,log=INLINE /u01`
- **Display Filesystems**: `lsfs`, `lsfs -q /u01`, `df -g`
- **Filesystem Maintenance**:
  - `defragfs /u01` (Defragment free space and file allocation)
  - `fsck -y /dev/u01lv` (Unmounted filesystem integrity check)
""",
    },
    {
        "document_id": "aix-ref-src-services",
        "filename": "aix-ref-src-services.md",
        "tags": ["aix", "src", "services", "daemons", "admin"],
        "text": """# AIX System Resource Controller (SRC) Reference

## System Resource Controller Overview
AIX manages system daemons and subsystems through the System Resource Controller (SRC).
Linux commands like `systemctl`, `service`, and `journalctl` DO NOT EXIST on AIX.

## Core SRC Commands
- **List Subsystems**:
  - `lssrc -a` (List all subsystems and their active/inoperative status)
  - `lssrc -s <subsystem>` (Check specific subsystem, e.g. `lssrc -s sshd`, `lssrc -s xntpd`, `lssrc -s syslogd`)
  - `lssrc -g <group>` (List by group, e.g. `lssrc -g tcpip`, `lssrc -g nfs`)
- **Start Subsystem**:
  - `startsrc -s <subsystem>` (e.g. `startsrc -s sshd`)
  - `startsrc -g <group>` (e.g. `startsrc -g tcpip`)
- **Stop Subsystem**:
  - `stopsrc -s <subsystem>` (Normal stop)
  - `stopsrc -f -s <subsystem>` (Forced immediate stop)
- **Refresh Subsystem (re-read configuration)**:
  - `refresh -s <subsystem>` (e.g. `refresh -s syslogd`, `refresh -s inetd`)
- **Trace Subsystem**:
  - `traceson -s <subsystem>` / `tracesoff -s <subsystem>`

## Important AIX Daemons and Subsystems
- `sshd`: OpenSSH daemon (`lssrc -s sshd`, `startsrc -s sshd`, `stopsrc -s sshd`)
- `syslogd`: System log daemon (`/etc/syslog.conf`, `refresh -s syslogd`)
- `xntpd` / `ntpd`: NTP time synchronization (`/etc/ntp.conf`, `lssrc -s xntpd`)
- `inetd`: Internet services super-server (`/etc/inetd.conf`, `refresh -s inetd`)
- `snmpd`: Simple Network Management Protocol (`/etc/snmpdv3.conf`)
- `clcomd` / `ctrmc`: Cluster communication / RSCT resource monitoring daemons (PowerHA / Power Systems)

## Autostart Configuration
- `/etc/inittab`: Master initialization table. Managed with `mkitab`, `chitab`, `lsitab`, `rmitab`.
  - `lsitab -a` (List inittab entries)
  - `mkitab "sshd:2:once:/usr/bin/startsrc -s sshd"`
- `/etc/rc.tcpip`: Network services startup script (`xntpd`, `snmpd`, `inetd`, etc.)
- AIX has no `/etc/rc.local`, no `rc.d` and no systemd units: start custom services as SRC subsystems
  (`mkssys`) or with an `/etc/inittab` entry (`mkitab`).
""",
    },
    {
        "document_id": "aix-ref-run-script-at-boot",
        "filename": "aix-ref-run-script-at-boot.md",
        "tags": ["aix", "boot", "inittab", "src", "startup", "autostart"],
        "text": """# Run a Script or Service at Boot on AIX (there is no rc.local)

Question: how do I run a script at boot on AIX? Is there an `rc.local`, `rc.d`, `systemctl enable`,
or `chkconfig`? No: AIX has no `/etc/rc.local`, no `rc.d` directories and no systemd. Do not write
to `/etc/rc.local`. Use one of these two native mechanisms.

## 1. An /etc/inittab entry (simple scripts and commands run at boot)
- `mkitab "myapp:2:once:/usr/local/bin/myapp_start.sh > /dev/console 2>&1"` (add the entry)
- `lsitab myapp` (show it), `lsitab -a` (list all), `chitab "<new entry>"` (change), `rmitab myapp` (remove)
- Format: `identifier:runlevel:action:command`. Use action `once` to run once at boot, `respawn` to restart
  the process when it dies, `wait` to block the boot sequence until it ends.
- `mkitab -i <existing_id> "<entry>"` inserts the new entry after an existing one.

## 2. An SRC subsystem (daemons that you start, stop and query)
- `mkssys -s myapp -p /usr/local/bin/myapp -u 0 -S -n 15 -f 9 -a "-c /etc/myapp.conf"` (define the subsystem)
- `startsrc -s myapp`, `stopsrc -s myapp`, `lssrc -s myapp`, `rmssys -s myapp`
- To start it automatically at boot, add an `/etc/inittab` entry that runs `startsrc -s myapp`:
  `mkitab "myapp:2:once:/usr/bin/startsrc -s myapp > /dev/console 2>&1"`

## Network daemons
- `/etc/rc.tcpip` is a shell script run at every system restart that starts TCP/IP daemons
  (`inetd`, `syslogd` by default; `gated`, `routed`, `named`, `timed`, `lpd`, `sendmail`, ... on request):
  uncomment or add a `start /usr/sbin/<daemon> "$src_running"` line.
""",
    },
    {
        "document_id": "aix-ref-kernel-tunables",
        "filename": "aix-ref-kernel-tunables.md",
        "tags": ["aix", "kernel", "vmo", "ioo", "schedo", "no", "performance", "tuning"],
        "text": """# AIX Kernel and Performance Tunables Reference

## Tunable Command Conventions
AIX tunables are set with subsystem commands (`vmo`, `ioo`, `schedo`, `no`, `raso`, `asoo`).
- View all values: `<cmd> -a`
- Set dynamic (immediate, lost on reboot): `<cmd> -o <param>=<val>`
- Set persistent (immediate + saved to `/etc/tunables/nextboot`): `<cmd> -p -o <param>=<val>`
- Reset to default: `<cmd> -d <param>` or `<cmd> -p -d <param>`

## VMO (Virtual Memory Optimizer)
Virtual memory management, page caching, and Large Pages:
- **File Cache Throttling**:
  - `vmo -p -o minperm%=3` (Lower threshold for file cache pages)
  - `vmo -p -o maxperm%=90` (Upper threshold)
  - `vmo -p -o maxclient%=90` (Max JFS2 client page cache)
  - `vmo -p -o strict_maxclient=1`
- **Pinned Shared Memory & Large Pages**:
  - `vmo -p -o v_pinshm=1` (Allow pinning of shared memory e.g. Oracle SGA)
  - `vmo -p -o lgpg_regions=<N> -o lgpg_size=16777216` (Allocate 16MB Large Page pool)
- **Inspect before changing**: `vmo -L <tunable>` (current/default/boot/min/max/type) and `vmo -h <tunable>` (help).
  Never assume a tunable exists on this AIX level: check it with `vmo -L` first.

## IOO (I/O Optimizer)
Filesystem and async I/O buffer management:
- `ioo -p -o j2_maxPageReadAhead=128` (JFS2 max sequential readahead pages)
- `ioo -p -o j2_minPageReadAhead=2`
- `ioo -p -o j2_nBufferPerPagerDevice=1024` (JFS2 bufstructs per file system, default 512; effective at the next mount;
  when `vmstat -v` shows a bufstruct shortage, tune `j2_dynamicBufferPreallocation` first)
- `ioo -p -o pv_min_pbuf=1024` (LVM physical volume pbufs)
- `ioo -p -o aio_maxreqs=65536` (Maximum outstanding asynchronous I/O requests)
- Inspect with `ioo -L <tunable>` and `ioo -h <tunable>`.

## SCHEDO (CPU Scheduler Tunables)
Power Systems multi-threading (SMT) and folding:
- `schedo -p -o vpm_throughput_mode=2` (Aggressive core consolidation / raw throughput on dedicated/shared LPARs)
- Reset to the Power10 recommended value: `schedo -p -d vpm_throughput_mode` (AIX 7.3 release notes recommend 2)
- SMT inspection and change: `smtctl` (no flags = report), `smtctl -t 8 -w boot` (threads per core; `-w boot` needs `bosboot`),
  `smtctl -m on -w now` (max supported threads, immediately)

## NO (Network Options)
TCP/IP and UDP socket buffers:
- `no -p -o tcp_sendspace=262144` (Default TCP send window size: 256KB)
- `no -p -o tcp_recvspace=262144` (Default TCP receive window size: 256KB)
- `no -p -o rfc1323=1` (Enable TCP window scaling and timestamps)
- `no -p -o sb_max=1048576` (Maximum socket buffer size: 1MB+)
- `no -p -o udp_sendspace=65536` / `no -p -o udp_recvspace=65536`
- `no -p -o tcp_nodelayack=1` (Immediate TCP acknowledgement instead of the 200 ms delay). `tcp_nodelay` is not a `no`
  tunable: it exists only as a per-interface (ISNO) attribute, for example `chdev -l en0 -a tcp_nodelay=1`.
- `tcp_sendspace` / `tcp_recvspace` must not exceed `sb_max`; they can also be set per interface (ISNO).
""",
    },
    {
        "document_id": "aix-ref-devices-mpio",
        "filename": "aix-ref-devices-mpio.md",
        "tags": ["aix", "devices", "mpio", "odm", "san", "storage"],
        "text": """# AIX Devices, ODM, and MPIO Reference

## Device Management
- **List Devices**:
  - `lsdev -C` (All configured and defined devices in CuDv)
  - `lsdev -Cc disk` (All disks: hdisk0, hdisk1, ...)
  - `lsdev -Cc adapter` (All adapters: fcs0, ent0, ...)
  - `lsdev -p vhost0` (Children of vhost0)
- **Detailed Hardware Info**:
  - `lscfg -vp` (Vital Product Data - serial numbers, microcode, WWPNs)
  - `lscfg -vpl fcs0` (Fiber channel adapter VPD)
  - `lscfg -vpl hdisk1` (LUN serial number, storage subsystem)
- **Configuration & Discovery**:
  - `cfgmgr` (Run configuration manager to discover new SAN LUNs or NICs)
  - `cfgmgr -vl fcs0` (Scan specific adapter)
- **Change Device Attributes**:
  - `lsattr -El hdisk1` (List effective attributes)
  - `chdev -l hdisk1 -a queue_depth=64 -a reserve_policy=no_reserve -P` (-P for permanent on next boot, or without -P for dynamic)
  - `chdev -l fscsi0 -a fc_err_recov=fast_fail -a dyntrk=yes -P`
- **Remove Device**:
  - `rmdev -l hdisk1` (Unconfigure: change status from Available to Defined)
  - `rmdev -dl hdisk1` (Remove completely from ODM)

## Native MPIO (Multipath I/O)
- `lsmpio` (List MPIO status and path counts for all disks)
- `lsmpio -q -l hdisk1` (Path status for hdisk1: Enabled, Disabled, Failed)
- `lspath -l hdisk1` (Operational status of every path of hdisk1; `lspath -F "name parent status"`)
- `chpath -l hdisk1 -p fscsi0 -s enable` (Re-enable a path; the only way to recover a Failed path). There is no `chkpath` command.
- MPIO algorithm tuning:
  - `chdev -l hdisk1 -a algorithm=round_robin` (Round-robin I/O load balancing)
  - `chdev -l hdisk1 -a reserve_policy=no_reserve` (Required for RAC / multi-node cluster access)
""",
    },
    {
        "document_id": "aix-ref-memory-svmon-vmstat",
        "filename": "aix-ref-memory-svmon-vmstat.md",
        "tags": ["aix", "memory", "svmon", "vmstat", "monitoring"],
        "text": """# AIX Memory Monitoring: svmon and vmstat Reference

## svmon (virtual memory usage)
- `svmon -G` (Global physical and virtual memory usage in 4KB frames)
- `svmon -P` (Memory usage of all processes)
- `svmon -P <pid>` (Memory usage of one process)
- `svmon -P -O sortentity=pin` (Processes sorted by pinned memory; this is how to find the
  consumers of pinned memory such as an Oracle SGA). The option is `sortentity`, not `sortparm`.
  Supported values: `inuse`, `pin`, `pgsp`, `virtual`.
- `svmon -P <pid> -O mpss=on` (Page size breakdown of a process: 4KB, 64KB, 16MB)

## vmstat (virtual memory statistics)
- `vmstat 2 5` (Five reports, two seconds apart)
- `vmstat -v` (Paging space statistics, page pool counts, free frames, bufstruct shortages)
- `vmstat -I 1 5` (I/O-oriented view); `-W` is allowed only together with `-I` (`vmstat -I -W 1 5`)
- `vmstat -t 1 5` (Time stamp on each line)
- `vmstat -P 16MB` (Statistics for one page size; `-P` always needs a page size argument,
  for example `vmstat -P 4KB`, `vmstat -P 64KB`, or `vmstat -P 16MB`)
""",
    },
    {
        "document_id": "aix-ref-errpt-diagnostics",
        "filename": "aix-ref-errpt-diagnostics.md",
        "tags": ["aix", "errpt", "diagnostics", "troubleshooting", "monitoring"],
        "text": """# AIX Error Log (errpt) and System Diagnostics Reference

## Error Logging (`errpt`)
AIX maintains a persistent binary kernel error log at `/var/adm/ras/errlog`.
- `errpt` (Summary of all error log entries: Date, Sequence, Class, Type, Resource, Description)
- `errpt -d H -T PERM` (Permanent hardware errors only - most critical)
- `errpt -d S -T PERM` (Permanent software errors)
- `errpt -a` (Detailed listing of all errors including hex dump and symptom strings)
- `errpt -a -j <IDENTIFIER>` (Detailed view for specific error ID, e.g. `errpt -a -j DCB47997`)
- `errpt -s <mmddhhmmyy>` (Filter errors since timestamp)
- `errlogger "<message>"` (Write custom message into AIX error log for auditing/incident timeline)
- `errclear <days>` (Clear entries older than N days, e.g. `errclear 30`)

## Performance and System Diagnostics
- **CPU & Memory Overview**:
  - `vmstat -v` (Paging space statistics, page pool counts, I/O wait)
  - `vmstat -I -W 1 5` (Interval report with I/O-oriented view; `-W` is allowed only with `-I`)
  - `vmstat -t 1 5` (Time stamp on each line)
  - `svmon -G` (Global physical and virtual memory usage in 4KB frames)
  - `svmon -P -O sortentity=pin` (Process memory sorted by pinned memory, e.g. Oracle SGA; sortentity values: inuse, pin, pgsp, virtual)
  - `lparstat -i` (Detailed LPAR entitlement, capped/uncapped mode, SMT threads, pool capacity)
  - `lparstat -E 1 5` (LPAR physical CPU consumed vs entitlement)
  - `mpstat -s 1 5` (Per-core and per-SMT-thread utilization)
- **Disk I/O**:
  - `iostat -Dtl 1 5` (Detailed disk latency, service time, queue depth, queue overflows `sqfull`)
- **Paging Space**:
  - `lsps -a` (List all paging spaces, utilization %, and active status)
  - `chps -s 10 hd6` (Increase primary paging space)
- **System Dump**:
  - `sysdumpdev -l` (Display dump device configuration)
  - `sysdumpdev -L` (Recent dump history and size estimates)
- **Full System Collection**:
  - `snap -a` (Generate complete diagnostic archive in `/tmp/ibmsupt/snap.pax.Z`)
""",
    },
    {
        "document_id": "aix-ref-software-maintenance",
        "filename": "aix-ref-software-maintenance.md",
        "tags": ["aix", "installp", "emgr", "lslpp", "oslevel", "backup", "mksysb"],
        "text": """# AIX Software Packaging, Interim Fixes, and Backup Reference

## Software Installation & Queries (`installp` / `lslpp`)
- **List Installed Software**:
  - `lslpp -L` (List all installed filesets and state: APPLIED, COMMITTED)
  - `lslpp -l "bos.rte*"` (Query specific fileset)
  - `lslpp -w /usr/bin/ksh` (Find which fileset owns a file)
  - `lslpp -h <fileset>` (History of updates to fileset)
- **Check OS Level**:
  - `oslevel -s` (AIX Service Pack / Technology Level, e.g. `7300-02-02-2420` = AIX 7.3 TL02 SP02)
  - `oslevel -s -q` (Known service pack baselines)
  - `oslevel -r` (Technology level)
- **Install / Update Filesets**:
  - `inutoc /path/to/lppsource` (Create or update `.toc` table of contents in directory)
  - `installp -acgX -d /path fileset_name`
    - `-a`: Apply
    - `-c`: Commit
    - `-g`: Automatically install prerequisites
    - `-X`: Automatically extend filesystems if needed
  - `installp -C` (Cleanup aborted or locked installp state)

## Interim Fixes (`emgr`)
- `emgr -l` (List installed emergency interim fixes / epkgs)
- `emgr -P` (List packages locked by active interim fixes)
- `emgr -e interim_fix.epkg.Z` (Install emergency fix)
- `emgr -r -L <IFIX_LABEL>` (Remove emergency fix)
- `emgr -v3` (Verbose verification of epkg signatures)

## Backup and Disaster Recovery
- **Root Volume Group Backup (`mksysb`)**:
  - `mksysb -i /backup/mksysb_$(hostname)_$(date +%Y%m%d).image`
  - `-i`: Generate `/image.data` map file automatically
  - `-e`: Exclude files listed in `/etc/exclude.rootvg`
- **User Volume Group Backup (`savevg`)**:
  - `savevg -i -f /backup/datavg.image datavg`
  - Restore VG: `restvg -f /backup/datavg.image hdisk2`
- **Alternate Disk Copy (`alt_disk_copy`)**:
  - `alt_disk_copy -d hdisk1 -B` (Clone rootvg to alternate disk hdisk1 for zero-risk OS upgrade / patching)
  - `alt_rootvg_op -X altinst_rootvg` (Clean up alternate rootvg)
""",
    },
    {
        "document_id": "aix-ref-user-security",
        "filename": "aix-ref-user-security.md",
        "tags": ["aix", "users", "groups", "security", "limits", "admin"],
        "text": """# AIX User and Security Administration Reference

## User and Group Commands
Linux tools like `useradd`, `usermod`, `userdel`, `groupadd` DO NOT EXIST on AIX.
- **Create User**:
  - `mkuser pgrp=staff groups=dba,oinstall id=500 home=/home/oracle oracle`
- **Change User**:
  - `chuser fsize=-1 data=-1 stack=-1 core=-1 nofiles=65536 oracle`
  - `chuser rlogin=true login=true oracle`
- **Display User**:
  - `lsuser -a id pgrp groups home oracle,grid` (Takes COMMA-SEPARATED list; `oracle grid` is invalid)
  - `lsuser -f oracle` (Stanza format)
- **Delete User**:
  - `rmuser -p oracle` (-p removes authentication and password info)
- **Group Management**:
  - `mkgroup id=501 dba`
  - `chgroup users=oracle,appuser dba`
  - `lsgroup -a id users dba,oinstall`
  - `rmgroup dba`

## Security Limits (`/etc/security/limits`)
Per-user ulimits stored in `/etc/security/limits`. Values in 512-byte blocks unless specified (`-1` = unlimited).
- `fsize`: File size limit (-1 for unlimited database datafiles)
- `data`: Data segment size (-1 for unlimited)
- `stack`: Process stack size (-1 or 4194304)
- `core`: Core file size (0 or -1)
- `nofiles`: Open file descriptors (e.g. 65536)
- `threads`: Number of threads per process (-1 or 2048+)
- `nproc`: Maximum processes per user (configured globally via `chdev -l sys0 -a maxuproc=16384`)
""",
    },
    {
        "document_id": "aix-ref-oracle-power-optimization",
        "filename": "aix-ref-oracle-power-optimization.md",
        "tags": ["aix", "oracle", "power", "powervs", "performance", "tuning", "large-pages", "asm"],
        "text": """# Oracle Database on IBM Power Systems / AIX Optimization Reference

## Architecture Overview
Oracle Database on IBM AIX / Power Systems achieves market-leading performance and reliability
when configured according to IBM and Oracle Joint Solution Center guidelines.

## 1. 16MB Large Pages for Oracle SGA
AIX supports 4KB, 64KB, and 16MB page sizes. 16MB pages are only advised for large SGAs (about 100 GB and more);
otherwise the 64KB default is used. Unused pre-allocated 16MB pages are memory nobody else can use.
- **Configure AIX Pool** (TYPE "R" tunable: set for the next boot, then `bosboot -a` and reboot):
  - Calculate: `lgpg_regions = ROUNDUP((sga_max_size_MB - 1) / 16) + 3`, summed over every instance that uses 16MB pages
  - Example: `vmo -r -o lgpg_regions=<calculated_count> -o lgpg_size=16777216`
  - Verify: `vmo -L lgpg_regions`
- **Oracle Environment Variable** (set for the `oracle` user, and via `srvctl setenv` for Clusterware databases):
  - `export ORACLE_SGA_PGSZ=16MB`
  - Never set `ORACLE_SGA_PGSZ=64KB` when 16MB pages are intended: Oracle converts the 16MB pages to 64KB for good.
  - `LDR_CNTRL` is only needed for Oracle releases before 12.1 (for example `LDR_CNTRL=DATAPSIZE=64K@TEXTPSIZE=64K@STACKPSIZE=64K`).
- **Verify Large Page Usage**:
  - `svmon -G` (16 MB row of the page size table)
  - `vmstat -P 16MB` (VMM statistics for one page size: `-P` requires a page size argument)
  - `svmon -P <oracle_pid>` (Inspect the page frames assigned to a process)

## 2. Storage and I/O Configuration
- **ASM (Automatic Storage Management)**:
  - Disk permissions: raw character devices `chown grid:oinstall /dev/rhdisk*`
  - MPIO tuning: `queue_depth=64` to `256`, `reserve_policy=no_reserve`, `algorithm=round_robin`
  - Fibre Channel: `fc_err_recov=fast_fail`, `dyntrk=yes` on all `fscsiX` devices
  - LUN distribution: Minimum 8 DATA LUNs, 8 REDO LUNs across independent controllers
- **JFS2 Filesystems (Non-ASM)**:
  - Always mount data and redo filesystems with Concurrent I/O: `mount -o cio /u01`
  - Never use direct I/O (`dio`) when Concurrent I/O (`cio`) is available

## 3. CPU, SMT, and LPAR Entitlement
- Dedicated or Shared LPARs on Power10 / Power9:
  - SMT mode: `SMT-8` (8 hardware threads per Power core)
  - Virtual Processor Management: `schedo -p -o vpm_throughput_mode=2` (packs threads on active cores before unfolding new virtual processors)
  - Minimum entitlement: 0.5 physical cores per virtual processor to avoid CPU scheduling latency
""",
    },
]


def load_workspace_documents() -> list[dict]:
    documents = []
    # Index skills from .agents/skills
    skills_dir = ROOT / ".agents" / "skills"
    if skills_dir.exists():
        for skill_file in skills_dir.rglob("*.md"):
            doc_id = f"skill-{skill_file.relative_to(skills_dir).as_posix().replace('/', '-').replace('.md', '')}"
            text = skill_file.read_text(encoding="utf-8")
            documents.append({
                "document_id": doc_id,
                "filename": skill_file.name,
                "tags": ["aix", "skill", skill_file.parent.name],
                "text": text,
            })

    # Index rules from .bob
    rules_dir = ROOT / ".bob"
    if rules_dir.exists():
        for rule_file in rules_dir.rglob("*.md"):
            doc_id = f"rule-{rule_file.relative_to(rules_dir).as_posix().replace('/', '-').replace('.md', '')}"
            text = rule_file.read_text(encoding="utf-8")
            documents.append({
                "document_id": doc_id,
                "filename": rule_file.name,
                "tags": ["aix", "rule", rule_file.parent.name],
                "text": text,
            })

    # Index recipes from recipes/
    recipes_dir = ROOT / "recipes"
    if recipes_dir.exists():
        for recipe_file in recipes_dir.glob("*.md"):
            doc_id = f"recipe-{recipe_file.stem}"
            text = recipe_file.read_text(encoding="utf-8")
            documents.append({
                "document_id": doc_id,
                "filename": recipe_file.name,
                "tags": ["aix", "recipe", "runbook"],
                "text": text,
            })

    return documents


def ingest_documents(docs: list[dict]) -> None:
    print(f"[*] Ingesting {len(docs)} documents into '{BANK_ID}'...")
    batch_size = 20
    for i in range(0, len(docs), batch_size):
        batch = docs[i : i + batch_size]
        payload = {
            "items": [
                {
                    "document_id": d["document_id"],
                    "filename": d["filename"],
                    "tags": d.get("tags", ["aix"]),
                    "text": d["text"],
                }
                for d in batch
            ]
        }
        res = make_request(f"/v1/default/knowledge-banks/{BANK_ID}/ingest", method="POST", data=payload)
        print(f"    Batch {i // batch_size + 1}: Ingested {len(res.get('document_ids', []))} documents.")


# --------------------------------------------------------------------------- official PDFs

class _PdfLinkParser(html.parser.HTMLParser):
    """Collects (href, title) of every PDF link of the AIX PDFs page."""

    def __init__(self) -> None:
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        href = dict(attrs).get("href") or ""
        if tag == "a" and href.lower().endswith(".pdf"):
            self._href, self._text = href, []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href is not None:
            self.links.append((self._href, " ".join("".join(self._text).split())))
            self._href = None


def curl_download(url: str, target: Path | None, timeout: int) -> tuple[bool, str]:
    """Run curl; write to `target`, or return the body text when `target` is None."""
    command = ["curl", "--silent", "--show-error", "--fail", "--location", "--max-time", str(timeout),
               "--write-out", "%{content_type}"]
    if target is not None:
        command += ["--output", str(target)]
    try:
        result = subprocess.run(command + [url], capture_output=True, text=True, timeout=timeout + 30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    if result.returncode != 0:
        return False, result.stderr.strip() or f"curl exit code {result.returncode}"
    return True, result.stdout


def list_official_pdfs() -> list[tuple[str, str, str]]:
    """Return [(file_name, url, title)] for every PDF of the AIX PDFs page, de-duplicated.

    Each link is resolved against the page URL: most links are `../pdf/<file>`, but a few
    are bare file names that live next to the page, in navigation/.
    """
    ok, page = curl_download(PDF_INDEX_URL, None, 60)
    if not ok:
        raise SystemExit(f"Cannot read the AIX PDFs page: {page}")
    parser = _PdfLinkParser()
    parser.feed(page)
    seen: dict[str, tuple[str, str]] = {}
    for href, title in parser.links:
        url = urllib.parse.urljoin(PDF_INDEX_URL, href)
        seen.setdefault(Path(urllib.parse.urlparse(url).path).name, (url, title))
    return sorted((name, url, title) for name, (url, title) in seen.items())


def download_pdf(name: str, url: str) -> Path | None:
    """Download one PDF into the cache (kept if already complete). None if IBM has no such file."""
    target = PDF_CACHE_DIR / name
    if target.exists() and target.stat().st_size > 0:
        return target
    PDF_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".part")
    ok, info = curl_download(url, partial, 900)
    if ok and "pdf" not in info.lower():
        ok, info = False, f"unexpected content type {info!r}"
    if not ok:
        partial.unlink(missing_ok=True)
        print(f"    ! download failed for {name}: {info}", file=sys.stderr)
        return None
    partial.replace(target)
    return target


MAX_PDF_PAGES = 2000  # Hindsight refuses a PDF with more pages than this


def split_large_pdf(path: Path) -> list[Path]:
    """Split a PDF above MAX_PDF_PAGES into equal parts (needs pypdf); otherwise return it as is."""
    try:
        from pypdf import PdfReader, PdfWriter
    except ImportError:
        return [path]
    reader = PdfReader(str(path))
    total = len(reader.pages)
    if total <= MAX_PDF_PAGES:
        return [path]
    count = -(-total // MAX_PDF_PAGES)
    size = -(-total // count)
    parts: list[Path] = []
    for index in range(count):
        part = path.with_name(f"{path.stem}_part{index + 1}{path.suffix}")
        if not part.exists():
            writer = PdfWriter()
            for number in range(index * size, min(total, (index + 1) * size)):
                writer.add_page(reader.pages[number])
            with part.open("wb") as handle:
                writer.write(handle)
        parts.append(part)
    return parts


def indexed_filenames() -> set[str]:
    """File names of the non-text documents (PDFs) already in the bank."""
    names: set[str] = set()
    offset = 0
    while True:
        page = make_request(f"/v1/default/knowledge-banks/{BANK_ID}/documents?limit=200&offset={offset}")
        docs = page.get("documents", [])
        names.update(d["filename"] for d in docs if d.get("media_type") != "text" and d.get("status") != "failed")
        if len(docs) < 200:
            return names
        offset += 200


def upload_file(path: Path) -> str:
    """Upload one file with multipart/form-data and return the background operation id."""
    boundary = uuid.uuid4().hex
    head = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="files"; filename="{path.name}"\r\n'
        "Content-Type: application/pdf\r\n\r\n"
    ).encode("utf-8")
    body = head + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode("utf-8")
    request = urllib.request.Request(
        f"{HINDSIGHT_URL}/v1/default/knowledge-banks/{BANK_ID}/files/ingest",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=600) as response:
        result = json.loads(response.read().decode("utf-8"))
    operations = result.get("operation_ids") or []
    return operations[0] if operations else ""


def wait_for_operation(operation_id: str) -> tuple[str, str]:
    """Poll a background operation; return (status, error)."""
    deadline = time.monotonic() + PDF_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        op = make_request(f"/v1/default/knowledge-banks/{BANK_ID}/operations/{operation_id}")
        if op.get("status") not in ("pending", "running", "processing", "queued"):
            return str(op.get("status")), str(op.get("error_message") or op.get("error") or "")
        time.sleep(5)
    return "timeout", f"not finished after {PDF_TIMEOUT_SECONDS} s"


def ingest_official_pdfs(only: list[str], list_only: bool) -> int:
    """Download and ingest the official AIX PDFs. Returns the number of failures."""
    print(f"[*] Reading the official AIX PDF list ({PDF_INDEX_URL})...")
    pdfs = list_official_pdfs()
    if only:
        pdfs = [p for p in pdfs if any(o.lower() in p[0].lower() for o in only)]
    print(f"    {len(pdfs)} PDF(s) selected.")
    if list_only:
        for name, _url, title in pdfs:
            print(f"    {name:34s} {title}")
        return 0

    done = indexed_filenames()
    failures = 0
    for number, (name, url, title) in enumerate(pdfs, start=1):
        label = f"[{number}/{len(pdfs)}] {name} ({title})"
        if name in done:
            print(f"    = {label}: already indexed, skipped")
            continue
        downloaded = download_pdf(name, url)
        if downloaded is None:
            failures += 1
            continue
        for path in split_large_pdf(downloaded):
            if path.name in done:
                print(f"    = {path.name}: already indexed, skipped")
                continue
            started = time.monotonic()
            print(f"    + {label}: {path.name} {path.stat().st_size / 1e6:.1f} MB, uploading...", flush=True)
            try:
                status, error = wait_for_operation(upload_file(path))
            except (urllib.error.URLError, OSError) as exc:
                status, error = "error", str(exc)
            seconds = time.monotonic() - started
            if status == "completed":
                print(f"      ready in {seconds:.0f} s")
            else:
                failures += 1
                print(f"      ! {status} after {seconds:.0f} s: {error}", file=sys.stderr)
    return failures


def verify_knowledge_base() -> None:
    print("[*] Verifying semantic search on Knowledge Bank...")
    test_queries = [
        "How do I create and mirror a volume group on AIX?",
        "What is the AIX equivalent of systemctl to restart sshd?",
        "How to configure 16MB large pages for Oracle SGA on Power Systems?",
        "How to check permanent hardware errors in errpt?",
        "What are the recommended VMO settings for AIX memory tuning?",
    ]
    for q in test_queries:
        search_res = make_request(
            f"/v1/default/knowledge-banks/{BANK_ID}/search",
            method="POST",
            data={"query": q, "max_tokens": 1024, "budget": "mid"},
        )
        results = search_res.get("results", [])
        top_doc = results[0]["filename"] if results else "None"
        snippet = results[0]["text"][:120].replace("\n", " ") if results else ""
        print(f"  Query: '{q}' -> Top hit: {top_doc} | Snippet: {snippet}...")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pdfs", action="store_true", help="also download and ingest the official AIX PDFs")
    parser.add_argument("--pdf-only", action="store_true", help="only the PDFs (implies --pdfs)")
    parser.add_argument("--only", action="append", default=[], metavar="TEXT",
                        help="only PDFs whose file name contains TEXT (repeatable)")
    parser.add_argument("--list", action="store_true", help="list the selected PDFs and exit")
    args = parser.parse_args()

    ensure_knowledge_bank()
    if not args.pdf_only and not args.list:
        ingest_documents(REFERENCE_CHAPTERS + load_workspace_documents())
        verify_knowledge_base()
    failures = 0
    if args.pdfs or args.pdf_only or args.list:
        failures = ingest_official_pdfs(args.only, args.list)
    if failures:
        print(f"[!] {failures} PDF(s) failed; re-run the same command to retry them.", file=sys.stderr)
        return 1
    print("[+] AIX Knowledge Base successfully built and indexed in Hindsight!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
