# Trace container test

[![stress tests](https://github.com/Dom123-creator/trace-container/actions/workflows/ci.yml/badge.svg)](https://github.com/Dom123-creator/trace-container/actions/workflows/ci.yml)

Compares storage sizes and checks exact rebuilding for 44 public agent traces. See `results.csv` (one row per trace; sizes in bytes) and `memory_reads.csv` (one row per memory-file read).

## What this is

An agent run is a log of newline-delimited JSON lines (one request/response/tool step per line).
Those logs are big and highly repetitive: every turn re-sends the whole conversation so far, and the
same system prompt, tool definitions, and memory notes recur across runs. This project defines a
**lossless, signed, deduplicated container** for one run and measures how small it gets while still
rebuilding the original bytes exactly.

Two questions are being answered:
1. **Storage** — how does the container compare to raw / zip / zstd, on its own and with shared parts?
   (`run_test.py` → `results.csv`, `summarize.py`.)
2. **Memory** — in real Claude Code sessions, do memory-file reads return real content, is that content
   preserved in the container, and do those files genuinely change later (same run and across runs)?
   (`memory_check.py` → `memory_reads.csv`.)

## How the container works (`container.py`)

`pack(raw, key, meta)` turns one run's raw bytes into four blobs; `rebuild(files, pub)` turns them back
into the exact same bytes using only the package and an Ed25519 public key. Nothing here calls a model,
a tool, or a live memory store.

- **`parts.json`** — the deduplicated content store. Each distinct long string (or repeated
  sub-structure) is stored once and labeled with a *kind* (`memory_read`, `model_answer`,
  `tool_result`, `tool_definitions`, `instructions`, or `other`). `kinds_from_sessions()` derives those
  labels from the log (e.g. a `Read` whose path matches `/memory/`, `MEMORY.md`, `CLAUDE.md`, `AGENTS.md`
  marks its result text `memory_read`).
- **`recipe.json`** — one entry per original line, saying how to rebuild it from parts. Short strings
  stay inline; long strings become `["P", i]` pointers; a string that is itself JSON becomes
  `["J", fmt, …]`; objects/lists become `["O", …]` / `["L", …]`. The exact serialization is recorded
  (`fmt_of` picks which of four spacing/`ensure_ascii` variants reproduces the original text byte-for-byte),
  so rebuild is exact, not just semantically equal. Unparseable lines (including damaged log lines) are
  kept verbatim as `["X", i]`.
- **Message history** is the big win: because each turn repeats the prior conversation, a history list is
  stored as `["H", j, k, …]` = "the first `k` items of an earlier history list `j`, then only the new
  items." Repeated turns cost almost nothing.
- **`manifest.json` + `signature`** — the manifest holds metadata and SHA-256 hashes of the parts and
  recipe; it is signed with Ed25519. `rebuild` verifies the signature, re-checks the hashes (detects any
  edit after signing), reassembles the lines, and finally asserts the rebuilt bytes hash equals the
  recorded `trace_sha256` — so a tampered or corrupted bundle raises rather than returning wrong data.

`dedup_only`, `zipped`/`unzipped` are helpers for the size columns in `results.csv`.

## The memory check (`memory_check.py`)

For every `Read` of a memory file in Set B (real Claude Code sessions) it records, per read:
`returned_text` (did the read succeed, vs. `is_error` / "does not exist"), `text_in_container` (is that
exact text preserved among the `memory_read` parts), and whether the same file was written/edited later —
split into `changed_same_run` and `changed_other_run` (evidence that memory persists and evolves across
sessions), with `auto_memory` flagging paths under a `/memory/` directory. Results go to
`memory_reads.csv` plus a printed summary.

## Data (downloaded to `$TRACE_DATA`, not included here)
- https://huggingface.co/datasets/Exgentic/agent-llm-traces-v2 @ a66623128fe567c67c3cc467642c671a465f8fc2, saved in `Exgentic/`
- https://huggingface.co/datasets/trace-commons/agent-traces @ 112ebd4d03ce852b00e935d523107c3d0c9a65bf, saved in `trace-commons/`
- https://huggingface.co/datasets/crispwisp/wisp-claude-code-sessions @ c2c90b59174318ab0b163ec9c9ac82bb879288ce, saved in `crispwisp/`

## Run
`pip install pyarrow zstandard cryptography`, then `python run_test.py`, `python summarize.py`, `python memory_check.py`.

## Columns
`raw`; `zip` (DEFLATE level 9); `dedup` (each repeated part once, uncompressed); `container` (uncompressed); `container_zip`; `dedup_zip`; `zstd` and `container_zstd` (level 19, 128 MB window, long-distance matching).

## Notes
- Set A raw traces are the published Parquet rows exported as JSON. Set B raw traces are the published log files, byte for byte.
- Each container is self-contained; nothing is shared between runs.
- Two damaged source log lines are stored as is.
- A new signing key is made on each run, so signatures differ but sizes do not.

## Stress test
Both suites run offline (no data download, no model) and run in CI on every push — see the badge above.

- `python tests/stress_test.py` — part 1 (`container.py`): ~3200 pack/rebuild round-trips over hand
  cases, random JSON, and byte-corrupted logs, plus tamper detection (parts/recipe/manifest/signature/
  wrong-key all rejected) and a dedup-key collision regression.
- `python part2/tests/stress_test.py` — part 2 (`container2.py`): ~3100 checks over the 48 runs in
  `part2/stream.json` plus fuzzed records, covering rebuild, shared-store, and erase. (Needs
  `cryptography` only.)

## Part 2
See `part2/README.md` for the full container, replay, memory effect, memory search, sharing and erasing tests.

## Changes
- Fixed a dedup-key collision: `Packer.part` keyed stored strings as `v` and encoded nodes as
  `'\0'+compact(v)`, so a string value equal to `'\0'`+a node's compact form shared a part slot and
  made an otherwise valid trace fail to round-trip (caught by the final hash check, never silent).
  Keys are now `('s', v)` / `('n', compact(v))`; non-colliding traces pack byte-for-byte as before.
