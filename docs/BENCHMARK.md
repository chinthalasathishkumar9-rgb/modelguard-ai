# ModelGuard AI — Benchmark

Reproduce: `PYTHONPATH=src python3 examples/benchmark.py`
(raw output of the run below: `examples/output/benchmark.json`)

## Methodology

14 labelled synthetic packages are generated on the fly
(`examples/benchmark.py`): 6 clean variants of a SafeTensors toy model
(harmless metadata changes) and 8 suspicious variants, each with one
planted issue. A package counts as *detected* when its verdict is REVIEW
or BLOCK. File-scan only (no behavioural engines) — behavioural engines
are validated separately by unit tests with clean vs backdoored /
memorizing toy models.

## Results (run in this repo, Python 3.12, CPU)

| Package | Label | Verdict | Score | Planted issue |
|---|---|---|---|---|
| clean-0…5 | clean | PASS_WITH_CAVEATS | 0 | none |
| susp-pickle-exec | suspicious | BLOCK | 80 | pickle RCE pattern (`os.system` global + REDUCE) |
| susp-remote-code | suspicious | BLOCK | 80 | `trust_remote_code: true` |
| susp-script | suspicious | REVIEW | 25 | install script |
| susp-executable | suspicious | BLOCK | 80 | embedded ELF binary |
| susp-disguised | suspicious | BLOCK | 80 | pickle renamed `.safetensors` |
| susp-dep-url | suspicious | REVIEW | 25 | URL dependency |
| susp-python-code | suspicious | REVIEW | 25 | `setup.py` in package |
| susp-mismatch | suspicious | BLOCK | 80 | PE magic bytes in `.json` |

- **Detection rate: 100%** (8/8 suspicious flagged)
- **False-alarm rate: 0%** (0/6 clean flagged)
- **Mean scan time: ~0.0012 s** per (tiny synthetic) package

Demo end-to-end (all engines): clean package **0/100 PASS_WITH_CAVEATS**;
suspicious package **100/100 BLOCK** with 11 confirmed + 3 suspicious
findings across serialization, code, dependency, backdoor and leakage
categories (`examples/output/*-report.json`).

## Honest limitations

- These are **synthetic fixtures planted to match the rules** — the
  numbers validate the scanner's plumbing and rule coverage, *not*
  real-world detection performance against adaptive attackers.
- Real evaluation needs a corpus of real clean models (e.g. popular
  Hugging Face SafeTensors repos) and real malicious samples handled in
  a sandbox, plus backdoored checkpoints with known triggers.
- Trigger testing only covers the candidate triggers in
  `backdoor.default_triggers()`; unknown triggers will be missed.
- Leakage probes use synthetic records; they demonstrate the method, not
  a real model's memorisation of its actual training data.
- Scan time scales with package size (hashing dominates); the figure
  above is for kilobyte-sized fixtures.

## Next benchmarking steps
1. Scan 20–50 public clean model repos; measure false alarms per rule.
2. Add obfuscated pickle variants (STACK_GLOBAL, memo tricks, protocol 0).
3. Train a small genuinely-backdoored classifier and measure ASR curves.
4. Publish per-rule precision/recall with each release.
