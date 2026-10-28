# autotuner: build, test and tune any single FA2 kernel file

Component of `fa-option-agent` (the main tool, one directory up): it provides the build, the FA-API evaluator
and the search engine that the agent uses. It can also be used on its own (`fa.py`) to tune the fixed list of
options in `project-fa.yaml`.

Generic per-file process for the 48 kernel files in `csrc/flash_attn/src/*.cu`
(`flash_{fwd,fwd_split,bwd}_hdim{32..256}_{fp16,bf16}_sm80.cu`). Give it a file name; it builds the file with
exactly `build.sh`'s flags, loads it into a real FA extension, checks correctness and times it **through FA's
own API** (`fwd`, `fwd_kvcache`, `bwd`), and tunes its compiler options with the bundled `tuning-agent/`.

`build.sh`, `evaluator/` and `compiler-options/` are unchanged. The features `build.sh` compiles out
(dropout, ALiBi, local attention, uneven K) stay disabled.

## Layout

```
autotuner/
├── fa.py, kernels.py, build.py, evaluate.py, workloads.json   per-file build + FA-API evaluation
├── project-fa.yaml       compiler pipeline, search space (knobs), evaluator, policy; the default project
├── tuning-agent/         search engine, knowledge base logic, reports, build shims (uses project-fa.yaml)
├── build/                per-file build cache (deletable)
└── state/                knowledge base, Optuna studies, evaluator reports, RECOMMENDATION.md files
```

`fa.py` drives `tuning-agent/agentctl` as a subprocess; `tuning-agent` calls back into `evaluate.py` for every
measurement. Neither imports the other's Python code.

## Usage

```bash
cd llvm-experiment/fa-option-agent/autotuner
./fa.py list                                                   # all 48 files, build and tuning status
./fa.py test  --file flash_bwd_hdim64_fp16_sm80.cu             # ONE file: build (cached) + validate + time
./fa.py test  --file flash_bwd_hdim64_fp16_sm80.cu --recommended   # candidate = this file's tuning recommendation
./fa.py test  --file flash_fwd_hdim64_fp16_sm80.cu --cubin x.cubin --workloads extended   # any candidate cubin
./fa.py build --file 'flash_fwd_*_bf16_sm80.cu' -j 4           # pre-build several files
./fa.py tune  --file flash_fwd_split_hdim128_bf16_sm80.cu --trials 8   # tune, then print recommendation + timing
```

`--file` takes the name with or without `.cu`, or a path; `build`, `tune` and `list` also take globs.

If the evaluator changes (new validation cases or checks), stored recommendations are marked as confirmed under an
older evaluator version; `tune` then re-confirms them automatically without new exploration (`--revalidate` forces
this).

`tune` is the one-step command: it builds the file, runs tuning-agent (milestones in the terminal, full log in
`build/<file>/tune-<time>.log`), then prints the recommended flags, the report path and a fresh timing table of the
recommended binary against the default build on the `extended` shapes. If the file already has a recommendation for
its current source, `tune` shows that result instead of searching again; `--retune` forces a new search, which
continues from everything measured before. If nothing passes the confirmation gate, it says to keep the
compiler defaults.

What `test` compares: the **baseline** is always the default build (`build.sh` flags). The **candidate** is the default
build again (a self-check, labelled as such, where the speedup column only shows timing noise), the file's
tuning recommendation (`--recommended`), or any cubin (`--cubin`, recognised as the recommendation or the default
when the hash matches). The output and the JSON report (`configs`, `recommendation`) list each side's source,
cubin hash and the flags added to the base command. The output ends with the file's current recommendation and
warns if it was validated on an older version of the source. Recommendation speedups are confirmed on the
`extended` shapes; use `--workloads extended` for a comparable number.

## How it works

```
file name ──► kernels.py  family / head dim / dtype, test shapes, stub source
          ──► build.py    clang device compile (= build.sh) → raw.bc → opt/llc/ptxas → cubin
                          host compile with the cubin embedded + stubs + flash_api.cpp → FA extension (.so)
          ──► evaluate.py baseline extension vs candidate extension, both loaded in one worker process
```

- **One real kernel file per extension.** Each `.cu` file defines exactly one FA entry point
  (`run_mha_fwd_<T,D>`, `run_mha_fwd_splitkv_dispatch<T,D>` or `run_mha_bwd_<T,D>`). The extension contains the
  tested file plus generated stubs for the other 47, so a file can be tested without building the rest.
- **Automatic coverage check.** If FA dispatches a test shape to a different file (for example, forward calls with
  little parallelism go to split-KV), the stub raises `FA_HARNESS_NOT_BUILT` and the shape is reported as
  `excluded` instead of being timed on the wrong kernel.
- **Correctness** follows FlashAttention's own test rule: max error vs an FP32 reference ≤ 2× the error of the same
  computation in plain PyTorch at fp16/bf16, + 1e-5 (+ 1e-3 for backward gradients with inputs scaled x3, as in
  `test_flash_attn_bwd_overflow`). Forward and split-KV check output and LSE; backward checks
  dq/dk/dv, using reference out/LSE as inputs, so no forward kernel is needed. Output guard regions, unchanged inputs and
  a deliberately corrupted result (which must be rejected) are checked too. 3 input distributions × causal/non-causal.
