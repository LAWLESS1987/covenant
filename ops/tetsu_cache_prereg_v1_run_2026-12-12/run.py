"""Run tetsu-cache-prereg-v1 (Codex's frozen preregistration, PREREG.md + workload.json, pinned by SHA256SUMS) on
the laptop, exactly as written. Claude, 2026-12-12, on Lawrence's "Yes, run it".

Isolation: a test-owned llama-server on 127.0.0.1:8095 with its own scratch directory under this folder's runs/.
The production keeper (127.0.0.1:8081), its process, cache and data are never touched; whether it was up is logged
at every request, because if it wakes it shares the CPU.

    python run.py preflight          capability check on a tiny canary (one server, isolated state file)
    python run.py run                the 18 episodes in the registered order (refuses if preflight is absent or red)

Every attempted row is written as it happens (runs/<id>/requests.jsonl, events.jsonl, ram.jsonl, header.json);
nothing is replaced or rerun. score.py computes the registered endpoints from those rows.
"""
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = r"C:\Users\Lawre\covenant"
BIN = os.path.join(LIVE, "tools", "llama", "llama-server.exe")
MODEL = os.path.join(LIVE, "models", "qwen2.5-3b-instruct-q4_k_m.gguf")
HOST, PORT, KEEPER_PORT = "127.0.0.1", 8095, 8081
THREADS, CTX, SEED, NPREDICT = 5, 8192, 545, 24        # threads = covenant_model.server_threads() on this laptop
CACHE = {"A": 256, "B": 512, "C": 256}
REQUEST_TIMEOUT, RUN_CAP_S = 180, 3 * 3600
RAM_FLOOR, RAM_FLOOR_SAMPLES = 1 << 30, 5
RUNS = os.path.join(HERE, "runs")  # committed as runs_2026-12-12.tar.gz; `tar -xzf runs_2026-12-12.tar.gz` here to re-score
_RAM_SAFETY_TRIPPED = threading.Event()


