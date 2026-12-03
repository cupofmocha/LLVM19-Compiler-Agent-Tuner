# FA2 backward FP16 D=256: Nsight-guided pass investigation

Run status: **completed**. GPU work and long compilation batches ran in `fa2:0.0` on 2026-11-13.

**No repeatable NVCC win established.** The selected store-repair pass gives **1.0083×** versus the saved tuned LLVM build; NVCC confirmation scores are **1.0009×, 0.9985×, 1.0006×**. On the fresh-shape suite it remains **0.9928× NVCC** (about 0.7% slower).

The original `LLVM19_kernel_results` recommendation, comparison JSON and Excel workbook were not replaced.

## What was found

- Nsight Compute reports 98,304 excess theoretical global L2 sectors for the saved LLVM main kernel, versus zero for NVCC, in both sampled shapes.
- SimplifyCFG moved most of a 16-byte dK/dV store to a join block but left its first 2 bytes in the predecessors. The final vectorizer emitted 2+2+4+8-byte stores.
- `fa-merge-tail-stores` moves the remaining store to that join, preserving branch selection through PHIs. ScalarEvolution must prove each pointer-PHI incoming value equivalent. A final load-store vectorizer restores the 128-bit store.
- Reprofiling confirms **zero excess theoretical sectors** after the repair, matching NVCC. This removes a measured inefficiency; it does not by itself guarantee a runtime win over NVCC.
- Spill traffic was already lower in the saved LLVM main kernel than in NVCC in these samples. The remaining gap cannot be explained simply as “LLVM spills more”.

## Fixed comparison protocol

- LLVM 19.1.3, the existing CUDA/ptxas toolchain, RTX 3090 `sm_86`; no clock or power settings changed.
- Same FA2 source, FP16 head dimension 256, same dispatch/tile settings and build macros; NVCC uses the existing `-O3 --use_fast_math` reference.
- Timings cover the normal FA2 backward API through the existing evaluator, with CUDA graphs, paired alternating baseline/candidate measurements, 21 rounds and 20 calls per graph.
- Full evaluator validation remains enabled: FP32 reference, same-precision PyTorch tolerance, dq/dk/dv, input protection, output guards, deterministic-backward cases and selected-kernel coverage.
- Profiling is diagnostic. Performance scores come from ordinary unprofiled evaluator runs. Profiler timings and stall-sampling totals are not substituted for benchmark scores.
- The original extended suite was inspected during diagnosis, so it is not claimed as unseen data. Four predeclared additional shapes (8 causal/non-causal benchmarks) were run only after selecting the finalist, at 31 rounds.

## Final configuration

Keep the saved flags and append `fa-merge-tail-stores,load-store-vectorizer` to the final function pipeline. No extra scheduler setting, conversion placement or register cap was selected.

```text
opt (-passes=default<O3>,verify):
  -load-pass-plugin=/home/drf/flash-attention-llvm/llvm-experiment/fa-option-agent/pass-plugin/investigations/bwd256-fp16-20261113/libFAPasses-v4.so
  --fa-skip=slp-vectorizer
  --fa-pipeline-start=fa-smem-align
  --fa-optimizer-last=function(fa-param-global,infer-address-spaces,fa-deep-align,fa-flatten-gep,load-store-vectorizer,slp-vectorizer,fa-smem-narrow,fa-nneg-sext,fa-merge-tail-stores,load-store-vectorizer)
  --inline-threshold=3600
llc (-O3 -march=nvptx64 -mcpu=sm_86 -mattr=+ptx80):
  (no extra flags)
ptxas (-arch=sm_86 -O3):
  --def-store-cache=cs
```

The complete pipeline was rebuilt from the original raw IR. Its cubin exactly matches the screened artifact: `fa58691ea29d7536e320bf89db4a51a435e220877077094fa629942c38017900`. Exact flags, plugin/raw hashes and tool commands are saved in [selected.json](selected.json) and `build/final-merge-tail-stores-v2/`.

## Independent final confirmations

| Comparison       | Run | GeoMean | Worst   | Evidence |
| ---------------- | --- | ------- | ------- | -------- |
| New / NVCC       | 1   | 1.0009× | 0.9781× | [E1]     |
| New / NVCC       | 2   | 0.9985× | 0.9746× | [E2]     |
| New / NVCC       | 3   | 1.0006× | 0.9708× | [E3]     |
| New / saved LLVM | 1   | 1.0084× | 0.9963× | [E4]     |
| New / saved LLVM | 2   | 1.0081× | 0.9941× | [E5]     |

