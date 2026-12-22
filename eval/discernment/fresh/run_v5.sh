#!/bin/bash
# Practice only: V5 by Cipher on every seen case, then the comparison.
F=C:/Users/Lawre/wt-discernment/eval/discernment/fresh; export TRY_Q=v5 PYTHONIOENCODING=utf-8
python -B $F/try_question.py $F/try_v5_cipher_fresh.jsonl qwen3.8-27b-uncensored fresh || exit 1
python -B $F/try_question.py $F/try_v5_cipher_old.jsonl qwen3.8-27b-uncensored old || exit 1
python -B $F/compare.py v5 misses
