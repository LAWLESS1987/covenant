# Covenant on Linux (Debian 13)

Started 2026-11-25 (A492), for running Covenant on the Debian towers. This
folder holds the Linux launchers. Ported so far: **2 of the 53 tracked `.bat`
files** (`covenant_prod.bat`, `TRADER_TASK.bat`), and **all 8 Covenant scheduled
tasks** on the operator's PC: the 5 this repository registers, and the 3 that
start from other folders (`site\hf_mirror.vbs` and `site\site_autodeploy.vbs`,
which run this repository's `tools/`, and `covenant-adopt`, whose Linux updater
lives in that folder as its README says host config should).

## What works today

| Windows | Linux | Tested how |
|---|---|---|
| `covenant_prod.bat` | `linux/covenant_prod.sh` | `linux/test_covenant_prod_sh.sh`, with fake nodes, under WSL Ubuntu 26.04 |
| `covenant_prod.bat stop` | `linux/covenant_prod.sh stop` | same |
| `covenant_prod.bat status` | `linux/covenant_prod.sh status` | same |

The towers run real nodes on Debian. The first real run is recorded in
KNOWN_ISSUES A514 (2026-12-01).

## A tower: one node, its own identity, one address (A500)

**A tower does not follow "First run on a fresh Debian 13 machine" below.**
- That section is the laptop's three production nodes. It copies
  `covenant_A.db.key`, the founder key, and its nodes listen on every interface.
- On a tower it would make another node A, reachable from the whole office
  network.

A tower uses `linux/covenant_tower.sh` instead.

```sh
sudo apt install git python3 python3-venv
git clone https://github.com/LAWLESS1987/covenant.git && cd covenant
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt "numpy>=2,<3"
# join the tailnet first (the operator's sign-in), then:
cat > ops/tower.env <<'EOF'
COVENANT_TOWER_ID=E
COVENANT_TOWER_PEERS=<main PC's tailnet address>:5081
EOF
linux/covenant_tower.sh            # start
linux/covenant_tower.sh status
linux/covenant_tower.sh stop       # deletes nothing
```

- **Its own identity.**
  - One node per tower, with a letter from E to Z. A, B and C (the laptop) and
    D (the main PC) are refused.
  - On first start the node makes its own key, `nodeE_prod.db.key`, readable by
    this account only. Back it up: it is this node's identity.
  - Nothing else is copied but `genesis.json`, which is in the repository.
- **One address.**
  - By default the node listens on `tailscale ip -4`, or on
    `COVENANT_TOWER_BIND`. Empty, `0.0.0.0` and `::` are refused.
  - `linux/run_node_bound.py` replaces the core's every-interface default for
    all three listeners (API, peer, bridge) at runtime, the way the main PC's
    node D has since 2026-10-31.
- **Refused while a production key is on the machine:** `covenant_A.db.key`,
  `nodeA..D_prod.db.key`, or `~/.covenant-keys/covenant_A.db.key`. Move it off;
  the script deletes nothing.
- **Settings:** `COVENANT_TOWER_ID`, `_BIND`, `_PEERS` and `_PORT` (default
  5000; the peer port is +1), from the environment or `ops/tower.env`. That
  file sets those four names and nothing else.
- **Not done:** start at boot, a watchdog (`covenant_watchdog.py` watches A, B
  and C by name), or timers. Those come after the first tower has run.
- **Before a tower is dialled back:**
  - the main PC's node D and the laptop's A, B and C list peers by hand (A29);
  - adding a tower's address to them is a separate step, on each machine's own
    word.

### Adding the next tower: what tower F measured (2026-11-28/29)

Tower F (Debian 13) was the first. These steps are what worked there, and what
did not, in the order it happened. Placeholders stand for tailnet addresses,
which never go in this repository.

1. **Pick the next free letter.** F is taken. A, B, C and D are refused.
2. **Tailscale.**
   - *With an admin (sudo) account:* install Tailscale as a system service and
     join the tailnet. The tower then has its own tailnet address, and
     `covenant_tower.sh` listens on it by default. Not yet run on a real tower.
   - *Without admin rights (tower F):* user-level Tailscale gives the tower no
     tailnet address to listen on. F listens on `127.0.0.1`
     (`COVENANT_TOWER_BIND=127.0.0.1`) and a relay on the tower carries peer
     traffic both ways. That relay lives outside this repository and is not
     written up here yet.
   - *Ports under the relay:* F's relay listens on loopback at each peer's own
     peer port (5001, 5021, 5061, 5081), so F's node moved to API 5100, peer
     5101 and bridge 5111 (`COVENANT_TOWER_PORT=5100`). The first try, on 5001,
     collided with the relay for node A.