def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(chunk), b""):
            h.update(b)
    return h.hexdigest()


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def append(path, row):
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def http(method, path, body=None, timeout=10, port=PORT):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request("http://%s:%d%s" % (HOST, port, path), data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, json.loads(r.read().decode("utf-8", "replace") or "null")


def keeper_up():
    try:
        http("GET", "/health", timeout=0.5, port=KEEPER_PORT)
        return True
    except Exception:                                            # noqa: BLE001
        return False


def port_free():
    try:
        http("GET", "/health", timeout=1)
        return False
    except Exception:                                            # noqa: BLE001
        return True


def provenance():
    llama = os.path.dirname(BIN)
    dlls = {f: sha256_file(os.path.join(llama, f)) for f in sorted(os.listdir(llama))
            if f.endswith(".dll") and (f.startswith("ggml") or f.startswith("llama") or f == "libomp.dll")}
    ver = subprocess.run([BIN, "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                         timeout=60)
    power = subprocess.run(["powercfg", "/getactivescheme"], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=30).stdout.strip()
    return {"model": MODEL, "model_sha256": sha256_file(MODEL), "model_bytes": os.path.getsize(MODEL),
            "exe": BIN, "exe_sha256": sha256_file(BIN), "version": (ver.stdout + ver.stderr).strip()[-300:],
            "dll_sha256": dlls, "power_scheme": power, "threads": THREADS, "ctx": CTX, "seed": SEED,
            "n_predict": NPREDICT, "temperature": 0, "parallel_slots": 1, "flash_attn": "not passed (runtime default)",
            "batch": "not passed (runtime defaults -b 2048 -ub 512)", "env_overrides": {k: v for k, v in os.environ.items()
                                                                                         if k.startswith(("LLAMA", "GGML", "OMP"))}}


def server_args(arm, slot_dir):
    a = [BIN, "-m", MODEL, "--host", HOST, "--port", str(PORT), "-c", str(CTX), "-np", "1", "-t", str(THREADS),
         "--cache-ram", str(CACHE[arm]), "-s", str(SEED), "--no-webui"]
    if arm == "C":
        a += ["--slot-save-path", slot_dir]
    return a


class Server:
    def __init__(self, arm, epdir, events):
        self.arm, self.epdir, self.events = arm, epdir, events
        self.slot_dir = os.path.join(epdir, "slots")
        os.makedirs(self.slot_dir, exist_ok=True)
        self.p = None
        self.launches = 0

    def start(self):
        t0 = time.monotonic()
        self.launches += 1
        log = open(os.path.join(self.epdir, "server.%d.log" % self.launches), "w", encoding="utf-8")
        self.p = subprocess.Popen(server_args(self.arm, self.slot_dir), stdout=log, stderr=subprocess.STDOUT,
                                  stdin=subprocess.DEVNULL, creationflags=0x08000000)
        while time.monotonic() - t0 < 180:
            if self.p.poll() is not None:
                raise RuntimeError("test server exited %s during startup" % self.p.returncode)
            try:
                st, body = http("GET", "/health", timeout=2)
                if st == 200 and (body or {}).get("status", "ok") == "ok":
                    break
            except Exception:                                    # noqa: BLE001
                pass
            time.sleep(0.25)
        else:
            raise RuntimeError("test server not ready within 180 s")
        ms = round((time.monotonic() - t0) * 1000, 1)
        append(self.events, {"event": "start", "launch": self.launches, "ms": ms, "pid": self.p.pid,
                             "args": server_args(self.arm, self.slot_dir)[1:]})
        return ms

    def stop(self, why):
        t0 = time.monotonic()
        if self.p and self.p.poll() is None:
            self.p.terminate()
            try:
                self.p.wait(60)
            except subprocess.TimeoutExpired:
                self.p.kill()
                self.p.wait(30)
        ms = round((time.monotonic() - t0) * 1000, 1)
        append(self.events, {"event": "stop", "why": why, "ms": ms, "returncode": self.p.returncode if self.p else None})
        return ms


class RamSampler(threading.Thread):
    def __init__(self, path, server):
        super().__init__(daemon=True)
        self.path, self.server, self.halt, self.low = path, server, threading.Event(), 0
        self.peak_wset = 0

    def run(self):
        import psutil
        while not self.halt.is_set():
            vm = psutil.virtual_memory()
            row = {"t": round(time.monotonic(), 3), "avail": vm.available, "percent": vm.percent}
            try:
                if self.server.p and self.server.p.poll() is None:
                    mi = psutil.Process(self.server.p.pid).memory_info()
                    row.update(wset=mi.rss, private=getattr(mi, "private", None), page_faults=getattr(mi, "num_page_faults", None),
                               peak_wset=getattr(mi, "peak_wset", None))
                    self.peak_wset = max(self.peak_wset, getattr(mi, "peak_wset", mi.rss) or 0)
            except Exception:                                    # noqa: BLE001
                pass
            append(self.path, row)
            self.low = self.low + 1 if vm.available < RAM_FLOOR else 0
            if self.low >= RAM_FLOOR_SAMPLES:
                _RAM_SAFETY_TRIPPED.set()
            self.halt.wait(1.0)


def chat(messages, rid):
    """One streamed chat request. Returns a row: times on the monotonic clock, output, timings as the server gave them."""
    body = {"messages": messages, "temperature": 0, "seed": SEED, "max_tokens": NPREDICT, "stream": True,
            "cache_prompt": True, "id_slot": 0, "timings_per_token": False}
    req = urllib.request.Request("http://%s:%d/v1/chat/completions" % (HOST, PORT), data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "X-Request-Id": rid}, method="POST")
    row = {"t_send": time.monotonic(), "status": None, "first_token": None, "final_byte": None, "output": "",
           "finish_reason": None, "timings": None, "usage": None, "error": None}
    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as r:
            row["status"] = r.status
            for raw in r:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if payload == "[DONE]":
                    break
                try:
                    d = json.loads(payload)
                except ValueError:
                    continue
                for ch in d.get("choices") or []:
                    piece = (ch.get("delta") or {}).get("content") or ""
                    if piece and row["first_token"] is None and piece.strip():
                        row["first_token"] = time.monotonic()
                    row["output"] += piece
                    if ch.get("finish_reason"):
                        row["finish_reason"] = ch["finish_reason"]
                if d.get("timings"):
                    row["timings"] = d["timings"]
                if d.get("usage"):
                    row["usage"] = d["usage"]
        row["final_byte"] = time.monotonic()
    except Exception as e:                                       # noqa: BLE001
        row["error"] = "%s: %s" % (type(e).__name__, str(e)[:300])
        row["final_byte"] = time.monotonic()
    return row


def slot(action, filename):
    t0 = time.monotonic()
    try:
        st, body = http("POST", "/slots/0?action=%s" % action, {"filename": filename}, timeout=120)
        return {"ok": st == 200, "status": st, "body": body, "ms": round((time.monotonic() - t0) * 1000, 1)}
    except urllib.error.HTTPError as e:
        return {"ok": False, "status": e.code, "body": e.read().decode("utf-8", "replace")[:300],
                "ms": round((time.monotonic() - t0) * 1000, 1)}
    except Exception as e:                                       # noqa: BLE001
        return {"ok": False, "status": None, "body": "%s: %s" % (type(e).__name__, str(e)[:300]),
                "ms": round((time.monotonic() - t0) * 1000, 1)}


def binding(scope, session, messages, prov, template_sha):
    """What a snapshot is bound to (PREREG: scope/session, exact serialized prefix digest, model, runtime build,
    template, context/KV settings and slot format). The prefix is the system message: the shared, cached part."""
    system = next((m["content"] for m in messages if m["role"] == "system"), "")
    return {"scope": scope, "session": session, "prefix_sha256": sha(system), "model_sha256": prov["model_sha256"],
            "exe_sha256": prov["exe_sha256"], "template_sha256": template_sha, "ctx": CTX, "np": 1,
            "slot_format": "llama-server /slots save, one slot"}


def template_digest():
    try:
        _, props = http("GET", "/props", timeout=10)
        return sha(json.dumps(props.get("chat_template", ""), ensure_ascii=False)), props.get("default_generation_settings", {}).get("n_ctx")
    except Exception:                                            # noqa: BLE001
        return None, None


def preflight():
    os.makedirs(RUNS, exist_ok=True)
    pdir = os.path.join(RUNS, "preflight")
    os.makedirs(pdir, exist_ok=True)
    events = os.path.join(pdir, "events.jsonl")
    out = {"started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "port_free": port_free(), "keeper_up": keeper_up()}
    if not out["port_free"]:
        out["verdict"] = "REFUSED: port %d already answers" % PORT
        json.dump(out, open(os.path.join(pdir, "preflight.json"), "w"), indent=1)
        print(out["verdict"])
        return 2
    prov = provenance()
    out["provenance"] = prov
    work = json.load(open(os.path.join(HERE, "workload.json"), encoding="utf-8"))
    srv = Server("C", pdir, events)
    try:
        out["startup_ms"] = srv.start()
        tsha, nctx = template_digest()
        out["template_sha256"], out["n_ctx_reported"] = tsha, nctx
        # token fit: the longest system prefix of the workload against the context
        longest = max((r["messages"] for b in work for r in b["requests"].values()), key=lambda m: sum(len(x["content"]) for x in m))
        try:
            _, tok = http("POST", "/tokenize", {"content": "\n".join(m["content"] for m in longest)}, timeout=60)
            out["longest_prompt_tokens"] = len(tok.get("tokens", []))
        except Exception as e:                                   # noqa: BLE001
            out["longest_prompt_tokens"] = None
            out["tokenize_error"] = str(e)[:200]
        canary = [{"role": "system", "content": "Canary scope. Code CANARY7."}, {"role": "user", "content": "Reply with the code."}]
        r1 = chat(canary, "preflight-canary-1")
        out["canary"] = {k: r1[k] for k in ("status", "output", "finish_reason", "timings", "error")}
        out["streamed_first_token"] = r1["first_token"] is not None
        out["timings_present"] = bool(r1["timings"])
        sv = slot("save", "canary.bin")
        out["save"] = sv
        rs = slot("restore", "canary.bin")
        out["restore"] = rs
        b_ok = binding("canary", "pf", canary, prov, tsha)
        other = [{"role": "system", "content": "A different scope. Code OTHER2."}, {"role": "user", "content": "Reply with the code."}]
        b_bad = binding("other", "pf2", other, prov, tsha)
        out["binding_mismatch_detected"] = b_ok != b_bad and b_ok["prefix_sha256"] != b_bad["prefix_sha256"]
        r2 = chat(canary, "preflight-canary-2")
        out["canary_after_restore"] = {k: r2[k] for k in ("status", "output", "timings", "error")}
        n_saved = (sv.get("body") or {}).get("n_saved") if isinstance(sv.get("body"), dict) else None
        n_restored = (rs.get("body") or {}).get("n_restored") if isinstance(rs.get("body"), dict) else None
        out["checks"] = {
            "fits_context": out.get("longest_prompt_tokens") is not None and out["longest_prompt_tokens"] + NPREDICT < CTX,
            "canary_answered": r1["status"] == 200 and not r1["error"],
            "slot_save": bool(sv["ok"] and n_saved),
            "slot_restore": bool(rs["ok"] and n_restored),
            "binding_mismatch": out["binding_mismatch_detected"],
            "timings": out["timings_present"],
        }
        out["arm_C_capable"] = out["checks"]["slot_save"] and out["checks"]["slot_restore"]
        out["verdict"] = "OK" if all(out["checks"].values()) else "RED: %s" % [k for k, v in out["checks"].items() if not v]
    except Exception as e:                                       # noqa: BLE001
        out["verdict"] = "RED: %s: %s" % (type(e).__name__, str(e)[:300])
    finally:
        srv.stop("preflight end")
    json.dump(out, open(os.path.join(pdir, "preflight.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(json.dumps({k: out.get(k) for k in ("verdict", "checks", "longest_prompt_tokens", "startup_ms", "streamed_first_token", "arm_C_capable")}, indent=1))
    return 0 if out["verdict"] == "OK" else 1


def episode(block, arm, order_pos, reqs, prov, run_t0):
    eid = "b%d-%s" % (block, arm)
    epdir = os.path.join(RUNS, eid)
    if os.path.exists(epdir):
        raise RuntimeError("episode %s already has evidence; no reruns (PREREG)" % eid)
    os.makedirs(epdir)
    events, rows, ram = (os.path.join(epdir, n) for n in ("events.jsonl", "requests.jsonl", "ram.jsonl"))
    import psutil
    header = {"episode": eid, "block": block, "arm": arm, "order_position": order_pos,
              "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "cache_ram": CACHE[arm],
              "keeper_up_at_start": keeper_up(), "avail_bytes_at_start": psutil.virtual_memory().available,
              "cpu_percent_1s_at_start": psutil.cpu_percent(interval=1.0), "provenance_ref": "runs/provenance.json"}
    json.dump(header, open(os.path.join(epdir, "header.json"), "w"), indent=1)
    srv = Server(arm, epdir, events)
    sampler = RamSampler(ram, srv)
    _RAM_SAFETY_TRIPPED.clear()
    sampler.start()
    result = {"episode": eid, "complete": False, "stop_reason": None}
    snap = None
    tsha = None

    def send(case, step, target_start=None):
        if _RAM_SAFETY_TRIPPED.is_set():
            raise RuntimeError("SAFETY STOP: available RAM under 1 GiB for 5 consecutive samples")
        if time.monotonic() - run_t0 > RUN_CAP_S:
            raise RuntimeError("SAFETY STOP: three-hour run cap")
        msgs = reqs[case]["messages"]
        rid = "%s-%s-%d" % (eid, case, step)
        k_up = keeper_up()
        r = chat(msgs, rid)
        row = {"episode": eid, "block": block, "arm": arm, "case": case, "step": step, "request_id": rid,
               "input_sha256": sha(json.dumps(msgs, ensure_ascii=False, sort_keys=True)),
               "expected": reqs[case]["expected"], "keeper_up": k_up,
               "t_target_start": target_start if target_start is not None else r["t_send"], **r}
        append(rows, row)
        if r["error"] or r["status"] != 200:
            raise RuntimeError("request %s failed: %s" % (rid, r["error"] or r["status"]))
        return row

    t_start = time.monotonic()
    try:
        append(events, {"event": "stopwatch_start", "t": t_start})
        srv.start()
        tsha, _ = template_digest()
        # 1. prime; C saves slot 0
        send("prime", 1)
        if arm == "C":
            sv = slot("save", "alpha.bin")
            snap = binding("alpha", "b%d-alpha" % block, reqs["prime"]["messages"], prov, tsha)
            append(events, {"event": "save", **sv, "binding": snap})
            if not sv["ok"]:
                raise RuntimeError("slot save failed: %s" % sv["body"])
        # 2. warm same-prefix control
        send("alpha.opening", 2)
        # 3. interrupted prefix: short, then alpha.closing (C restores first)
        send("short", 3)
        t_target = time.monotonic()
        if arm == "C":
            want = binding("alpha", "b%d-alpha" % block, reqs["alpha.closing"]["messages"], prov, tsha)
            if want == snap:
                rs = slot("restore", "alpha.bin")
                append(events, {"event": "restore", "before": "alpha.closing", **rs})
                if not rs["ok"]:
                    raise RuntimeError("slot restore failed: %s" % rs["body"])
            else:
                append(events, {"event": "binding_mismatch", "before": "alpha.closing", "restores": 0})
        send("alpha.closing", 4, target_start=t_target)
        # 4. process restart, then alpha.opening with a new request id (C restores first)
        t_target = time.monotonic()
        srv.stop("step 4 restart")
        srv.start()
        if arm == "C":
            want = binding("alpha", "b%d-alpha" % block, reqs["alpha.opening"]["messages"], prov, tsha)
            if want == snap:
                rs = slot("restore", "alpha.bin")
                append(events, {"event": "restore", "before": "alpha.opening after restart", **rs})
                if not rs["ok"]:
                    raise RuntimeError("slot restore after restart failed: %s" % rs["body"])
            else:
                append(events, {"event": "binding_mismatch", "before": "alpha.opening after restart", "restores": 0})
        send("alpha.opening", 5, target_start=t_target)
        # 5. changed scope: beta.opening on a new logical session; C must record a mismatch and restore nothing
        if arm == "C":
            want = binding("beta", "b%d-beta" % block, reqs["beta.opening"]["messages"], prov, tsha)
            mismatch = want != snap
            append(events, {"event": "binding_check", "before": "beta.opening", "mismatch": mismatch, "restores": 0})
            if not mismatch:
                raise RuntimeError("ISOLATION: the alpha snapshot's binding matched the beta session")
        send("beta.opening", 6)
        t_end = time.monotonic()
        append(events, {"event": "stopwatch_end", "t": t_end})
        result.update(complete=True, episode_ms=round((t_end - t_start) * 1000, 1))
    except Exception as e:                                       # noqa: BLE001
        result["stop_reason"] = "%s: %s" % (type(e).__name__, str(e)[:300])
        append(events, {"event": "episode_stopped", "reason": result["stop_reason"], "t": time.monotonic()})
    finally:
        t_c = time.monotonic()
        srv.stop("episode end")
        sampler.halt.set()
        sampler.join(5)
        result["cleanup_ms"] = round((time.monotonic() - t_c) * 1000, 1)
        result["peak_wset"] = sampler.peak_wset
        json.dump(result, open(os.path.join(epdir, "result.json"), "w"), indent=1)
    return result


def run():
    pf = os.path.join(RUNS, "preflight", "preflight.json")
    if not os.path.isfile(pf):
        print("REFUSED: run preflight first")
        return 2
    pfd = json.load(open(pf, encoding="utf-8"))
    if pfd.get("verdict") != "OK":
        print("REFUSED: preflight is not OK:", pfd.get("verdict"))
        return 2
    if not port_free():
        print("REFUSED: port %d already answers" % PORT)
        return 2
    prov = provenance()
    if prov["model_sha256"] != pfd["provenance"]["model_sha256"] or prov["exe_sha256"] != pfd["provenance"]["exe_sha256"]:
        print("REFUSED: model or runtime changed since preflight")
        return 2
    json.dump(prov, open(os.path.join(RUNS, "provenance.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    work = json.load(open(os.path.join(HERE, "workload.json"), encoding="utf-8"))
    run_t0 = time.monotonic()
    summary = os.path.join(RUNS, "summary.jsonl")
    for b in work:
        for pos, arm in enumerate(b["order"], 1):
            r = episode(b["block"], arm, pos, b["requests"], prov, run_t0)
            append(summary, r)
            print("block %d arm %s: %s %s" % (b["block"], arm, "complete" if r["complete"] else "STOPPED",
                                              r.get("episode_ms") or r.get("stop_reason")), flush=True)
            if r.get("stop_reason") and "three-hour run cap" in r["stop_reason"]:
                print("run cap reached; the remaining episodes are not attempted and are reported missing")
                return 1
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    sys.exit(preflight() if cmd == "preflight" else run() if cmd == "run" else (print(__doc__) or 64))
