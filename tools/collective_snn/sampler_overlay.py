"""Read Covenant health through a selected local Tailscale daemon."""

import ipaddress
import json
import subprocess
from threading import Timer


def resolve_routes(config, excluded):
    routes = {node: [] for node in config["nodes"]}
    for plane, settings in config["planes"].items():
        if plane in excluded:
            continue
        command = ["tailscale"]
        if settings["socket"]:
            command.append("--socket=" + settings["socket"])
        try:
            raw = subprocess.check_output(command + ["status", "--json"], timeout=3,
                                          stderr=subprocess.DEVNULL)
            status = json.loads(raw)
            if (status["BackendState"] != "Running"
                    or status["CurrentTailnet"]["Name"] != settings["tailnet"]):
                continue
            by_id = {peer["ID"]: peer for peer in (status["Peer"] or {}).values()}
            for node, entry in config["nodes"].items():
                pin = entry["routes"].get(plane)
                peer = by_id.get(pin["id"]) if pin else None
                if peer and peer["HostName"] == pin["host"] and peer["TailscaleIPs"]:
                    ip = str(ipaddress.ip_address(peer["TailscaleIPs"][0]))
                    routes[node].append((plane, command, ip))
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            continue
    return routes


def health(route, port):
    plane, command, ip = route
    with subprocess.Popen(command + ["nc", ip, str(port)], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
        timer = Timer(3, proc.kill)
        timer.start()
        try:
            proc.stdin.write(f"GET /health HTTP/1.0\r\nHost: {ip}\r\nConnection: close\r\n\r\n".encode())
            proc.stdin.flush()
            raw = proc.stdout.read(81921)
        finally:
            timer.cancel()
            proc.kill()
            timer.join()
    header, separator, body = raw.partition(b"\r\n\r\n")
    if (not separator or len(header) > 16384 or len(body) > 65536 or len(raw) > 81920
            or header.split(b"\r\n", 1)[0].split()[1:2] != [b"200"]):
        raise ValueError(f"{plane} returned no usable health response")
    return json.loads(body)