3. **The code.** F runs a downloaded archive of main, not a git clone, because
   git needed admin rights. A clone is needed to take updates: install git when
   an admin can.
4. **Start it:** `ops/tower.env` (letter, bind, peers, port), then
   `linux/covenant_tower.sh`. F caught up 177 blocks from node D. While
   catching up it logs `SYNC WAIVED HOLD` on a few blocks: A98's waiver for a
   hold that alleged nothing, expected.
5. **Dial it back.** A tower only dials out until the others list it.
   - Main PC: one line `<tower>:<peer port>` in node D's private
     `security/state/tower_peers.txt`, then restart D through its own launcher.
     D's watcher reads the same file each pass.
   - Laptop: append `<tower>:<peer port>` to the gitignored
     `ops/local_peers.txt`, then `python rolling_restart.py --only A`. B and C
     reach towers through A.
6. **Timers:** `linux/install_timers.sh install`, then
   `linux/install_timers.sh enable refine-check`. It ran green on F in 37 s.
   `guard` is the laptop's and is refused here (A502).
7. **Start at boot, and restart when it stops answering (A510, 2026-12-01).**
   F made both by hand: a user service that runs `covenant_tower.sh start`
   with lingering on, and a 1-minute check of the node's `/health` that
   restarts it after three misses, at most once every 10 minutes.
   `linux/tower_service.sh` now writes the same thing:
   ```sh
   bash linux/tower_service.sh install   # writes tower-node.service, tower-health.service/.timer; enables nothing
   bash linux/tower_service.sh enable    # node at boot + the 1-minute check
   loginctl enable-linger "$USER"   # or the node does not start after a reboot (it warns until this is on)
   bash linux/tower_service.sh status
   ```
   - It refuses to install where `covenant_tower.sh` refuses (no letter, or
     A to D).
   - Its units do not start with `covenant-`, so `install_timers.sh remove`
     never takes them.
   - Every miss and restart is a line in `logs/tower_watch.log`.
   - `remove` moves the unit files aside and leaves the node running.
   - **Tower F already has hand-made units for this.** Installing these
     beside them would make two watchdogs. On F, remove its own units first,
     or leave it as it is.
   - **Not run on a real tower yet.** It is tested with fake `systemctl`,
     `loginctl` and launcher (`linux/test_tower_service_sh.sh`, plus seven
     mutants in `linux/mutate_tower_service_sh.sh`), and its check was driven
     against the real `covenant_tower.sh` in dry-run mode.

**Tests:**

```sh
bash linux/test_covenant_tower_sh.sh "$PWD"      # must end "0 failed"
bash linux/mutate_covenant_tower_sh.sh "$PWD"    # every line CAUGHT
bash linux/test_tower_service_sh.sh "$PWD"       # A510: must end "0 failed"
bash linux/mutate_tower_service_sh.sh "$PWD"     # A510: every line CAUGHT
```

`test_a500_tower_launcher.py` runs the wrapper's refusals on every platform,
and the shell suite where bash and `/proc` exist.

### When a tower's node runs in a sandbox (tower H, 2026-12-26)

Tower H starts its node in a sandbox of its own: the code is read-only, the database has its own folder, and the rest of the
home folder is out of reach. The files for it are not in this repository yet. What it means for the code:

- The node may write only in `ops/` and `logs/`. Anywhere else it gets "Read-only file system", and goes on.
- A record there is kept over restarts, unless its name says that it is code or a setting (`*grant*.json`, `*policy*.json`,
  `*signers*.json`, `*peers*.json`, `local_*`). Those are set aside at each start.
- The gate's tests do not run in that sandbox, so a new record written in another folder would pass them and fail there.

## First run on a fresh Debian 13 machine

