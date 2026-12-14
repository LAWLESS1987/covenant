"""Where TETSU's consult door is, without writing its address into a tracked file (2026-12-11, A536).

The door scripts of 12-01 and 12-03 carried the door's tailnet address as a literal, and the pre-push privacy guard
refused every branch holding them (CODEX_HANDOFF_2026-12-03 item 4). The address already lives in the gitignored
ops/tetsu_doors.json, as the door named "hosted"; this reads it from there, or from COVENANT_CONSULT_DOOR when set.
On a machine with neither it raises, rather than guessing an address.
    from consult_door import url;  url() -> "http://<host>:8300/consult"
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)


class NoConsultDoor(RuntimeError):
    pass


def url(name="hosted", path=None):
    env = (os.environ.get("COVENANT_CONSULT_DOOR") or "").strip()
    if env:
        return env
    if _ROOT not in sys.path:
        sys.path.insert(0, _ROOT)
    from covenant_tetsu_client import load_doors
    doors = load_doors(path)
    base = next((d["base"] for d in doors if d.get("name") == name), None)
    if not base:
        raise NoConsultDoor("no door named %r in the door config, and COVENANT_CONSULT_DOOR is not set" % name)
    return base.rstrip("/") + "/consult"
