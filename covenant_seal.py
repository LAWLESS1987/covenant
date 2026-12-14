#!/usr/bin/env python3
"""
covenant_seal.py -- "they can tell, but they cannot recreate."

Two separate things, deliberately kept apart:

  PROOF  (public)   a manifest of SHA-256 hashes plus one root hash. Anyone
                    holding it can verify that a file they are shown is
                    byte-identical to yours, and can prove the set existed
                    in this exact state at a point in time. It reveals
                    nothing about the contents. Hashes are one-way: you
                    cannot rebuild a file from its digest.

  SECRECY (private) the files themselves, encrypted with AES-256-GCM under a
                    key derived from YOUR passphrase by scrypt. Without the
                    passphrase the archive is noise.

Publish the proof. Keep the archive. That is the whole shape of it.

  covenant_seal.py manifest     write MANIFEST.sha256 + SEAL_ROOT.txt
  covenant_seal.py public       write SEAL_PUBLIC.txt -- root + hashed
                                filenames, safe to hand to anyone
  covenant_seal.py verify       re-hash everything, report any drift
  covenant_seal.py encrypt --keyfile PATH
                                unlock by POSSESSION -- nothing to remember,
                                nothing to write down. Add --passphrase to
                                require both.
  covenant_seal.py encrypt      passphrase only
  covenant_seal.py decrypt DIR [--keyfile PATH]
                                restore regular files into a NEW directory.
                                Restores accept 100,000 members and up to
                                4 GiB of expanded TAR data including headers.
                                Older archives with links or special files
                                require a separate recovery procedure.

FOUR THINGS WORTH BEING BLUNT ABOUT

1. This NEVER deletes your plaintext. Encrypting is not moving. Delete the
   originals yourself, only after you have decrypted the archive into a
   scratch folder and confirmed you can read it. An encrypted file you
   cannot open is not a backup, it is a loss with extra steps.

2. Nothing you type here leaves this machine. Not to disk, not to a log, not
   to Claude. With --keyfile there is nothing to type at all: the archive
   opens for whoever holds that file.

   Either way there is no reset. Lose the passphrase, or lose the key file,
   and the archive is gone.

   AND THE ONE THAT ACTUALLY BITES: --keyfile is only secrecy if the key file
   lives somewhere the archive does not. Both in covenant\\ means anyone who
   copies the folder has the lock and the key. The tool warns, and then does
   what you asked -- integrity still holds, secrecy does not.

3. covenant_A.db.key is inside this archive. It is your founder identity AND
   the genesis mint key. Sealing it and then losing the passphrase loses the
   genesis balance permanently. Keep an UNENCRYPTED copy somewhere physically
   safe before you rely on this.

4. What this protects against: someone who gets a copy of the folder, a
   backup, or the disk. What it does not protect against: anything running
   on this machine while you are logged in, which can read the plaintext
   directly. Encryption at rest is a real control with a narrow scope.
"""
import argparse
import getpass
import gzip
import hashlib
import io
import json
import os
from pathlib import Path, PureWindowsPath
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))

# Big, regenerable, or actively written by a running node. Excluded so the
# manifest is stable and the archive is not mostly virtualenv.
EXCLUDE_DIRS = {".venv", "__pycache__", ".git", "logs", "node_modules",
                # A65 (2026-09-16). `.claude/` is agent-session tooling -- hooks,
                # settings, a transcript-scanning script -- not part of the
                # delivery, and its settings.local.json holds this machine's own
                # permission list. The finding said this walker would TRIPLE the
                # manifest for want of this line; the directory did not exist
                # when that was written and does now, so the next `manifest`
                # would have proved it.
                ".claude",
                # Scratch restores. Without this, `decrypt _unsealtest`
                # followed by `manifest` seals a copy of the archive inside
                # the next archive. Observed on the real folder: 129 files
                # became 261 and covenant_sealed.bin doubled to 1.4 MB.
                # A manifest must not swallow its own output.
                "_unsealtest", "_unseal", "scratch", "_to_delete",
                # A85 (2026-09-10). THE MANIFEST LISTS FILENAMES, AND THIS
                # REPOSITORY IS PUBLIC.
                #
                # `private/` is gitignored (.gitignore:210) precisely because a
                # per-asset quantity is the portfolio and CONSTITUTION II.4
                # keeps that unpublished. It was not excluded here, so running
                # the documented `covenant_seal.py manifest` today walked it and
                # wrote 466 private paths into MANIFEST.sha256 -- a TRACKED file
                # in a PUBLIC repo. Measured: names like
                # portfolio_whole_2026-09-02.csv, coinbase_balances_*.csv and
                # the NSF draft filenames. The committed manifest has zero
                # private/ entries, so nothing has been published; it was built
                # on 2026-09-09 before private/ had grown, and the next
                # regeneration would have done it.
                #
                # It is also simply wrong as a manifest: private/ is not part of
                # the delivery, so a verifier on another machine could never
                # match it.
                "private",
                # And `.claude/` holds agent scratch, including leftover git
                # worktrees. Measured on the same run: 24,638 of 25,859 manifest
                # entries were worktree copies -- the manifest grew 45x and
                # verify_bundle reported "25859 in manifest, 25859 changed or
                # missing", a record that certifies nothing about anything.
                ".claude"}