*(The laptop's production nodes A, B and C. Not a tower: see A500 above.)*

```sh
sudo apt install git python3 python3-venv curl
git clone https://github.com/LAWLESS1987/covenant.git && cd covenant
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/pip install "numpy>=2,<3"   # the spiking network's fast CPU path (CI's pin); without it, pure Python
# copy genesis.json and covenant_A.db.key from the existing install (never commit them)
bash linux/test_chain_join.sh <copy-of-a-node-db> genesis.json   # proves this machine joins the chain first
linux/covenant_prod.sh            # start
linux/covenant_prod.sh status
```

**Start nodes only through `linux/covenant_prod.sh`** (or `run_node.py` with
its judge settings). A bare `python3 covenant_unified_v8.py` falls back to the
Claude judge, which fails closed without an API key, so it refuses to sync from
block 2 on; and it does not know the `deferring` judge production uses (A498).

## Interoperability, measured (A498)

- **The Windows-built chain joins on Linux.** A fresh Linux node, started with the
  Windows `genesis.json`, synced all 174 blocks of a copy of node A's chain from
  a second Linux node: same length, same tip hash, in about 12 s
  (`linux/test_chain_join.sh`; with a changed genesis it refuses, exit 1).
- **The gate scores the chain the same on both.** All 175 judged payloads, scored
  by the committed model on Windows and on Linux: identical scores and verdicts,
  and A124 (can a new node join) 3/3 on both, margin 0.2680.
- **The spiking network needs no link between machines.** Its neurons compute
  where they are (pure Python, numpy, or a CUDA GPU); TETSU's GPU lease is a file
  on TETSU, absent on a tower, which reads as free. Every spiking and
  node-to-node suite passed in the full Linux sweep of the merged code (octopus
  34/34, SNN backends 10/10, GPU lease 13/13, grid guard 86/86, spore roads
  32/32, peer version 14/14, mesh split 49/49, listener bind 20/20, chain
  serialisation 15/15).
- **Not measured here:** a Windows node and a Linux node talking over a real
  network. Starting a listener on the Windows PC for it was refused, and
  covenant_unified_v8 has no loopback-only option, so that waits for the first
  tower on the LAN or tailnet.

## Stop / remove

- **Stop:** `linux/covenant_prod.sh stop`. It ends the watchdog first, then the
  three nodes. Databases are untouched.
- **Nothing starts at boot.** This folder installs no service, timer or cron
  entry (the lesson of A14). If you add one yourself, remove it the same way
  you added it.
- **Remove completely:** stop it, then delete the `covenant` folder and
  `~/.covenant-keys`. The key folder holds the node's identity key, so keep a
  copy first if you ever want the same node back.

## Fixed for Linux (A492)

Three Windows-only paths broke under Linux. Each was found by running the code
there, and each is now fixed and tested by `test_a492_linux_paths.py`:

1. **`ops/hidden_task.py`** passed a Windows-only `creationflags`, so under
   Linux the child never ran and nothing was logged. It now passes the flag
   only on Windows, logs any launch failure, and refuses a `.bat` off Windows.
2. **`covenant_watchdog_guard.py`** asked `tasklist` whether the watchdog was
   alive, and under Linux got "no" for a running one. It now reads `/proc`.
3. **The watchdog's twin check** used PowerShell and skipped under Linux. It
   now lists processes from `/proc` and stops an older twin with TERM.

## Scheduled tasks (systemd user timers)

`linux/install_timers.sh` writes the eight Windows tasks as systemd user
timers, on the Windows tasks' own schedules:

| Timer | Windows task | Runs | Time limit |
|---|---|---|---|
| `guard` | CovenantGuard | every 2 min | 10 min |
| `refine-check` | CovenantRefineCheck | every 15 min, at :03 | 10 min |
| `ambassador` | CovenantAmbassador | every 3 h: 02, 05, 08 ... 23 | 2 h 50 min |
| `distill` | CovenantDistill | daily 02:30 | 6 h |
| `trader` | CovenantTrader | daily 09:00 (`linux/trader_task.sh`) | 72 h |
| `hf-mirror` | CovenantHFMirror | every 2 h, :05 on odd hours | 72 h |
| `site-autodeploy` | CovenantSiteAutoDeploy | every 15 min, at :07 | 72 h |
| `adopt` | covenant-adopt | daily 05:00 (`~/covenant-adopt/linux/run_adopt.sh`) | 72 h |

**Which to enable where -- the quorum's answer (2026-11-26, five seats, A492):**

| Timer | Towers | Seats |
|---|---|---|
| `guard` | all three | 5 of 5 |
| `refine-check` | all three | 4 of 5 |
| `distill` | one | 3 of 5 (2 said all) |
| `ambassador` | none | 4 of 5 |
| `trader` | none | 5 of 5 |
| `hf-mirror` | one machine in all (2 said none) | 3 of 5 |
| `site-autodeploy` | one machine in all (2 said none) | 3 of 5 |
| `adopt` | none | 3 of 5 |

**Restated for `guard` (A502, 2026-11-28).** The row above is the quorum's
answer as given; it came before the towers had a launcher of their own (A500).
`guard` watches the laptop's nodes A, B and C (ports 5000, 5020, 5060) and
revives the watchdog that runs them by name. On tower F it reported nodes down
and failed every two minutes, so it was disabled there. `install_timers.sh` now
enables `guard` only where nodes A, B and C live (their databases and keys in
this checkout): on a tower `all` skips it and naming it is refused. A tower's
own node is watched by its own watchdog, which is not in this repository yet.

"One" counts the laptop: it runs `hf-mirror` and `site-autodeploy` today, so
while it does, the towers enable neither. `install`, `enable` and `status`
warn when lingering is off, because without it every timer stops at logout and
none starts after a reboot (the risk two seats named first).

**Enable `hf-mirror` and `site-autodeploy` on one machine only.** The laptop
runs them today; a second machine would push and deploy the same things. On
Linux, `site-autodeploy` needs the website checkout at
`~/site/lawless1987-website-backup/website` (or `COVENANT_SITE_DIR`) and `node`
(`sudo apt install nodejs`, or `COVENANT_NODE_DIR`). `adopt` merges into this
checkout and restarts the nodes: see the covenant-adopt folder's README.

```sh
linux/install_timers.sh install            # writes the units; enables NOTHING
linux/install_timers.sh enable guard,refine-check,distill
linux/install_timers.sh enable ambassador  # SENDS messages
linux/install_timers.sh enable trader      # TRADES
linux/install_timers.sh status
loginctl enable-linger "$USER"             # so timers run when nobody is logged in
```

Set the tower's time zone to the office's first (`sudo timedatectl set-timezone
America/Chicago`): the schedules are local time.

**Stop / remove timers:** `linux/install_timers.sh disable NAME` stops one.
`linux/install_timers.sh remove` disables all eight and moves their unit files
to `logs/retired-units/`, never deleting them. It touches only those sixteen
files: any other unit, even one named `covenant-*`, is left alone (A502; until
then it took every `covenant-*` unit in the folder). `loginctl disable-linger "$USER"`
undoes lingering.

Until 2026-11-28 this section said no timer had run a real script on Debian,
only fakes under WSL, and that the first tower would decide it. Tower F
(Debian 13) decided it: `refine-check` ran for real in 37 s and its timer has
fired green on schedule; `guard` did not belong there (above). The other six
are installed on F but not enabled, so they are still unmeasured on Debian.

## Re-running the tests

From WSL or any Linux shell, at the repository root:

```sh
bash linux/test_covenant_prod_sh.sh "$PWD"
bash linux/mutate_covenant_prod_sh.sh "$PWD" "$PWD/linux/test_covenant_prod_sh.sh"
```

The first must end `0 failed`. The second breaks the script three ways on
purpose (no working-directory check, wrong stop order, wrong peers), and each
break must be `CAUGHT`. Both use throwaway copies in `/tmp` with fake nodes,
and start or stop nothing real.

The timers, the same way:

```sh
bash linux/test_install_timers_sh.sh "$PWD"
bash linux/mutate_install_timers_sh.sh "$PWD"
```

The test replaces `systemctl` with a logger, so nothing is installed or
enabled. It uses `systemd-analyze` to check the units and the calendars when it
is installed. The breaks: a plain install that enables everything, the
Ambassador schedule shifted to 00:00, a remove that deletes instead of
moving aside, `guard` allowed on any machine, `all` refusing instead of
skipping `guard`, and a remove that sweeps every `covenant-*` unit again.
