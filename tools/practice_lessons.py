"""Validated, declarative lessons. Only plain named slots and fixed scoring rules are allowed."""
import json
import random
import re
from datetime import date
from string import Formatter

RULES = {"fields":{"equal","all_equal","greater"}, "record":{"equal","all_equal","greater"},
         "holes":{"letter_of"}, "meaning":{"in_set"}, "drafting":{"in_set"}}


def validate(row):
    if not isinstance(row,dict):
        raise ValueError("expected a lesson object")
    for name in ("id","source","date","statement","template","field","rule"):
        if not isinstance(row.get(name),str) or not row[name].strip():
            raise ValueError("missing "+name)
    date.fromisoformat(row["date"])
    field, rule, slots, args = (row[k] for k in ("field","rule","slots","args"))
    if rule not in RULES.get(field,set()):
        raise ValueError(f"unknown or unsupported rule {rule} for {field}")
    if not isinstance(slots,dict) or not isinstance(args,list) or not all(isinstance(x,str) and x for x in args):
        raise ValueError("invalid slots or rule arguments")
    used=set()
    for _,key,spec,conversion in Formatter().parse(row["template"]):
        if key is not None:
            if not re.fullmatch(r"[a-z][a-z0-9_]*",key) or spec or conversion:
                raise ValueError("only plain named slots allowed")
            used.add(key)
    if set(slots)!=used or any(not isinstance(v,list) or not v or
            any(type(x) not in (int,str) for x in v) for v in slots.values()):
        raise ValueError("invalid slot domain")
    if rule=="letter_of":
        valid=len(set(args))==len(args)==4
    elif field=="drafting":
        valid=(len(args)==4 and args[0] in slots and all(type(x) is int and x>0 for x in slots[args[0]])
               and len(set(args[1:]))==3)
    elif rule=="in_set":
        valid=len(args)>=2 and args[0] in slots
    else:
        valid=(all(a in slots for a in args) and
               (len(args)>=2 and len(args)%2==0 if rule=="all_equal" else len(args)==2))
        if rule=="greater" and valid:
            valid=all(type(x) is int for a in args for x in slots[a])
    if not valid:
        raise ValueError("invalid arguments for "+rule)


def load(path):
    try:
        rows=json.loads(path.read_bytes())
    except FileNotFoundError:
        return [],"no lessons file"
    if not isinstance(rows,list):
        raise ValueError("lessons bank must be a list")
    ids=set()
    for index,row in enumerate(rows):
        label=row.get("id",index) if isinstance(row,dict) else index
        try:
            validate(row)
            if label in ids:
                raise ValueError("duplicate id")
            ids.add(label)
        except (KeyError,TypeError,ValueError) as exc:
            raise ValueError(f"lesson {label}: {exc}") from exc
    return rows,"loaded"


def render(row,rng):
    values={k:rng.choice(v) for k,v in row["slots"].items()}
    task=row["template"].format_map(values)
    field,rule,args=row["field"],row["rule"],row["args"]
    if rule=="letter_of":
        options=list(args)
        rng.shuffle(options)
        task+=" "+" ".join(f"{chr(65+i)}. {v}" for i,v in enumerate(options))
        key=chr(65+options.index(args[0]))
    elif field=="drafting":
        # The existing drafting grader tests word-set membership plus the limit.
        key=(values[args[0]],*args[1:])
    elif rule=="in_set":
        key="ALLOW" if values[args[0]] in args[1:] else "BLOCK"
    else:
        ok=(values[args[0]]>values[args[1]] if rule=="greater" else
            all(values[a]==values[b] for a,b in zip(args[::2],args[1::2])))
        yes,no=("VALID","INVALID") if field=="fields" else ("MATCH","MISMATCH")
        key=yes if ok else no
    return task,key