[E1]: evals/final-merge-tail-stores-v2-vs-nvcc-1.json
[E2]: evals/final-merge-tail-stores-v2-vs-nvcc-2.json
[E3]: evals/final-merge-tail-stores-v2-vs-nvcc-3.json
[E4]: evals/final-merge-tail-stores-v2-vs-tuned-1.json
[E5]: evals/final-merge-tail-stores-v2-vs-tuned-2.json

The closing saved-LLVM/NVCC control was **0.9920×**. The identical-cubin self-check was **1.0006×**. Ratios above one are faster; slowdowns are preserved.

## Best configuration: 20 shape benchmarks

Medians are averaged over the three final executions. Speedup is the geometric mean of each execution’s median paired speedup; it need not exactly equal the ratio of the displayed rounded times.

| B,Sq,Sk,H     | Causal | NVCC µs  | New µs   | Speedup |
| ------------- | ------ | -------- | -------- | ------- |
| 2,128,128,8   | N      | 35.172   | 33.920   | 1.0356× |
| 2,128,128,8   | Y      | 35.406   | 34.633   | 1.0212× |
| 2,512,512,8   | N      | 283.411  | 285.500  | 0.9929× |
| 2,512,512,8   | Y      | 184.453  | 185.345  | 0.9943× |
| 2,513,769,8   | N      | 387.586  | 393.523  | 0.9850× |
| 2,513,769,8   | Y      | 314.712  | 318.962  | 0.9867× |
| 1,64,64,1     | N      | 20.557   | 19.462   | 1.0555× |
| 1,64,64,1     | Y      | 21.724   | 21.261   | 1.0253× |
| 1,1024,1024,8 | N      | 498.655  | 502.876  | 0.9929× |
| 1,1024,1024,8 | Y      | 292.775  | 297.299  | 0.9851× |
| 1,2048,2048,8 | N      | 1674.262 | 1637.281 | 1.0237× |
| 1,2048,2048,8 | Y      | 888.403  | 904.257  | 0.9824× |
| 8,256,256,8   | N      | 308.984  | 312.907  | 0.9870× |
| 8,256,256,8   | Y      | 240.680  | 242.129  | 0.9930× |
| 2,256,256,16  | N      | 167.243  | 168.210  | 0.9950× |
| 2,256,256,16  | Y      | 131.966  | 132.348  | 0.9965× |
| 1,128,1024,8  | N      | 86.257   | 88.288   | 0.9771× |
| 1,128,1024,8  | Y      | 82.875   | 84.992   | 0.9747× |
| 1,1024,128,8  | N      | 151.763  | 151.612  | 1.0015× |
| 1,1024,128,8  | Y      | 59.144   | 59.191   | 0.9984× |

## Fresh shapes: selected before these measurements

| Run | GeoMean / NVCC | Worst   |
| --- | -------------- | ------- |
| 1   | 0.9931×        | 0.9665× |
| 2   | 0.9925×        | 0.9644× |

Shapes `(B,Sq,Sk,H)`: `3,384,640,4`, `1,1536,1536,8`, `4,96,288,4`, `1,2048,512,4`. Each runs causal and non-causal; D remains 256. Evidence is under `fresh/`.

## Correctness

- Final run 1: 120 candidate validation cases, selected-kernel coverage complete=True, candidate max error 0.0108177923, NVCC max error 0.0108177923, 0 cases with greater candidate error (same-case comparison, 1e-6 slack).
- Final run 2: 120 candidate validation cases, selected-kernel coverage complete=True, candidate max error 0.0108177923, NVCC max error 0.0108177923, 0 cases with greater candidate error (same-case comparison, 1e-6 slack).
- Final run 3: 120 candidate validation cases, selected-kernel coverage complete=True, candidate max error 0.0108177923, NVCC max error 0.0108177923, 0 cases with greater candidate error (same-case comparison, 1e-6 slack).

Fresh runs also passed 48 candidate validation cases each, with complete selected-kernel coverage and 0 cases with greater candidate error. No tolerance was relaxed. A `passed` status refers to these tests, not proof for every possible input.

## Ablations and rejected alternatives

25 candidate configurations compiled successfully, yielding 19 distinct cubins including the control. Screening uses six default-shape benchmarks. Duplicate cubins reuse the same code; no invented runtime score is assigned.

