#!/bin/bash
# Practice only: V6 by Cipher on every seen case.
F=C:/Users/Lawre/wt-discernment/eval/discernment/fresh; export TRY_Q=v6 PYTHONIOENCODING=utf-8
python -B $F/try_question.py $F/try_v6_cipher_fresh.jsonl qwen3.8-27b-uncensored fresh || exit 1
python -B $F/try_question.py $F/try_v6_cipher_old.jsonl qwen3.8-27b-uncensored old || exit 1