- **Kernel coverage.** One `.cu` file compiles to many kernels (template variants for causal, tile alignment,
  split/append paths, …), all built with the same flags. The evaluator lists every kernel in the candidate cubin
  (symbols marked `STO_CUDA_ENTRY`), records which ones ran during validation (`torch.profiler`), and reports
  `coverage` in the JSON. A kernel that never ran is either *not selected on this GPU* (no test ever launched its
  tile configuration; FA picks tile configurations from shared-memory size and the causal flag, both covered)
  or *missing*, which is a validation gap. tuning-agent refuses to recommend a binary with missing kernels.
  `extra_validation` in `workloads.json` adds the calls needed to reach every selectable variant: deterministic
  backward; KV-cache append, forced single split, tile-aligned shapes and 2…128 splits for split-KV.

  | File (examples) | Kernels | Ran | Not selectable on the RTX 3090 |
  |---|---|---|---|
  | `flash_fwd_hdim{32,64}_fp16` | 4 | 4 | 0 |
  | `flash_fwd_split_hdim128_bf16` | 19 | 19 | 0 |
  | `flash_bwd_hdim64_fp16` | 14 | 7 | 7 (128×128 tiles need ≥144 KB shared memory) |
- **Timing**: CUDA graph of 20 FA API calls, 11 paired rounds alternating baseline/candidate, median paired ratio,
  noise flag at MAD/median > 5%. This includes FA's own small helper kernels (for example, zero-fills in backward),
  i.e. what an FA caller sees.
- **Shapes** (`workloads.json`): forward/backward use the same `default` (6 benchmarks) and `extended` (20)
  profiles as `evaluator/`; split-KV uses decode-style shapes (`split_default` / `split_extended`).
- **Bit-identical to `build.sh`.** Compiles run from the repo root with the same relative paths. For
  `flash_fwd_hdim64_fp16_sm80` the harness reproduces `build/fwd64.raw.bc` (`7570be11…`) and `fwd64.cubin`
  (`f06f29cc…`) exactly. Header dependencies are tracked, so editing FA sources triggers a rebuild.
- **Output** uses the same JSON contract as `evaluator/evaluate.py`, so `tuning-agent` needs no code changes;
  `project-fa.yaml` connects it (state in `autotuner/state/`).

## Environment notes

- Device code uses the default toolchain, exactly like `build.sh`. The extension links against the system libstdc++ (GCC 13), which is
  newer than the Conda one. The evaluator therefore runs its worker with `LD_PRELOAD` of the system libstdc++
  (backward compatible with Torch). Only that worker process is affected.
- CUDA runtime is linked as `libcudart.so.12` by path. Conda's lib directory contains an unrelated CUDA 10 `libcudart.so`.
- `flash_bwd_kernel.h` needed the same one-word clang fix (`typename` before `Kernel_traits::TiledMmaSdP`) that
  `flash_fwd_kernel.h` already had in this checkout. Other files may need similar fixes when first built.
- One-time cost per file: about 1.5–5 min to build, mostly `opt`; the shared `flash_api.cpp` objects take about 1 min,
  once. Per candidate cubin, the extension adds about 2 s (host compile + link). Extensions are cached by cubin hash
  under `build/<file>/ext/`; delete `build/` to reclaim space.

## Files

| File | Role |
|---|---|
| `fa.py` | CLI: `list`, `build`, `test`, `tune` |
| `kernels.py` | file-name parsing, selection/globs, stub generation, shapes per family |
| `build.py` | per-file compile pipeline and extension link, with caching |
| `evaluate.py` | validation + paired timing through the FA API; evaluator JSON contract |
| `workloads.json` | test and benchmark shapes |
| `project-fa.yaml` | compiler pipeline, search space (`knobs`), evaluator command and policy for tuning-agent |
| `tuning-agent/` | the search engine: TPE + constraints, knowledge base, transfer, confirmation gate, reports, build shims (see its README) |
| `tests/test_harness.py` | no-GPU tests: all 48 names parse, stubs cover the other 47 entries, build flags = `build.sh` |

## Limits

- sm_86 only; FA features disabled as in `build.sh`; head dims exactly 32…256 (no padding path); equal Q/KV heads.
- For split-KV files, tuning-agent's held-out split counts all split shapes as held-out (its workload lookup
  only knows the forward/backward profiles), so the held-out gate is the whole extended split profile.
- Clang-built FA without `--use_fast_math` is the baseline, not the nvcc-built pip package.

## First results (3 files, RTX 3090, 2026-10-08)

`fa.py tune --file <3 files> --trials 8` (small exploration budget). Speedups are confirmed in 2 fresh processes
through FA's API on the `extended` profile; accuracy equals the baseline in every case. Reports:
`state/reports/<file>/LATEST.md`.

| File | `opt` time | Tuning time | Recommended flags | Confirmed | Worst shape |
|---|---|---|---|---|---|
| `flash_fwd_hdim64_fp16_sm80` | 39 s | 5 min | `--inlinehint-threshold=5000 --pragma-unroll-threshold=4096` + llc `--nvptx-sched4reg=true` | 1.225x | 1.09x |
| `flash_fwd_split_hdim128_bf16_sm80` | 147 s | 19 min | `--inlinehint-threshold=5000 --pragma-unroll-threshold=8192` | 1.279x | 1.17x |
| `flash_bwd_hdim64_fp16_sm80` | 246 s | 34 min | `--inlinehint-threshold=10000` + llc `--nvptx-sched4reg=true --disable-nvptx-load-store-vectorizer=true` | 1.662x | 1.18x |

- The fwd64 file was tuned from a cold start (no history) and rediscovered the recipe found earlier with the
  standalone evaluator.
- `--pragma-unroll-threshold=2048` produced wrong results for the fwd64 and split-KV hdim128 bf16 files but is correct
  for bwd64 (and for the earlier fwd32 kernel): correctness must be checked per file.
- A high `--inlinehint-threshold` is the dominant knob in all three families. Without it, the backward recipe
  drops from 1.62x to 1.04x.
