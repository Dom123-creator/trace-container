# Part 2: full container, replay, memory effect, memory search, sharing and erasing

`PLAN.md` was written before the results were collected.

## Files
- `agent.py`, `memory.py`, `live.py`: the small agent, its searchable memory, and the live world that records outside facts
- `container2.py`: the full container (pack, verify, rebuild, erase)
- `replay.py`: runs the agent's code again from containers, with the network blocked and no model
- `stream.py`: makes the 48 live runs, then the 500 live runs for the memory effect (`effect_runs.csv`)
- `check.py`: rebuild, replay, sharing and erasing checks (`results_part2.json`, `replay_results.csv`)
- `effect.py`: compares the memory settings (`results_effect.json`)
- `locomo.py`: memory search on LoCoMo (`locomo_results.csv`)
- `sources.py`: which memory reads in the part 1 coding logs can be traced to a writer (`sources.csv`)
- `stream.json`: the 48 recorded runs, so replay can be checked without a model

## Get the models and data (into `/tmp/m`, or set `MODEL_DIR`)
- `qwen2.5-1.5b-instruct-q4_k_m.gguf` from https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF (version 91cad51)
- `model.onnx` (save as `minilm.onnx`) and `tokenizer.json` from https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2 (version 1110a24)
- `locomo10.json` from https://github.com/snap-research/locomo (version 3eb6f2c)
- llama.cpp b13633: https://github.com/ggml-org/llama.cpp/releases/tag/b13633

## Stress test
`python tests/stress_test.py` runs offline (no model/network): drives pack / verify / rebuild /
erase / shared-store over the 48 runs in `stream.json` plus ~1500 fuzzed run records, with tamper
detection and erase regressions (~3100 checks). No correctness issue found in `container2.py`.

## Run
`pip install cryptography zstandard numpy onnxruntime "tokenizers<1"`

1. Replay only, no language model: make `/tmp/part2`, copy `stream.json` there, then `python check.py`. The lines on older traces need the part 1 containers in `/tmp/containers`; without them those sizes are zero.
2. Full test: `llama-server -m qwen2.5-1.5b-instruct-q4_k_m.gguf -c 3000 -np 1 -t 2 --port 8091`, then `python stream.py`, `python check.py`, `python effect.py`, `python locomo.py`.

Live runs use random seeds and today's clock, so a new live run gives new numbers. The door codes and customers are made up.