EXCLUDE_EXT = {".pyc", ".pyo", ".tmp",
               # 88MB of vendor installer is not your work and does not
               # need sealing. Re-downloadable; excluded from both the
               # manifest and the archive.
               ".msi", ".exe", ".zip"}
EXCLUDE_SUFFIX = ("-wal", "-shm")          # sqlite sidecars: in flux
# A SEAL MUST NOT HASH ITS OWN OUTPUT. Every name here is something this
# script WRITES; leaving one in the walk means producing a proof changes the
# set the proof is about, so the proof is invalid the moment it exists.
# Caught live 2026-08-29: `merkle` wrote SEAL_MERKLE.txt, `prove` then walked
# a set containing it, and a legitimate proof failed against the root printed
# seconds earlier. Same landmine verify_bundle.py documents as M48.
EXCLUDE_NAMES = {"covenant_sealed.bin", "covenant_sealed.json",
                 "MANIFEST.sha256", "SEAL_ROOT.txt", "SEAL_PUBLIC.txt",
                 "SEAL_MERKLE.txt",
                 # Written by covenant_anchor.py, not by this file -- which is
                 # why it survived the original exclusion list. Same loop one
                 # level up: anchoring root R writes this file, which changes
                 # the tree, so the anchored root no longer matches the folder
                 # it certifies. Its integrity comes from being ON CHAIN
                 # (block_index), not from being inside the manifest.
                 "SEAL_ANCHOR.json"}
# Proofs are outputs too, and there can be any number of them.
EXCLUDE_PREFIX = ("PROOF_",)

# Distinguishes 'caller passed nothing' from 'caller passed None on purpose'.
_SENTINEL = object()

SCRYPT_N, SCRYPT_R, SCRYPT_P = 1 << 17, 8, 1     # ~128 MB, ~1s. Deliberate.
MAGIC = b"CVNTSEAL1"
INFO = b"covenant-seal-v1"

# How the archive key was derived. Stored in covenant_sealed.json so decrypt
# does not have to guess.
MODE_PASS = "passphrase"
MODE_KEY = "keyfile"
MODE_BOTH = "keyfile+passphrase"


# ------------------------------------------------------------------ walk --
def git_ignored_set():
    """Every UNTRACKED file git ignores, or None if git cannot answer here.

    A85 (2026-09-10). THE STATIC LIST WAS NOT THE REPOSITORY'S OWN ANSWER, and
    the gap was not academic. Measured on this tree, the walk carried 131
    git-ignored files, among them:

        holdings.txt, holdings.txt.bak-*     the portfolio
        coinbase_balance.json/.txt           balances
        coinbase_history.csv, balance.png
        covenant_A.db.key, nodeA_prod.db.key, nodeB_prod.db.key,
        nodeC_prod.db.key                    NODE IDENTITY KEYS
        trader_config.json                   armed state and budgets
        private/  (466 files)                CONSTITUTION II.4

    MANIFEST.sha256 records NAME, SIZE and HASH, it is TRACKED, and this
    repository is PUBLIC. This file's own manifest command already prints
    "MANIFEST.sha256 lists your FILENAMES -- use `public` for a version safe to
    hand to someone you are not sharing names with", so the sensitivity was
    known; the default path simply did not honour it.

    .gitignore is the repository's own statement of what is not part of it --
    private, generated or not shipped, and all three are reasons a public
    integrity record should not name the file. Asking git is therefore not a
    heuristic; it is the definition, and it cannot drift the way a hand-kept
    second list drifts.

    ONE CALL, not one per path. `--others --ignored --exclude-standard` lists
    ignored UNTRACKED files only, so a TRACKED file is never dropped from the
    manifest even if it matches a pattern -- which is right: a tracked file IS
    part of the delivery.

    Returns None when git cannot answer. The caller must then say so out loud
    rather than quietly producing a wider manifest, because "could not check"
    is not "nothing to exclude" -- the lesson of A73, A76 through A82.
    """
    try:
        p = subprocess.run(["git", "ls-files", "--others", "--ignored",
                            "--exclude-standard", "-z"],
                           cwd=HERE, capture_output=True, timeout=120)
    except Exception:                                        # noqa: BLE001
        return None
    if p.returncode != 0:
        return None
    return {x.decode("utf-8", "replace").replace("\\", "/")
            for x in p.stdout.split(b"\0") if x.strip()}


