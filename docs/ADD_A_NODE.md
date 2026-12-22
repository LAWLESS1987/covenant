# Adding a node: one page

*Written 2026-12-01 (A510), from the quorum's R5: "so the next node can be added without the assistant". The
steps are not new. They are the pages below, which hold the detail and what each step measured. This page says
which one to follow, what never bends, and what still needs a person.*

## Which page

| The machine | Follow |
|---|---|
| A Debian machine of the operator's (a "tower") | `linux/README.md`: "A tower: one node, its own identity, one address" and "Adding the next tower" (steps 1-7) |
| Someone else's PC (a second operator) | `docs/PARTNER_NODE.md` |
| The laptop's A, B, C or the main PC's D | Not an addition. They exist; `covenant_prod.bat` / `linux/covenant_prod.sh` run them |

## What never bends

- **Its own identity.** A new node makes its own key on first start. Never copy `covenant_A.db.key` (the founder
  key) or any `nodeA..D_prod.db.key` onto it. `linux/covenant_tower.sh` and `linux/run_node_bound.py` refuse to
  start while one is on the machine, and refuse a key that is a byte copy of one (A500).
- **One address.** A node listens on the tailnet address, or loopback behind a relay. Empty, `0.0.0.0` and `::`
  are refused.
- **A letter of its own, E to Z.** A to D are refused. F and G are taken (walked 2026-12-01: A, B, C, D, F, G
  answered; the phone runs a node too). **No tool checks that a letter is unused across the mesh**: walk the mesh
  first (node A's `/peers`, then each peer's own `/health` `node_id`) and pick a letter nobody answers with.
- **Nothing in this repository holds an address.** Placeholders only; addresses live in gitignored files.
- **Dialling back is each machine's own step.** The laptop and the main PC list peers by hand (A29); adding the
  new node to them is a line in each one's private peer file, done on that machine (linux/README step 5).

## What still needs a person

- Joining the tailnet (the operator's sign-in).
- Admin rights on the new machine (`sudo`) for git and a system Tailscale. Without them, see tower F's route in
  linux/README step 2.
- `loginctl enable-linger "$USER"`, so the node starts after a reboot with nobody logged in.
- The dial-back lines on the laptop and the main PC.

## After it is up

- `linux/tower_service.sh install`, then `enable`: the node starts at boot, and a 1-minute check restarts it after
  3 misses, at most once per 10 minutes (A510). On tower F, which has hand-made units for this, remove those first
  or leave F as it is.
- `linux/install_timers.sh install`, then `enable refine-check` (linux/README step 6). `guard` is the laptop's and
  is refused elsewhere (A502).
- `covenant_coordination.py` (A505) on any machine that reads the others: a new node shows up there only once it
  is listed in that machine's gitignored `ops/coordination_peers.json`.

## Checks

```sh
bash linux/test_covenant_tower_sh.sh "$PWD"      # the launcher, fake nodes: "0 failed"
bash linux/test_tower_service_sh.sh "$PWD"       # boot start + health check, fakes: "0 failed"
python test_a500_tower_launcher.py               # refusals on every platform; the shell suite where bash runs
python test_a510_tower_service.py                # the A510 suite and its twelve mutants where bash runs
```

`tower_service.sh` first ran on a real tower on 2026-12-01, and the two faults it showed are fixed (A514).
**Not measured:** a system-Tailscale tower (admin route) has not
been run either (linux/README step 2).
