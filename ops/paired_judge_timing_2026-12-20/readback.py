"""Offline read-only follow-up for the scripted reversal experiment.

The harness supplies a trusted receipt clock and independent observations.
Neither a message nor its acknowledgement can supply an observation. This
module models their separation. It does not authenticate a real provider.
"""
from dataclasses import dataclass, replace


def _tick(value):
    return type(value) is int and value >= 0


@dataclass(frozen=True)
class Target:
    scenario: str
    pair: int
    label: str
    attempt: str

    def __post_init__(self):
        if not (self.scenario in ("r1_late", "r2_late") and _tick(self.pair)
                and self.pair < 40 and self.label in ("valid", "invalid")
                and type(self.attempt) is str and self.attempt.strip()):
            raise ValueError("invalid target")


@dataclass(frozen=True)
class Reading:
    target: Target
    observed: int
    state: str  # absent, active or unavailable


@dataclass(frozen=True)
class Report:
    outcome: str
    follow_up: str


@dataclass(frozen=True)
class History:
    """Append facts with local receipt times. Keep the original deadline fixed."""
    target: Target
    requested: int
    deadline: int
    accepted: int | None = None
    readings: tuple[tuple[int, Reading], ...] = ()

    def __post_init__(self):
        if not (type(self.target) is Target and _tick(self.requested)
                and _tick(self.deadline) and self.deadline >= self.requested):
            raise ValueError("invalid request")
        if self.accepted is None:
            if self.readings:
                raise ValueError("missing acceptance")
            return
        if not _tick(self.accepted) or self.accepted < self.requested:
            raise ValueError("invalid acknowledgement time")
        last = self.accepted
        for received, reading in self.readings:
            if not (_tick(received) and received >= last and type(reading) is Reading
                    and reading.target == self.target and _tick(reading.observed)
                    and self.accepted < reading.observed <= received
                    and reading.state in ("active", "absent", "unavailable")):
                raise ValueError("unbound, stale, unordered or invalid reading")
            last = received

    def acknowledge(self, target, received):
        if target != self.target or not _tick(received) or received < self.requested:
            raise ValueError("invalid acknowledgement")
        if self.accepted is not None:
            if received < self.accepted:
                raise ValueError("backdated acknowledgement")
            return self
        return replace(self, accepted=received)

    def observe(self, reading, received):
        """The independent read channel can append evidence only."""
        if type(reading) is not Reading or not _tick(received) or not _tick(reading.observed):
            raise ValueError("invalid reading")
        if any(old == reading and received >= at for at, old in self.readings):
            return self
        return replace(self, readings=self.readings + ((received, reading),))

    def _report(self, cutoff):
        if self.accepted is None or self.accepted > cutoff:
            return Report("unknown", "check_receipt")
        seen = {r.state for at, r in self.readings if at <= cutoff and r.state != "unavailable"}
        if not seen:
            return Report("unknown", "read_state")
        if len(seen) > 1:
            return Report("conflict", "review")
        if "active" in seen:
            return Report("effect_present", "review")
        return Report("confirmed_absent", "none")

    def reports(self):
        """At close or later, return what was known at close and what is known now."""
        return self._report(self.deadline), self._report(float("inf"))