def walk(ignored=_SENTINEL):
    """Yield (relative path, full path) for every file the delivery contains.

    `ignored` is computed once per walk by default; pass a set (or None) to
    control it, which is what the A85 suite does to test both modes.
    """
    if ignored is _SENTINEL:
        ignored = git_ignored_set()
    for root, dirs, files in os.walk(HERE):
        rel_root = os.path.relpath(root, HERE).replace("\\", "/")
        keep = []
        for d in sorted(dirs):
            if d in EXCLUDE_DIRS:
                continue
            # AN IGNORED DIRECTORY ARRIVES AS ONE ENTRY, NOT AS ITS FILES (2026-09-14).
            # `git ls-files --others --ignored --exclude-standard` COLLAPSES a wholly
            # ignored directory to "path/" with a trailing slash -- and for a nested
            # repository it cannot descend at all. The membership test below compares
            # FILE paths, so every file underneath slipped through it. Measured the day
            # the private phone app was gitignored here: regenerating the manifest wrote
            # 52 `mobile/app/...` paths into a TRACKED file in this PUBLIC repository --
            # A85's exact defect, by a mechanism A85 did not cover. Prune the subtree.
            reld = d if rel_root == "." else rel_root + "/" + d
            if ignored and (reld + "/") in ignored:
                continue
            keep.append(d)
        dirs[:] = keep
        for f in sorted(files):
            if f in EXCLUDE_NAMES or os.path.splitext(f)[1] in EXCLUDE_EXT:
                continue
            if f.endswith(EXCLUDE_SUFFIX) or f.startswith(EXCLUDE_PREFIX):
                continue
            full = os.path.join(root, f)
            rel = os.path.relpath(full, HERE).replace("\\", "/")
            if ignored and rel in ignored:
                continue
            yield rel, full


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_manifest():
    rows = []
    for rel, full in walk():
        try:
            rows.append((rel, os.path.getsize(full), sha256_file(full)))
        except OSError as e:
            print(f"  skipped {rel}: {e}")
    rows.sort()
    return rows


def root_hash(rows):
    """One hash over the whole set. Changing any byte of any file, renaming
    one, adding one, or removing one changes this value."""
    h = hashlib.sha256()
    for rel, size, digest in rows:
        h.update(f"{digest}  {size}  {rel}\n".encode())
    return h.hexdigest()



# --------------------------------------------------------------- merkle --
# FOLLOWABLE BRANCHES, SEALED BASE.
#
# root_hash() above is a single linear digest over every row: it proves the
# SET, and to let anyone check one file you must hand them the whole
# manifest -- all 134 filenames and hashes. That is all-or-nothing
# disclosure, and it is the reason this section exists.
#
# A Merkle tree over the same rows lets you prove ONE file belongs to the
# sealed set by revealing that file plus about log2(n) sibling hashes --
# eight of them for 134 files -- and NOTHING about the other 133. The root
# stays public, the branch is followable, the base stays shut.
#
# THE FLAT ROOT IS NOT REPLACED. It is already published in SEAL_ROOT.txt
# and anchored into the chain at block 2; changing what `root` means would
# invalidate a proof somebody may already hold. The merkle root is written
# alongside it, as a second and different claim.
#
# DOMAIN SEPARATION, and why it is not decoration. A tree that hashes leaves
# and internal nodes the same way lets an attacker present an internal node
# AS a leaf -- the classic second-preimage weakness (and the duplicated-last
# -node variant that cost Bitcoin a CVE). Leaves are hashed under a 0x00
# prefix and internal nodes under 0x01, so no leaf digest can ever equal an
# internal one, and an odd node is CARRIED UP rather than duplicated.
#
# WHAT A PROOF STILL LEAKS, stated because a proof that oversells itself is
# worse than none: it reveals the number of files (the tree depth) and the
# proven file's position among the sorted rows. It does not reveal any other
# filename, size or content.
def _leaf(rel, size, digest):
    return hashlib.sha256(b"\x00" + f"{digest}  {size}  {rel}".encode()
                          ).hexdigest()


def _pair(a, b):
    return hashlib.sha256(b"\x01" + bytes.fromhex(a) + bytes.fromhex(b)
                          ).hexdigest()


def merkle_levels(rows):
    """Every level of the tree, leaves first. rows must already be sorted --
    build_manifest() sorts them, and the order IS part of the commitment."""
    level = [_leaf(rel, size, digest) for rel, size, digest in rows]
    if not level:
        return [[hashlib.sha256(b"\x00").hexdigest()]]
    levels = [level]
    while len(level) > 1:
        nxt = []
        for i in range(0, len(level) - 1, 2):
            nxt.append(_pair(level[i], level[i + 1]))
        if len(level) % 2:
            nxt.append(level[-1])      # carried, never duplicated
        levels.append(nxt)
        level = nxt
    return levels


def merkle_root(rows):
    return merkle_levels(rows)[-1][0]


