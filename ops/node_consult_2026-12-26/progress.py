"""python progress.py CASES.json ANSWERS.jsonl: how far the asking is. A line of the answer file is an ask or the result of a
question. Counting lines gave a wrong number twice on 2026-12-26, so questions and asks are counted apart here."""
import datetime, json, sys
of = len(json.load(open(sys.argv[1], encoding='utf-8'))); rows = [json.loads(line) for line in open(sys.argv[2], encoding='utf-8')]
asks, settled = [r for r in rows if 'result' not in r], {r['id'] for r in rows if 'result' in r}
first, last = (datetime.datetime.fromisoformat(asks[i]['at']) for i in (0, -1)); minutes = max((last - first).total_seconds() / 60, .1)
print('questions settled %d of %d; asks %d (%.2f a question), of which lost %d; about %d minutes left' % (len(settled), of, len(asks),
      len(asks) / max(len(settled), 1), sum(bool(r.get('error')) for r in asks), (of - len(settled)) * minutes / max(len(settled), 1)))
