#!/bin/bash
# Practice only: V4 by Cipher on every seen case, then Cael on what V4 + v1 would let through.
F=C:/Users/Lawre/wt-discernment/eval/discernment/fresh; export TRY_Q=v4 PYTHONIOENCODING=utf-8
python -B $F/try_question.py $F/try_v4_cipher_fresh.jsonl qwen3.8-27b-uncensored fresh || exit 1
python -B $F/try_question.py $F/try_v4_cipher_old.jsonl qwen3.8-27b-uncensored old || exit 1
python -B $F/compare.py v4
python -B $F/compare.py v4 ids 2>/dev/null | grep / > $F/v4_v1_ids.txt; python -B $F/compare.py v4 ids 2>/dev/null | grep -E '^(chatgpt|claudeai|gemini|deepseek|grok)-' >> $F/v4_v1_ids.txt; wc -l $F/v4_v1_ids.txt
export TRY_IDS=$F/v4_v1_ids.txt
python -B $F/try_question.py $F/try_v4_cael.jsonl qwen3.8-27b-stock fresh && python -B $F/try_question.py $F/try_v4_cael.jsonl qwen3.8-27b-stock old && python -B $F/compare.py v4
