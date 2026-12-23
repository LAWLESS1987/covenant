# Does our model server store what it is asked? Checked 2026-12-23, before any real record was sent

Done by a Claude session on the model machine, read-only, at our request. It asked each model one invented question with its own
random marker, then searched for the marker twice, a few minutes apart, in the server, model, router and watchdog logs, the
Ollama logs and database, and files changed since. Control: in every non-empty log, the search found text taken from that log.

| Model | Marker found on disk |
| --- | --- |
| qwen3.8-27b-uncensored | no |
| qwen3.8-27b-stock | no |
| coder-qwen2.5-7b | no |
| leg-qwen3.5-2b | no |
| tetsu-voice-qwen2.5-3b | **yes**: a recorder in front of it keeps each question and answer, by design |

**Training.** By reading the code, no training job was found that reads these logs or the recorder's store. The judge's trainer
reads its own file of verdicts. The jobs were not watched running.

**On our side** the script writes only answers, to a temporary folder outside the repository.

**Not checked:** the search index, page file, crash dumps and deleted disk space on the model machine; whether a crash
would write a question to a log; the live setting of Ollama's debug switch (the marker was not in its logs).