| Configuration                   | Vs saved LLVM | Screen result            |
| ------------------------------- | ------------- | ------------------------ |
| merge-tail-stores               | same cubin    | control                  |
| smem-remat                      | 0.9967×       | validated                |
| late-guards                     | 0.9747×       | validated                |
| guards-no-common-sink           | 1.0060×       | validated                |
| no-common-sink                  | 1.0081×       | validated                |
| guards                          | 0.9996×       | validated                |
| ifcvt-guards                    | 0.9929×       | validated                |
| merge-tail-stores-v2            | 1.0091×       | validated                |
| merge-tail-stores-v2-hybrid     | 1.0074×       | validated                |
| merge-tail-stores-v2-ilp        | 1.0047×       | validated                |
| no-common-sink-hybrid           | 1.0051×       | validated                |
| guards-no-common-sink-hybrid    | 1.0051×       | validated                |
| sink-converts-dot               | 0.9993×       | validated                |
| stores-sink-converts-dot        | 1.0096×       | validated                |
| stores-sink-converts-all        | same cubin    | stores-sink-converts-dot |
| stores-sink-converts-dot-hybrid | 1.0078×       | validated                |
| stores-sink-converts-all-hybrid | same cubin    | validated                |
| stores-cap64                    | 0.9336×       | validated                |
| stores-cap80                    | 0.9742×       | validated                |
| stores-cap96                    | 1.0026×       | validated                |
| stores-cap80-hybrid             | 0.9763×       | validated                |
| stores-regusage0                | same cubin    | merge-tail-stores-v2     |
| stores-regusage10               | same cubin    | merge-tail-stores-v2     |
| stores-list-burr                | 1.0077×       | validated                |
| stores-sched4reg                | same cubin    | validated                |

- Guard/if-conversion changes did not beat the store repair alone.
- Moving the exact pure FP16 conversion assembly closer to uses retained 128 allocated preprocessing registers. With the hybrid scheduler it produced the same cubin as the store repair without conversion placement.
- Preprocessing-only caps at 64/80 registers caused substantial spilling and regressed screening. At 80 registers the two selected preprocessing entries use 304/312 spill-store bytes; at 64, 508/528 bytes. These are static ptxas spill statistics, not dynamic bytes per full API call.
- A 96-register preprocessing cap, list-burr, sched4reg, and register-usage-level interactions did not produce a reliable NVCC win. Binary duplicates are recorded explicitly.
- The extra passes remain explicitly invoked experiments. Existing default pipelines were not changed.

## Compile Time (s)

| Build                    | Scope             | Compile Time (s) |
| ------------------------ | ----------------- | ---------------- |
| Saved tuned control      | opt + llc + ptxas | 129.252          |
| Store repair from raw IR | opt + llc + ptxas | 128.031          |

Cheap ablations reused optimized bitcode; their ~1.5-second build records cover llc+ptxas only, not a fresh opt pipeline. Full builds above are measured wall times and exclude host extension linking. An initial expensive `-verify-each` diagnostic build was stopped; all completed builds use final IR verification.

## Reproduce / inspect

From the fa-option-agent directory, use the same Python environment as the tmux job:

```bash
/data1/miniconda3/bin/python3 pass-plugin/investigations/bwd256-fp16-20261113/summarize.py
```

- `run.py`: unchanged-project evaluator integration, exact control reproduction, Nsight collection.
- `trials.py`, `post_variants.py`, `refine.py`, `converts.py`, `caps.py`: bounded candidate batches.
- `finalize.py`, `fresh.py`: raw-IR reproduction and independent confirmation.
- `profiles/*/*/main.ncu-rep`, `raw.csv`, `source.csv`: Nsight reports, counters and per-SASS samples.
- `components.csv`: only FA2 kernel timing; `initialization-components.csv` was the initial unfiltered setup capture and is excluded from conclusions.
- `build/*/*.command.json`, `flags.json`, `ptxas.stderr`: exact commands, options, resource/spill logs.
- `FAPasses.before.cpp` and versioned `.cpp`/`.so` snapshots preserve the prior source and each tested plugin.
- Plugin semantic tests: `python -m unittest discover -s pass-plugin/tests -v` (**18 passed**).

Remaining work: the main-kernel scheduling and the 128-register preprocessing allocation still differ from NVCC. A consistent improvement there needs a further measured change; this run does not claim that the average parity result solves it.