def merkle_proof(rows, index):
    """[(side, hash), ...] from the leaf up. `side` says whether the sibling
    sits left or right, which the verifier needs to hash in the right
    order."""
    levels = merkle_levels(rows)
    proof, i = [], index
    for level in levels[:-1]:
        if i % 2 == 0:
            if i + 1 < len(level):
                proof.append(("right", level[i + 1]))
        else:
            proof.append(("left", level[i - 1]))
        i //= 2
    return proof


def verify_merkle(leaf, proof, root):
    h = leaf
    for side, sib in proof:
        h = _pair(sib, h) if side == "left" else _pair(h, sib)
    return h == root


def cmd_prove(args):
    """Prove ONE file is in the sealed set, revealing nothing else."""
    rows = build_manifest()
    target = args.path.replace("\\", "/")
    idx = next((i for i, (rel, _s, _d) in enumerate(rows)
                if rel.replace("\\", "/") == target), None)
    if idx is None:
        print(f"  {args.path} is not in the sealed set "
              f"({len(rows)} files). Nothing was proven.")
        return 1
    rel, size, digest = rows[idx]
    proof = merkle_proof(rows, idx)
    out = {"file": rel, "size": size, "sha256": digest,
           "leaf": _leaf(rel, size, digest),
           "proof": [[side, h] for side, h in proof],
           "merkle_root": merkle_root(rows),
           "files_in_set": len(rows),
           "reveals": ("this file, the number of files, and its position. "
                       "No other filename, size or content.")}
    name = f"PROOF_{os.path.basename(rel).replace('.', '_')}.json"
    with open(os.path.join(HERE, name), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    print(f"  {rel}")
    print(f"  {len(proof)} sibling hashes prove it against root "
          f"{out['merkle_root'][:16]}...")
    print(f"  wrote {name} -- safe to hand to anyone; it discloses no other "
          f"file")
    return 0


def cmd_check_proof(args):
    """Check a proof someone handed you, against a root you already trust."""
    try:
        with open(args.proof, encoding="utf-8") as f:
            p = json.load(f)
    except (OSError, ValueError) as e:
        print(f"  unreadable proof: {e}")
        return 1
    root = args.root or p.get("merkle_root")
    ok = verify_merkle(p["leaf"], [(s, h) for s, h in p["proof"]], root)
    print(f"  file  {p.get('file')}")
    print(f"  root  {root}")
    print(f"  {'VALID' if ok else 'INVALID'}: the leaf "
          f"{'chains to' if ok else 'DOES NOT chain to'} that root")
    if not args.root:
        print("  NOTE: checked against the root INSIDE the proof, which "
              "proves only internal consistency. Pass --root with a root you "
              "obtained independently (SEAL_ROOT.txt, the anchor block) for "
              "this to mean anything.")
    return 0 if ok else 1


def cmd_merkle(_):
    rows = build_manifest()
    r = merkle_root(rows)
    depth = len(merkle_levels(rows)) - 1
    with open(os.path.join(HERE, "SEAL_MERKLE.txt"), "w",
              encoding="utf-8") as f:
        f.write(f"merkle_root {r}\nfiles       {len(rows)}\n"
                f"depth       {depth}\nutc         "
                f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n"
                f"# Proves membership of ONE file with ~{depth} sibling\n"
                f"# hashes, revealing nothing about the others. The flat\n"
                f"# root in SEAL_ROOT.txt is a separate, older claim and is\n"
                f"# deliberately unchanged.\n")
    print(f"  {len(rows)} files, tree depth {depth}")
    print(f"  merkle root {r}")
    print(f"  a single-file proof needs ~{depth} sibling hashes")
    print("  wrote SEAL_MERKLE.txt")
    return 0


# ------------------------------------------------------------- manifest --
def cmd_manifest(_):
    rows = build_manifest()
    root = root_hash(rows)
    with open(os.path.join(HERE, "MANIFEST.sha256"), "w", encoding="utf-8") as f:
        for rel, size, digest in rows:
            f.write(f"{digest}  {size:>10}  {rel}\n")
    with open(os.path.join(HERE, "SEAL_ROOT.txt"), "w", encoding="utf-8") as f:
        f.write(f"root  {root}\nfiles {len(rows)}\nutc   "
                f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n")
    print(f"  {len(rows)} files")
    print(f"  root {root}")
    # SAY WHICH MODE PRODUCED THIS SET (A85). A manifest built without git's
    # answer is WIDER -- it can name gitignored files, which here include the
    # portfolio, the balance exports and four node identity keys. Silently
    # producing the wider set is the exact failure this whole fix is about, and
    # it happened once during the fix itself: subprocess was not imported, the
    # helper returned None, and the walk quietly went back to 755 files.
    # TWO WRITERS, ONE FILENAME (A85b, 2026-09-10). verify_bundle.py --write
    # also writes MANIFEST.sha256, and in a DIFFERENT format: it emits a header
    # comment and `hash  path`, this emits `hash  size  path`. Whichever runs
    # last wins, and the loser's readers see every line as changed -- measured:
    # after this command, verify_bundle reported "624 in manifest, 624 changed
    # or missing", where the file it maintains itself reports 0.
    #
    # verify_bundle is the maintainer of the committed artifact: it walks what
    # GIT TRACKS. This command is the sealing tool's own view. Both are
    # legitimate; silently overwriting one with the other is not.
    print("  ! NOTE: verify_bundle.py --write also maintains MANIFEST.sha256,")
    print("    in a different format (header, no size column). You have just")
    print("    replaced it. If the committed manifest is what you wanted, run")
    print("    `python verify_bundle.py --write` to put it back.")
    if git_ignored_set() is None:
        print("  ! git could not be asked what it ignores, so this manifest is")
        print("    the WIDER set from the static exclusion list alone. Check it")
        print("    for private paths BEFORE committing -- 'could not check' is")
        print("    not 'nothing to exclude'.")
    else:
        print("  scope: git-tracked delivery only (gitignored paths excluded)")
    print("  wrote MANIFEST.sha256 and SEAL_ROOT.txt")
    print("  MANIFEST.sha256 lists your FILENAMES -- use `public` for a")
    print("  version safe to hand to someone you are not sharing names with.")
    return 0


def cmd_public(_):
    """Root hash plus hashed filenames. Proves the set and lets someone check
    a specific file they already hold, without disclosing what exists."""
    rows = build_manifest()
    root = root_hash(rows)
    with open(os.path.join(HERE, "SEAL_PUBLIC.txt"), "w", encoding="utf-8") as f:
        f.write("# Covenant seal -- public proof.\n")
        f.write("# Each line: sha256(path) then sha256(contents).\n")
        f.write("# To check a file you hold: hash its path and its bytes and\n")
        f.write("# look for the pair. You cannot go the other way -- a digest\n")
        f.write("# does not yield the file.\n")
        f.write(f"root {root}\n")
        f.write(f"utc  {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n")
        f.write(f"n    {len(rows)}\n")
        for rel, _size, digest in rows:
            f.write(f"{hashlib.sha256(rel.encode()).hexdigest()} {digest}\n")
    print(f"  wrote SEAL_PUBLIC.txt  ({len(rows)} entries)")
    print(f"  root {root}")
    print("  Safe to publish: no filenames, no sizes, no contents.")
    return 0


def cmd_verify(_):
    path = os.path.join(HERE, "MANIFEST.sha256")
    if not os.path.exists(path):
        print("  no MANIFEST.sha256 -- run `manifest` first")
        return 2
    # READ BOTH FORMATS, AND SKIP COMMENTS (2026-09-14). A85b records that two
    # tools write this filename: verify_bundle.py --write, which maintains the
    # COMMITTED artifact and emits a header comment plus `digest  path`, and
    # cmd_manifest above, which emits `digest  size  path` with no header. This
    # reader understood only the second, and only by accident: it took any line
    # splitting into three fields, so the committed manifest's first line --
    # "# covenant bundle manifest -- sha256 of every shipped file." -- reached
    # int("covenant") and the command died with a ValueError before printing
    # anything. `covenant_seal.py verify` has therefore never once run against
    # the manifest this repository actually ships. A verifier that cannot read
    # the artifact it verifies is worse than no verifier: it is a green check
    # nobody ever saw fail, because nobody ever saw it run.
    old, sizes_known = {}, True
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            p = line.split(None, 2)
            if len(p) == 3 and p[1].isdigit():
                old[p[2]] = (int(p[1]), p[0])
            elif len(p) >= 2:
                # verify_bundle's format: no size column. Size is not used to
                # decide whether a file CHANGED -- the digest is -- so this
                # compares what matters and declines to fake a root hash below.
                old[line.split(None, 1)[1].strip()] = (None, p[0])
                sizes_known = False
    if not old:
        print("  MANIFEST.sha256 has no readable entries -- refusing to report a match")
        return 2
    rows = build_manifest()
    new = {r: (s, d) for r, s, d in rows}
    changed = [k for k in old.keys() & new.keys() if old[k][1] != new[k][1]]
    added = sorted(new.keys() - old.keys())
    removed = sorted(old.keys() - new.keys())
    for k in sorted(changed):
        print(f"  CHANGED  {k}")
    for k in added:
        print(f"  ADDED    {k}")
    for k in removed:
        print(f"  REMOVED  {k}")
    if not (changed or added or removed):
        print(f"  {len(rows)} files, all match. root {root_hash(rows)}")
        return 0
    if sizes_known:
        old_rows = sorted((rel, sz, dg) for rel, (sz, dg) in old.items())
        print(f"  root was {root_hash(old_rows)}")
    else:
        print("  root was (not computable: this manifest carries no size column, "
              "so it was written by verify_bundle.py -- ask that tool for its root)")
    print(f"  root now {root_hash(rows)}")
    print(f"  {len(changed)} changed, {len(added)} added, {len(removed)} removed")
    return 1


# ------------------------------------------------------------- crypto ----
def _derive(passphrase: bytes, salt: bytes) -> bytes:
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    return Scrypt(salt=salt, length=32, n=SCRYPT_N, r=SCRYPT_R,
                  p=SCRYPT_P).derive(passphrase)


def _derive_keyfile(keybytes: bytes, salt: bytes) -> bytes:
    """Key from a file you HOLD rather than a phrase you remember.

    The key file is already high-entropy -- it is a private key -- so it does
    not need scrypt's deliberate slowness. scrypt exists to make GUESSING a
    human-chosen passphrase expensive; there is nothing to guess here. HKDF
    is the right primitive for stretching existing entropy.

    THE TRADE, STATED PLAINLY: this turns "something you know" into
    "something you have". You cannot forget it. You can lose it, and if you
    lose covenant_A.db.key you have already lost the founder identity and the
    genesis mint key, so this consolidates onto one object you were obliged to
    protect anyway rather than adding a second.

    AND THE PART THAT MATTERS MORE: if the key file lives in the same folder
    as the archive, you have locked nothing. Anyone who copies the folder gets
    both halves. Keyfile unlock is only worth doing if the key file lives
    somewhere the archive does not -- a USB stick, a different machine. The
    tool warns when it sees them side by side."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=salt,
                info=INFO).derive(keybytes)


def _key_material(mode, salt, keyfile, passphrase):
    """One place where every mode resolves to 32 bytes."""
    if mode == MODE_KEY:
        return _derive_keyfile(keyfile, salt)
    if mode == MODE_PASS:
        return _derive(passphrase, salt)
    # both: the passphrase is stretched first, then bound to the key file, so
    # neither half alone is sufficient.
    return _derive_keyfile(_derive(passphrase, salt) + keyfile, salt)


def _read_keyfile(path):
    if not os.path.exists(path):
        print(f"  key file not found: {path}")
        return None
    with open(path, "rb") as f:
        data = f.read()
    if len(data) < 32:
        print(f"  {path} is only {len(data)} bytes -- that is not a key file")
        return None
    same_dir = os.path.dirname(os.path.abspath(path)) == HERE
    if same_dir:
        print()
        print("  WARNING: the key file is in the same folder as the archive.")
        print("  Anyone who copies this folder gets the lock and the key")
        print("  together, which is the same as not locking it. Move the key")
        print("  file to a USB stick or another machine and point --keyfile")
        print("  at it there. Sealing anyway is fine for integrity, but do")
        print("  not count it as secrecy.")
        print()
    return data


MAX_TAR_MEMBERS = 100_000
MAX_TAR_BYTES = 4 * 1024**3


def _member_parts(name):
    parts = name.split("/")
    if name.startswith('/') or '..' in parts:
        raise ValueError('archive member outside destination')
    if (any(c in name for c in '\\:*?"<>|') or any(ord(c) < 32 for c in name)
            or any(not p or p.endswith((".", " ")) or PureWindowsPath(p).is_reserved()
                   for p in parts)):
        raise ValueError("unsupported archive pathname")
    return parts


def _register_member(name, spellings, members):
    parts = _member_parts(name)
    if name in members or len(members) >= MAX_TAR_MEMBERS:
        raise ValueError("duplicate member or too many members")
    members.add(name)
    parent = ""
    for part in parts:
        key = (parent, unicodedata.normalize("NFC", part).casefold())
        if spellings.setdefault(key, part) != part:
            raise ValueError("colliding archive pathnames")
        parent = os.path.join(parent, part)
    return parts


def _tar_bytes(rows):
    buf = io.BytesIO()
    spellings, members = {}, set()
    with tarfile.open(fileobj=buf, mode="w:gz", dereference=True) as tar:
        for rel, _size, _d in rows:
            path = Path(HERE).joinpath(*_register_member(rel, spellings, members))
            if path.is_symlink() or not path.is_file():
                raise ValueError("seal supports regular files only")
            tar.add(path, arcname=rel, recursive=False)
        # TAR appends two empty blocks and pads the result to a record boundary.
        record = tarfile.RECORDSIZE
        if ((tar.offset + 1024 + record - 1) // record) * record > MAX_TAR_BYTES:
            raise ValueError("seal exceeds maximum expanded archive size")
    return buf.getvalue()


def _publish_new(tree, dest):
    """Publish a complete directory; never replace a competing destination."""
    if os.name == "nt":
        os.rename(tree, dest)  # Windows rename refuses an existing target.
        return
    import ctypes
    libc = ctypes.CDLL(None, use_errno=True)
    old, new = os.fsencode(tree), os.fsencode(dest)
    if sys.platform.startswith("linux") and hasattr(libc, "renameat2"):
        rc = libc.renameat2(-100, old, -100, new, 1)  # AT_FDCWD, RENAME_NOREPLACE
    elif sys.platform == "darwin" and hasattr(libc, "renamex_np"):
        rc = libc.renamex_np(old, new, 4)  # RENAME_EXCL
    else:
        raise OSError("this platform lacks atomic no-replace directory publication")
    if rc:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err), str(dest))


def _restore_archive(plain, dest):
    dest = Path(dest)
    if os.path.lexists(dest):
        raise FileExistsError("choose a new restore directory")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as stage:
        tree = Path(stage, "tree")
        tree.mkdir(mode=0o700)
        # Bound the entire decompressed stream, including PAX headers and padding.
        with tempfile.TemporaryFile(dir=stage) as raw:
            with gzip.GzipFile(fileobj=io.BytesIO(plain)) as zipped:
                remaining = MAX_TAR_BYTES
                while chunk := zipped.read(min(65536, remaining + 1)):
                    if len(chunk) > remaining:
                        raise ValueError("expanded archive exceeds restore limit")
                    raw.write(chunk)
                    remaining -= len(chunk)
            raw.seek(0)
            spellings, members = {}, set()
            with tarfile.open(fileobj=raw, mode="r:") as tar:
                for m in tar:
                    path = tree.joinpath(*_register_member(m.name, spellings, members))
                    if m.isdir() and m.size == 0:
                        path.mkdir(parents=True, exist_ok=True)
                        continue
                    if m.type not in (tarfile.REGTYPE, tarfile.AREGTYPE) or m.sparse is not None or m.size < 0:
                        raise ValueError("restore supports only regular files and directories")
                    path.parent.mkdir(parents=True, exist_ok=True)
                    with tar.extractfile(m) as source, path.open("xb") as out:
                        while chunk := source.read(65536):
                            out.write(chunk)
                    path.chmod(0o600 | (m.mode & 0o100))
        _publish_new(tree, dest)


def cmd_encrypt(args):
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError:
        print("  needs the `cryptography` package (it is in requirements.txt):")
        print("      pip install cryptography")
        return 2

    rows = build_manifest()
    root = root_hash(rows)
    print(f"  {len(rows)} files, root {root}")

    keybytes = passphrase = None
    if args.keyfile:
        keybytes = _read_keyfile(args.keyfile)
        if keybytes is None:
            return 2
    if args.passphrase or not args.keyfile:
        print()
        print("  Your passphrase is typed here and goes nowhere else -- not to")
        print("  disk, not to a log, not to Claude. If you lose it, this")
        print("  archive is gone.")
        p1 = getpass.getpass("  passphrase: ").encode()
        p2 = getpass.getpass("  again     : ").encode()
        if p1 != p2:
            print("  they do not match. nothing written.")
            return 2
        if len(p1) < 12:
            print("  too short. 12+ characters, ideally words.")
            return 2
        passphrase = p1

    mode = (MODE_BOTH if (keybytes and passphrase)
            else MODE_KEY if keybytes else MODE_PASS)
    print(f"  unlock mode: {mode}")
    if mode == MODE_KEY:
        print(f"  the archive opens for whoever holds {args.keyfile}.")
        print("  Nothing to remember. Nothing to write down.")
        print("  covenant_A.db.key is INSIDE the archive as well as being the")
        print("  key to it -- that is fine, but it means the copies in")
        print("  _keybackup\\ and %USERPROFILE%\\.covenant-keys\\ are now")
        print("  load-bearing. Do not delete them.")

    salt = os.urandom(16)
    print("  deriving key...")
    key = _key_material(mode, salt, keybytes, passphrase)
    nonce = os.urandom(12)
    try:
        plain = _tar_bytes(rows)
    except (OSError, ValueError, tarfile.TarError) as exc:
        print(f"  cannot seal: {exc}")
        return 1
    blob = AESGCM(key).encrypt(nonce, plain, MAGIC + root.encode())

    out = os.path.join(HERE, "covenant_sealed.bin")
    with open(out, "wb") as f:
        f.write(MAGIC)
        f.write(struct.pack("<HH", len(salt), len(nonce)))
        f.write(salt)
        f.write(nonce)
        f.write(blob)
    meta = {"format": "AES-256-GCM", "kdf": mode, "n": SCRYPT_N, "r": SCRYPT_R,
            "p": SCRYPT_P, "root": root, "files": len(rows),
            "keyfile_hint": os.path.basename(args.keyfile) if args.keyfile else None,
            "plain_bytes": len(plain), "sealed_bytes": len(blob),
            "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    with open(os.path.join(HERE, "covenant_sealed.json"), "w",
              encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    # Round-trip NOW, with the key still in memory. An archive that has never
    # been opened is a guess, not a backup.
    try:
        with open(out, "rb") as f:
            data = f.read()
        ls, ln = struct.unpack("<HH", data[len(MAGIC):len(MAGIC) + 4])
        off = len(MAGIC) + 4
        s2, n2 = data[off:off + ls], data[off + ls:off + ls + ln]
        got = AESGCM(_key_material(mode, s2, keybytes, passphrase)).decrypt(
            n2, data[off + ls + ln:], MAGIC + root.encode())
        assert got == plain
        print(f"  round-trip verified: decrypts to the same {len(plain)} bytes.")
    except Exception as e:                                  # noqa: BLE001
        print(f"  ROUND-TRIP FAILED: {type(e).__name__}: {e}")
        print("  Do NOT delete anything. Tell Claude.")
        return 1

    print(f"  wrote covenant_sealed.bin  ({len(blob) / 1e6:.1f} MB)")
    print(f"  wrote covenant_sealed.json (parameters + root, no secrets)")
    print()
    print("  Your plaintext files are UNTOUCHED. That is deliberate.")
    print("  Before deleting anything, run:")
    print("      python covenant_seal.py decrypt some_scratch_folder")
    print("  and read a file out of it. Then decide.")
    return 0


def cmd_decrypt(args):
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError:
        print("  needs the `cryptography` package"); return 2
    src = os.path.join(HERE, "covenant_sealed.bin")
    if not os.path.exists(src):
        print("  no covenant_sealed.bin here"); return 2
    meta = {}
    mp = os.path.join(HERE, "covenant_sealed.json")
    if os.path.exists(mp):
        meta = json.load(open(mp, encoding="utf-8"))
    with open(src, "rb") as f:
        data = f.read()
    if not data.startswith(MAGIC):
        print("  not a covenant seal archive"); return 2
    ls, ln = struct.unpack("<HH", data[len(MAGIC):len(MAGIC) + 4])
    off = len(MAGIC) + 4
    salt, nonce = data[off:off + ls], data[off + ls:off + ls + ln]
    mode = meta.get("kdf", MODE_PASS)
    hint = meta.get("keyfile_hint")
    print(f"  unlock mode: {mode}" + (f" (key file: {hint})" if hint else ""))

    keybytes = passphrase = None
    if mode in (MODE_KEY, MODE_BOTH):
        kf = args.keyfile or hint
        if not kf:
            print("  this archive needs --keyfile PATH")
            return 2
        keybytes = _read_keyfile(kf)
        if keybytes is None:
            return 2
    if mode in (MODE_PASS, MODE_BOTH):
        passphrase = getpass.getpass("  passphrase: ").encode()
    print("  deriving key...")
    try:
        plain = AESGCM(_key_material(mode, salt, keybytes, passphrase)).decrypt(
            nonce, data[off + ls + ln:],
            MAGIC + meta.get("root", "").encode())
    except Exception:                                       # noqa: BLE001
        print("  wrong key, or the archive has been altered.")
        print("  (GCM authenticates: a modified archive fails here rather")
        print("   than decrypting to something subtly wrong.)")
        return 1
    dest = os.path.abspath(args.dest)
    try:
        _restore_archive(plain, dest)
    except (OSError, EOFError, ValueError, tarfile.TarError) as exc:
        print(f"  restore failed: {exc}")
        return 1
    print(f"  restored {len(plain)} bytes into {dest}")
    if meta.get("root"):
        print(f"  archive root was {meta['root']}")
        print("  compare with: python covenant_seal.py manifest")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("manifest")
    sub.add_parser("public")
    sub.add_parser("verify")
    sub.add_parser("merkle")
    pr = sub.add_parser("prove")
    pr.add_argument("path", help="path as it appears in MANIFEST.sha256")
    cp = sub.add_parser("check-proof")
    cp.add_argument("proof")
    cp.add_argument("--root", help="a merkle root you obtained INDEPENDENTLY "
                                   "-- without it, the check is only "
                                   "internally consistent")
    e = sub.add_parser("encrypt")
    e.add_argument("--keyfile", help="unlock by POSSESSION of this file "
                                     "instead of a passphrase")
    e.add_argument("--passphrase", action="store_true",
                   help="also require a passphrase (two factors)")
    d = sub.add_parser("decrypt")
    d.add_argument("dest", help="new directory for the complete restore; existing paths are preserved")
    d.add_argument("--keyfile", help="path to the key file, if it has moved")
    a = ap.parse_args()
    return {"manifest": cmd_manifest, "public": cmd_public,
            "verify": cmd_verify, "merkle": cmd_merkle, "prove": cmd_prove,
            "check-proof": cmd_check_proof,
            "encrypt": cmd_encrypt, "decrypt": cmd_decrypt}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
