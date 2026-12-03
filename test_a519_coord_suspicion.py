"""SU1 -- A519: a graded suspicion per device (the phi accrual failure detector of Hayashibara et al., 2004, as Akka
and Cassandra use it), read from the coordination log beside A516's counted rule. Informational only: it writes
nothing and changes no finding.

It answers the question John6666 left open on Hugging Face topic 192925 (A516, "three observed or three
scheduled"): the report now carries BOTH -- the sweeps that tried since the last good answer (observed), and how
unlikely the silence is in wall-clock time given that device's own history of answers (phi).

Hermetic: readings are built by hand; no network, no file outside a temporary folder.
"""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import covenant_coordination as C  # noqa: E402

CAD = C.CADENCE_S


def sweep(c, devices=("laptop", "tower"), t=None):
    return {"v": C.SCHEMA, "t": c * CAD if t is None else t, "cadence": c, "observer": "laptop", "sweep": True,
            "expected": [[d, "A", "hosted"] for d in devices]}


def read(c, device, ok=True, node="A", t=None, answered_as=None):
    r = {"v": C.SCHEMA, "t": c * CAD if t is None else t, "cadence": c, "observer": "laptop",
         "device": device, "node": node, "path": "hosted"}
    if ok:
        r["summary"] = C.summarize({"node_id": answered_as or node, "chain_height": 180, "source_sha256": "8a5f3c2ea2fa",
                                    "version": "v8.40"}, spiking=False, kinds=frozenset())
    else:
        r["err"] = "timeout"
    return C._statuses(r)


def regular(n, device="tower", start=1):
    """n sweeps one cadence apart, the device answering every one."""
    out = []
    for c in range(start, start + n):
        out += [sweep(c, (device,)), read(c, device)]
    return out


