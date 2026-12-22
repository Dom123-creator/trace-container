# Trace container test

Compares storage sizes and checks exact rebuilding for 44 public agent traces. See `results.csv` (one row per trace; sizes in bytes) and `memory_reads.csv` (one row per memory-file read).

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
`python tests/stress_test.py` runs offline (no data download): ~3200 pack/rebuild round-trips over
hand cases, random JSON, and byte-corrupted logs, plus tamper detection and a dedup-key regression.

## Part 2
See `part2/README.md` for the full container, replay, memory effect, memory search, sharing and erasing tests.

## Changes
- Fixed a dedup-key collision: `Packer.part` keyed stored strings as `v` and encoded nodes as
  `'\0'+compact(v)`, so a string value equal to `'\0'`+a node's compact form shared a part slot and
  made an otherwise valid trace fail to round-trip (caught by the final hash check, never silent).
  Keys are now `('s', v)` / `('n', compact(v))`; non-colliding traces pack byte-for-byte as before.
