"""Sample the Covenant nodes concurrently and integrate their published activity locally."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
import json
from pathlib import Path
import sys
import time
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener

import sampler_overlay


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def reading(health, node):
    observed = health["node_id"]
    if not isinstance(observed, str) or not 0 < len(observed) <= 128 or observed != node:
        raise ValueError("unexpected node identity")
    count = health["octopus_pulses"]
    if type(count) is not int or count < 0:
        raise ValueError("invalid activity counter")
    return node, count


def sample(peer):
    address, node, url = peer
    try:
        if not url:
            raise ValueError("configure an authenticated endpoint with --secure-peer")
        opener = build_opener(ProxyHandler({}), NoRedirect())
        with opener.open(url, timeout=3) as response:
            body = response.read(65537)
        if len(body) > 65536:
            raise ValueError("oversized health response")
        return address, reading(json.loads(body), node), None
    except (HTTPException, OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
        return address, None, str(exc)


def sample_routes(peer, routes):
    address, node, url = peer
    errors = []
    if url or node is None:
        address, value, error = sample(peer)
        if value is not None:
            return address, value, None, "https" if url.startswith("https:") else "local"
        errors.append(error)
    for route in routes.get(node, []):
        try:
            health = sampler_overlay.health(route, int(address.rsplit(":", 1)[1]))
            return address, reading(health, node), None, route[0]
        except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
            errors.append(f"{route[0]}: {exc}")
    return address, None, "; ".join(errors) or "no matching private route", None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=2, help="0 to run continuously")
    parser.add_argument("--interval", type=float, default=5)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--routes", type=Path, default=Path(__file__).with_name("sampler_routes.json"))
    parser.add_argument("--skip-route", action="append", default=[], help="omit a named private route")
    parser.add_argument("--secure-peer", nargs=3, action="append", default=[],
                        metavar=("P2P_ADDRESS", "NODE_ID", "HTTPS_HEALTH_URL"),
                        help="bind a configured remote peer to its node ID and verified HTTPS endpoint")
    args = parser.parse_args()
    if args.samples < 0 or args.interval <= 0:
        parser.error("samples must be nonnegative and interval must be positive")
    sys.path.insert(0, str(args.repo.resolve()))
    from covenant_app import NODES
    from covenant_octopus import default_octopus

    config = json.loads(args.routes.read_text()) if args.routes.exists() else {"planes": {}, "nodes": {}}
    pinned = {entry["p2p"]: node for node, entry in config["nodes"].items()}

    peers = [(f"127.0.0.1:{port}", node, f"http://127.0.0.1:{port}/health")
             for node, port in NODES]
    remote = {}
    for address, node, url in args.secure_peer:
        endpoint = urlsplit(url)
        if (endpoint.scheme != "https" or not endpoint.hostname or endpoint.username is not None
                or not 0 < len(node) <= 128 or address in remote):
            parser.error("each secure peer needs a unique address, node ID and HTTPS URL")
        remote[address] = (node, url)
    peer_file = args.repo / "ops/local_peers.txt"
    entries = peer_file.read_text().strip().split(",") if peer_file.is_file() else []
    for peer in filter(str.strip, entries):
        host, port = peer.strip().rsplit(":", 1)
        if host != "127.0.0.1":  # The configured loopback peer is a P2P relay.
            address = f"{host}:{int(port) - 1}"
            node, url = remote.pop(peer.strip(), (pinned.get(peer.strip()), None))
            peers.append((address, node, url))
    if remote:
        parser.error("--secure-peer address must match a configured remote P2P address")
    brain = default_octopus()
    previous = {}
    iteration = 0
    with ThreadPoolExecutor(max_workers=min(32, len(peers))) as pool:
        while not args.samples or iteration < args.samples:
            current, changes, unavailable, paths = {}, {}, {}, {}
            routes = sampler_overlay.resolve_routes(config, args.skip_route)
            for address, value, error, path in pool.map(lambda peer: sample_routes(peer, routes), peers):
                if error:
                    unavailable[address] = error
                    continue
                node, count = value
                if node in current:
                    continue
                current[node] = count
                paths[node] = path
                last = previous.get(node)
                changes[node] = count - last if last is not None and count >= last else None
            comparable = [delta for delta in changes.values() if delta is not None]
            rates = None
            if comparable:
                # One vote per observed node per interval, independent of its traffic volume.
                strength = sum(delta > 0 for delta in comparable) / len(comparable)
                brain.arms["witness"].observe(strength)
                rates = brain.integrate()
            print(json.dumps(dict(counters=current, changes=changes, unavailable=unavailable, routes=paths,
                                  witness_rate=None if rates is None else rates.get("witness"))), flush=True)
            previous = current
            iteration += 1
            if not args.samples or iteration < args.samples:
                time.sleep(args.interval)


if __name__ == "__main__":
    main()