class SU1(unittest.TestCase):

    def test_a_device_that_just_answered_is_not_suspect(self):
        s = C.suspicion(regular(6), 6 * CAD + 5)["tower"]
        self.assertNotEqual(s["phi"], C.UNKNOWN)
        self.assertLess(s["phi"], 1.0)
        self.assertEqual(s["since_ok_s"], 5)
        self.assertEqual(s["attempts_since_ok"], 0)

    def test_suspicion_rises_with_silence_and_crosses_the_mark_within_three_missed_cadences(self):
        log = regular(6)
        phis = [C.suspicion(log, 6 * CAD + k * CAD)["tower"]["phi"] for k in (1, 2, 3, 4)]
        self.assertEqual(phis, sorted(phis), phis)
        self.assertLess(phis[0], C.PHI_SUSPECT)            # one cadence late is not yet suspect
        self.assertGreaterEqual(phis[3], C.PHI_SUSPECT)    # four cadences silent is

    def test_a_perfectly_regular_device_slightly_late_is_not_suspect(self):
        """Sweeps exactly one cadence apart have a spread of zero. Without a floor on the spread, a reader that ran
        a minute late would make every device look dead."""
        s = C.suspicion(regular(8), 8 * CAD + int(1.2 * CAD))["tower"]
        self.assertLess(s["phi"], C.PHI_SUSPECT, s)

    def test_it_adapts_to_the_device_its_own_history(self):
        """The point of an accrual detector: a gap that is alarming for a device that always answers on time is
        ordinary for one whose answers have always been irregular."""
        steady = regular(8)
        jitter, c = [], 0
        for gap in (1, 4, 1, 6, 2, 5, 1, 7):
            c += gap
            jitter += [sweep(c, ("tower",)), read(c, "tower")]
        gap = 3 * CAD
        p_steady = C.suspicion(steady, 8 * CAD + gap)["tower"]["phi"]
        p_jitter = C.suspicion(jitter, c * CAD + gap)["tower"]["phi"]
        self.assertGreater(p_steady, p_jitter + 3, (p_steady, p_jitter))

    def test_too_little_history_is_unknown_never_zero(self):
        s = C.suspicion(regular(3), 3 * CAD + 10)["tower"]    # 3 answers, 2 intervals
        self.assertEqual(s["phi"], C.UNKNOWN)
        self.assertEqual(s["intervals"], 2)
        self.assertEqual(s["since_ok_s"], 10)

    def test_a_device_that_never_answered_is_unknown_and_its_attempts_are_counted(self):
        log = []
        for c in (1, 2, 3):
            log += [sweep(c), read(c, "laptop"), read(c, "tower", ok=False)]
        s = C.suspicion(log, 3 * CAD + 1)["tower"]
        self.assertEqual((s["phi"], s["since_ok_s"], s["attempts_since_ok"]), (C.UNKNOWN, C.UNKNOWN, 3))

    def test_attempts_count_sweeps_that_expected_the_device_not_cadences_that_passed(self):
        log = regular(5)
        log += [sweep(7, ("tower",)), read(7, "tower", ok=False)]      # cadence 6: no sweep at all
        log += [sweep(9, ("tower",)), read(9, "tower", ok=False)]      # cadence 8: no sweep at all
        log += [sweep(10, ("laptop",))]                                # tower not expected here
        s = C.suspicion(log, 10 * CAD)["tower"]
        self.assertEqual(s["attempts_since_ok"], 2)
        self.assertEqual(s["since_ok_s"], 5 * CAD)

    def test_a_wrong_node_or_failed_reading_is_not_a_heartbeat(self):
        log = regular(5)
        log += [sweep(6, ("tower",)), read(6, "tower", answered_as="E")]   # asked of A, answered as E (as first written, node="E" asked E too)
        self.assertEqual(log[-1]["identity"], "MISMATCH")
        s = C.suspicion(log, 6 * CAD + 1)["tower"]
        self.assertEqual(s["since_ok_s"], CAD + 1)
        self.assertEqual(s["attempts_since_ok"], 1)

    def test_several_good_readings_in_one_cadence_are_one_heartbeat(self):
        log = []
        for c in range(1, 6):
            log += [sweep(c, ("tower",)), read(c, "tower"), read(c, "tower", t=c * CAD + 3)]
        s = C.suspicion(log, 5 * CAD + 3)["tower"]
        self.assertEqual(s["intervals"], 4)

    def test_a_huge_silence_is_a_finite_capped_number(self):
        s = C.suspicion(regular(6), 6 * CAD + 10 ** 9)["tower"]
        self.assertEqual(s["phi"], C.PHI_CAP)

    def test_it_writes_nothing_and_changes_no_finding(self):
        log = regular(6) + [sweep(7), read(7, "laptop"), read(7, "tower", ok=False)]
        before = C.findings_at(log, 7, "laptop")
        real = C._append
        C._append = lambda *a, **k: (_ for _ in ()).throw(AssertionError("suspicion wrote"))
        try:
            C.suspicion(log, 7 * CAD + 1)
        finally:
            C._append = real
        self.assertEqual(C.findings_at(log, 7, "laptop"), before)

    def test_the_report_carries_both_views(self):
        d = tempfile.mkdtemp()
        try:
            log = os.path.join(d, "log.jsonl")
            with open(log, "w", encoding="utf-8") as fh:
                for r in regular(6):
                    fh.write(json.dumps(r) + "\n")
            peers = {"self": "laptop", "targets": [], "opted": set()}
            old = (C.LOG, C.load_peers)
            C.LOG, C.load_peers = log, (lambda path=None: peers)
            try:
                buf = io.StringIO()
                with redirect_stdout(buf):
                    C.main(["--report"])
            finally:
                C.LOG, C.load_peers = old
            out = buf.getvalue()
            self.assertIn("suspicion", out)
            self.assertRegex(out, r"tower\s+phi \S+ .*sweeps tried since 0")
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    res = unittest.main(exit=False, verbosity=1).result
    run, bad = res.testsRun, len(res.failures) + len(res.errors)
    print("SU1: %d/%d passed" % (run - bad, run))
    sys.exit(1 if bad else 0)
