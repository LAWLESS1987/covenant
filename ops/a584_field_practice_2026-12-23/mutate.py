"""A584: break each new line of the field-practice repair on a COPY and check that test_fp1_field_practice.py goes red.

    python ops/a584_field_practice_2026-12-23/mutate.py        (from the repository root; nothing in the tree is changed)
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
TOOL, NIGHTLY = "tools/field_practice.py", "covenant_nightly.py"
MUTANTS = [
    # the reading of a field line
    (TOOL, 'none(?: of (?:them|these|those|the above|the fields))?|no(?:', 'no(?:'),
    (TOOL, '|no(?: (?:field|fields|practi[cs]e|more practi[cs]e))?|', '|'),
    (TOOL, 'r"nothing|stop(', 'r"stop('),
    (TOOL, '|stop(?: practi[cs](?:e|ing))?)', ')'),
    (TOOL, '(?:[ ,]+(?:now|please|thank you|thanks|for good))*", re.I)\nMAYBE', '", re.I)\nMAYBE'),
    (TOOL, 'r"^(?:none|no|nothing|stop)\\b|', 'r"'),
    (TOOL, '(?:do not|don[\'\\u2019]t) (?:want|wish|choose)', '(?:zzz)'),
    (TOOL, '(?:do not|don[\'\\u2019]t) (?:want|wish|choose)', '(?:do not|don[\'\\u2019]t)'),
    (TOOL, 'return value.strip(" \\t.!*_`\\"\'")', 'return value.strip()'),
    (TOOL, '    if not isinstance(value, str):\n        return None\n    value = bare', '    value = bare'),
    (TOOL, 'value = bare(value).casefold()', 'value = bare(value)'),
    (TOOL, '    if NO_FIELD.fullmatch(value):\n        return "none"\n', ''),
    (TOOL, 'if NO_FIELD.fullmatch(value):', 'if NO_FIELD.match(value):'),
    (TOOL, "names[row[\"name\"].casefold()] = names[f'", "names[f'"),
    (TOOL, "= names[f'{row[\"name\"]} ({row[\"field\"]})'.casefold()] = row", "= row"),
    (TOOL, 'return field if field in FIELDS else None', 'return field'),
    # the record of an unusable answer
    (TOOL, 'field=field, verbatim=verbatim, **more))', 'field=field, **more))'),
    (TOOL, 'field=field, verbatim=verbatim, **more))', 'verbatim=verbatim, **more))'),
    (TOOL, 'field=field, verbatim=verbatim, **more))', 'field=field, verbatim=verbatim))'),
    # the saved field
    (TOOL, '        if choice:\n            return choice\n        aside', '        if choice != "none" and choice:\n            return choice\n        aside'),
    (TOOL, '        if choice:\n            return choice\n        aside', '        return choice\n        aside'),
    (TOOL, '        keep_unusable(home, learner, saved["field"], saved.get("verbatim"), asked_at=saved.get("asked_at"), set_aside_as=aside.name)\n', ''),
    (TOOL, 'asked_at=saved.get("asked_at"), set', 'set'),
    (TOOL, ', set_aside_as=aside.name)', ')'),
    (TOOL, '        current.replace(aside)\n', ''),
    (TOOL, '        current.replace(aside)\n', '        current.unlink()\n'),
    (TOOL, '        print("NOTE: the saved field is not one', '        str("NOTE: the saved field is not one'),
    (TOOL, 'home.glob("field-*.previous.json")]', '()]'),
    (TOOL, 'for row in earlier if supported(row["field"], registry)]', 'for row in earlier]'),
    (TOOL, 'return max(usable)[1] if usable else None', 'return min(usable)[1] if usable else None'),
    (TOOL, 'return max(usable)[1] if usable else None', 'return None'),
    (TOOL, '    field = saved_choice(home, registry, learner)\n    if field is None:\n        named', '    field = None\n    if field is None:\n        named'),
    (TOOL, 'for name in named if supported(name, registry)), None)', 'for name in named), None)\n        if named and field is None:\n            raise ValueError("no")'),
    (TOOL, '            print("NOTE: the field named with', '            str("NOTE: the field named with'),
    (TOOL, 'if named and field is None:', 'if named:'),
    (TOOL, '    if field is None:\n        raise ValueError("no supported practice field for this learner")\n', ''),
    (TOOL, 'r.get("chosen_practice_field", r["field"]) for r in rows', 'r["field"] for r in rows'),
    # the grammar
    (TOOL, 'last = TONIGHT_ONLY.sub("", bare(fields[-1])) if fields else ""', 'last = bare(fields[-1]) if fields else ""'),
    (TOOL, 'going_on = CONTINUE.search(rest) or TONIGHT_ONLY', 'going_on = TONIGHT_ONLY'),
    (TOOL, 'CONTINUE.search(rest) or TONIGHT_ONLY.search(rest) or re.search(', 'CONTINUE.search(rest) or re.search('),
    (TOOL, 'r"\\b(?:not|never|don\'t|won\'t)\\b[^.!?\\n]*\\bSTOP PRACTICE\\b"', 'r"zzz"'),
    (TOOL, 'clear_none = bool(NO_FIELD.fullmatch(bare(last)))', 'clear_none = False'),
    (TOOL, 'clear_none = bool(NO_FIELD.fullmatch(bare(last)))', 'clear_none = True'),
    (TOOL, 'and (not clear_none or bool(going_on))', 'and bool(going_on)'),
    (TOOL, 'and (not clear_none or bool(going_on))', 'and not clear_none'),
    (TOOL, 'and (not clear_none or bool(going_on))', ''),
    (TOOL, '    if hold and clear_none:\n', '    if False:\n'),
    (TOOL, 'if registry and supported(f, registry)), fields[-1] if fields else None)', 'if False), fields[-1] if fields else None)'),
    (TOOL, 'reversed(fields) if registry', 'fields if registry'),
    (TOOL, 'return ("pause" if hold else None), field', 'return None, field'),
    (TOOL, '"pause" if hold or (unclear and not wants_on)', '"pause" if (unclear and not wants_on)'),
    # a night
    (TOOL, 'choices = [saved_choice(path, registry, args.learner) for path in states]', 'choices = []'),
    (TOOL, '        if "none" in (*choices, args.field):\n            print(NONE_STANDS)\n            return 3 if args.default else None\n', ''),
    (TOOL, 'if "none" in (*choices, args.field):', 'if "none" in choices:'),
    (TOOL, 'if "none" in (*choices, args.field):', 'if "none" == args.field:'),
    (TOOL, 'commands(row["raw"], registry)', 'commands(row["raw"])'),
    (TOOL, 'choice = supported(field_choice, registry)\n            stopped', 'choice = field_choice\n            stopped'),
    (TOOL, 'ended = choice == "none" and not stopped ', 'ended = False '),
    (TOOL, 'ended = choice == "none" and not stopped ', 'ended = choice == "none" '),
    (TOOL, 'paused = decision == "pause" and not ended', 'paused = False'),
    (TOOL, '                if stopped or choice:\n', '                if stopped or field_choice:\n'),
    (TOOL, '                if stopped or choice:\n', '                if choice:\n'),
    (TOOL, '                elif field_choice: ', '                elif False: '),
    (TOOL, 'row["raw"], night=night, item=number)', 'row["raw"])'),
    (TOOL, 'unusable += bool(field_choice and not choice and not stopped)', 'unusable += 0'),
    (TOOL, 'unusable += bool(field_choice and not choice and not stopped)', 'unusable += bool(field_choice)'),
    (TOOL, 'control="none" if ended else decision or', 'control=decision or'),
    (TOOL, '("field" if choice else "field-unusable")', '"field"'),
    (TOOL, '        if stopped or paused or ended:\n', '        if stopped or paused:\n'),
    (TOOL, 'green=not (stopped or paused or ended) and len(rows)==20', 'green=True or len(rows)==20'),
    (TOOL, '    if stopped or ended:\n', '    if stopped:\n'),
    # the nightly
    (NIGHTLY, 'FIELD_PRACTICE_SILENT = 3 ', 'FIELD_PRACTICE_SILENT = 4 '),
    (NIGHTLY, 'FIELD_PRACTICE_SILENT = 3 ', 'FIELD_PRACTICE_SILENT = 2 '),
    (NIGHTLY, 'r["learner"] == name and (', '('),
    (NIGHTLY, ' and (r["own_score"] is not None or r["other_score"] is not None)]', ']'),
    (NIGHTLY, '    except FileNotFoundError:\n        ran = []\n', '    except FileNotFoundError:\n        return ""\n'),
    (NIGHTLY, '    except (OSError, ValueError, KeyError, TypeError):\n        return "NOT RUNNING?', '    except (OSError, ValueError, KeyError, TypeError):\n        return "" and "NOT RUNNING?'),
    (NIGHTLY, '    if not ran:\n        return "NOT RUNNING --', '    if not ran:\n        return "" and "NOT RUNNING --'),
    (NIGHTLY, 'missed = (today - max(ran)).days', 'missed = (today - min(ran)).days'),
    (NIGHTLY, '    if missed < FIELD_PRACTICE_SILENT:\n        return ""\n', ''),
    (NIGHTLY, '    return "NOT RUNNING -- %d nights', '    return "" and "NOT RUNNING -- %d nights'),
    (NIGHTLY, 'if line.startswith("NOTE: "):', 'if False:'),
    (NIGHTLY, 'if line.startswith("NOTE: "):', 'if line:'),
    (NIGHTLY, 'gap = "" if out[name] in (0, 3) else', 'gap = "" if out[name] == 0 else'),
    (NIGHTLY, 'gap = "" if out[name] in (0, 3) else', 'gap = "" if out[name] == 3 else'),
    (NIGHTLY, 'gap = "" if out[name] in (0, 3) else', 'gap = "" if out[name] in (0, 3, None) else'),
    (NIGHTLY, '            if gap:\n', '            if False:\n'),
]


def copy(where):
    where = Path(where) / "copy"
    keep = shutil.ignore_patterns("__pycache__")
    shutil.copytree(ROOT / "tools", where / "tools", ignore=keep)
    (where / "ops").mkdir()
    for path in [*ROOT.glob("covenant*.py"), ROOT / "test_fp1_field_practice.py", *(ROOT / "ops").glob("*.json")]:
        shutil.copy(path, where / path.relative_to(ROOT))
    return where


def suite(where):
    return subprocess.run([sys.executable, "test_fp1_field_practice.py"], cwd=where, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=600)


def drive(mutant):
    rel, old, new = mutant
    with tempfile.TemporaryDirectory() as tmp:
        where = copy(tmp)
        text = (where / rel).read_bytes().decode("utf-8")
        if text.count(old) != 1:
            return "NOT APPLIED (%d matches)" % text.count(old), ""
        (where / rel).write_bytes(text.replace(old, new).encode("utf-8"))
        ran = suite(where)
        reds = sorted({line.split()[1] for line in ran.stderr.splitlines() if line.startswith(("FAIL:", "ERROR:"))})
        return "red" if ran.returncode and reds else "MISSED" if not ran.returncode else "BROKEN", ", ".join(reds) or ran.stderr[-200:]


def main():
    with tempfile.TemporaryDirectory() as tmp:
        if suite(copy(tmp)).returncode:
            print("the unchanged copy is red; nothing was measured")
            return 2
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(drive, MUTANTS))
    for (rel, old, new), (word, why) in zip(MUTANTS, results):
        if word != "red":
            print("%s  %s: %r -> %r  %s" % (word, rel, old[:90], new[:60], why))
    red = sum(word == "red" for word, _ in results)
    print("%d of %d mutants red" % (red, len(MUTANTS)))
    return 0 if red == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main())
