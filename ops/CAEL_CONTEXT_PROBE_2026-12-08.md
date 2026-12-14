# Cael (qwen3.8-27b-stock) context window, measured 2026-12-08

Why: Cael's review answers stopped mid-sentence in quorum rounds (192924 #41 v3: 5,877 characters ending "...In
your"). The consult client sends no token cap, and its docstring gave the 27B's window as 6144.

Probe: covenant_tetsu_client.consult with the prompt "Reply with the word OK." followed by N repetitions of " a"
(one token each), max_tokens=4, model qwen3.8-27b-stock, hosted door.

| N | result |
|---|---|
| 3900 | answered "OK", 136 s |
| 4040 | answered, 22 s |
| 4150 | HTTP 400, refused at once |
| 4400 | HTTP 400 |
| 5000 | HTTP 400 |
| 6300 | HTTP 400 |

Reading: the window is 4096 tokens. Prompt and answer share it, so an answer ends when the two fill it, with no error.
The recorded rounds fit at about 4 characters a token: the 10,677-character packet plus 1,410 answer tokens reaches
99.6% of 4096 (cut); 7,968 + 1,869 reaches 94.3% (whole); the 16,603-character packets of 12-07 were refused (400).

Guard: covenant_tetsu_client marks such answers "window_cut": True; test_tetsu_window_cut.py drives it both ways.
Not measured: the uncensored 27B's window (Cipher); what sets 4096 on the host (its launch flags were not read).
Practical rule until then: keep a Cael packet under about 8,000 characters for a ~2,000-token answer.
