# tuning-agent: non-intrusive compiler-option tuning for a custom GPU compiler

The search-and-decision engine of `fa-option-agent` (via its `autotuner/` component). Given one kernel version (input IR + toolchain), it explores
compiler options, rejects anything incorrect, confirms gains on held-out shapes, and writes a minimal, explained
recommendation (`RECOMMENDATION.md`). Everything compiler- and project-specific lives in one declarative project
file, `../project-fa.yaml` (the default). The LLVM `opt → llc → ptxas` pipeline stands in for "a custom GPU
compiler"; NVIDIA CompileIQ, by contrast, only drives nvcc/ptxas.

Normally you use it through `fa-option-agent/optagent run` or `autotuner/fa.py tune`; `agentctl` gives direct access (status, reports, daemon,
accept/reject, shims).

## Design principles and how they are implemented

| Principle | Mechanism |
|---|---|
| **No source or build-logic changes** | Tool shims (`agentctl install-shims` → `shims/opt`, `llc`, `ptxas`) replace the real tools via `PATH` or the build's tool-directory variable. They work at the compiler-invocation level, so any build system can use them. |
| **Builds never get slower or wrong silently** | Shims add flags only when *(stage, input content hash, command signature, toolchain fingerprint)* exactly match a validated recommendation, then check that the output is **bit-identical** to the validated binary. Any mismatch marks the recommendation stale. Any internal error falls back to the original command. `TUNING_AGENT=off` bypasses everything. |
| **Human stays in control** | Default `apply_mode: recommend`: a validated config is offered with a one-line hint at build time plus a report; `agentctl accept/reject` toggles it. `auto` mode exists for CI. |
| **Correctness is a hard constraint** | Wrong results and compiler failures never count as fast. Optuna's TPE receives them as *constraint violations* and learns to avoid that region. If the evaluator reports kernel coverage, a binary with any unvalidated kernel cannot be recommended. |
| **Evidence, not one lucky timing** | Search on the `default` workloads, confirm in fresh evaluator processes with more rounds on `extended` workloads (most of them never seen during search), and compare max output/LSE error against the baseline binary measured in the same process. |
| **Minimal and explainable** | Greedy ablation drops flags whose removal costs less than 0.5%, then reports the contribution of each kept flag; among confirmed candidates within 0.5%, the one with fewer flags wins. |
| **Background and cheap** | Tuning runs only when the GPU has no compute processes, serializes GPU use with a lock, compiles in parallel, and uses a content-addressed **stage cache** (`opt` dominates compile time, so backend-only variants cost seconds). |
| **Continuous** | A source edit produces new IR, hence a new fingerprint; the previous recommendation is tried first. Toolchain or evaluator changes mark recommendations stale; re-tuning re-confirms the current recommendation and the best earlier configs first. |

## Architecture

```
 developer build (unchanged)                 background agent (daemon / cron / CI / fa.py tune)
 ─────────────────────────────               ───────────────────────────────────────────────────────
 opt   ─► shims/opt   ─┐  observe/queue      queue ─► Tuner
 llc   ─► shims/llc   ─┼─────────────► KB ◄─────────  1 prepare   default build + same-binary self-check
 ptxas ─► shims/ptxas ─┘ ◄── apply ─── (SQLite      2 priors    adopt matching history; warm-start from current/
          (exact-match flags,          + CAS)                    previous recommendations, history, similar kernels
           verify output hash)          ▲            3 search    Optuna TPE over expensive-stage knobs
                                        │                        (miscompile/compile error = constraint)
 agentctl status | show | accept ───────┘            4 refine    grid over cheap-stage knobs for finalists
                                                     5 simplify  ablation → minimal flag set + contributions
                                                     6 confirm   fresh processes, held-out shapes, accuracy +
                                                                 kernel-coverage gate
                                                     7 recommend RECOMMENDATION.md + exact stage rules for shims
```

What "learning" means here, concretely:

1. **Within one kernel version**: TPE (multivariate, constant-liar for parallel workers) models the response
   surface and, through `constraints_func`, the infeasible regions.
2. **Across runs**: every measurement is kept in the knowledge base (`../state/knowledge.sqlite3`). Re-running
   starts from the full history (the per-version Optuna study is persistent and seeded from the KB).
3. **From earlier manual experiments**: `agentctl import-history` reads `compiler-options/runs/*/summary.json`;
   `history_kernels` in the project file maps their kernel names (`fwd64-fp16`, `fwd32-fp16`) to the FA file
   names with bit-identical IR. Matching measurements become search priors, never evidence.
4. **Across kernels**: each kernel gets a feature vector (PTX opcode histogram of its default build). New
   kernels first try the configurations that won on the most similar tuned kernels.
5. **Across versions**: the previous recommendation for a kernel is the first thing tried after a source change.

## Usage

```bash
cd llvm-experiment/fa-option-agent/autotuner
./fa.py tune --file flash_fwd_hdim128_bf16_sm80.cu      # usual entry point (build + tune + report + timing)
tuning-agent/agentctl status                             # all kernel versions and recommendations
tuning-agent/agentctl show flash_bwd_hdim64_fp16_sm80     # print RECOMMENDATION.md
tuning-agent/agentctl report                             # regenerate reports from saved results (no GPU)
tuning-agent/agentctl daemon                             # tune queued kernel versions whenever the GPU is idle
tuning-agent/agentctl accept|reject <kernel>             # apply/withdraw a recommendation in shimmed builds
tuning-agent/agentctl doctor                             # toolchain, evaluator, GPU checks
```

`agentctl` uses `../project-fa.yaml` unless `--project` or `$TUNING_AGENT_PROJECT` names another project file.

Transparent build integration: `agentctl install-shims` writes `shims/{opt,llc,ptxas}`. A build routed through
them (`PATH=…/shims:$PATH`, or its tool-directory variable) gets recommended flags only for inputs that match a
validated kernel version exactly. `build.sh` hard-codes `LLVM=`, so routing it requires one line,
`LLVM=${LLVM:-/usr/lib/llvm-18/bin}`, which has not been changed here.

The venv (`.venv`, Python 3.9 + system site-packages, `optuna==4.5.0`) can be recreated with
`/data1/miniconda3/bin/python3 -m venv --system-site-packages .venv && .venv/bin/pip install -r requirements.txt`.

## Porting to a custom compiler

Only the project file changes (see `../project-fa.yaml`):

- `toolchain` / `pipeline`: one entry per compiler stage, with the **same base arguments as the real build**
  (shims compare command signatures) and, optionally, regexes for resource diagnostics. A single-driver compiler
  is a one-stage pipeline.
- `knobs`: name, stage, flag template, candidate values. `null` means "omit the flag". This is the search space.
  Keep numerical-semantics flags (fast-math, FMA contraction, approximate division) out unless you also widen the
  accuracy tests.
- `evaluator.command`: any program that writes JSON with `status`, `timing_stability_check_passed`,
  `benchmarks[].median_paired_speedup` (baseline time / candidate time), `validation[]` errors per artifact and,
  optionally, `coverage` (kernels in the binary that did / did not run).
- `kernels`: regexes that turn an observed input path into a kernel name (used to auto-register new versions).
- `features`: which stage's text output to histogram, and the mnemonic regex.
- `policy`: profiles, rounds, gate thresholds, cost split, apply mode.

## Files

| Path | Role |
|---|---|
| `../project-fa.yaml` | compiler adapter, search space and policy (default project) |
| `agent/spec.py` | project loading, command building, signatures, fingerprints (no Optuna, used by shims) |
| `agent/pipeline.py` | content-addressed per-stage compile cache (failures cached too) |
| `agent/evaluation.py` | evaluator contract, GPU lock, idle detection |
| `agent/tuner.py` | the agent loop: prepare, priors, TPE, refine, simplify, confirm, gate, recommend |
| `agent/features.py` | kernel features and similarity for transfer |
| `agent/history.py` | read-only import of `compiler-options/runs` |
| `agent/shim.py` | transparent tool wrapper: observe, hint, apply exactly, verify, fail open |
| `agent/report.py` | `RECOMMENDATION.md` generation |
| `agent/cli.py`, `agentctl` | command line |
| `tests/` | end-to-end tests with a fake toolchain/evaluator (no GPU), using the real pipeline definitions from `../project-fa.yaml`: `.venv/bin/python -m pytest tests` |

State (knowledge base, Optuna studies, CAS, stage cache, evaluator reports, recommendations, logs) lives in
`../state/`.

## History

This engine was first built as a standalone project with its own `project.yaml`, driving the original
`evaluator/` bridge on two targets (`fwd64-fp16`, `fwd32-fp16`). That setup was retired on 2026-10-09; its
state and reports are preserved in `llvm-experiment/initial-prototype-tuning-agent-claude/`. Its main findings
were reproduced through the autotuner (formerly `fa-autotuner`):

- `--pragma-unroll-threshold=2048` produces wrong outputs for some files (fwd hdim64, split-KV hdim128 bf16) but
  not others, so correctness is checked per file and never transferred.
- A high `--inlinehint-threshold` is the dominant knob; `llc --nvptx-sched4reg=true` adds a small gain on fwd64.
- The space is mostly flat: many option combinations compile to identical binaries, which binary-hash dedup
  measures only once.
- Build shims reproduced the validated cubin bit-for-bit and add about 0.15 s per tool invocation.

## Limitations and next steps

- Evidence is screening-grade: fixed workloads/seeds, one GPU, unlocked clocks, two confirmation processes. It is
  not a statistical significance test, and validation cases are finite. Gains below about 1% deserve more repeats
  before adoption; `confirmations`/`confirm_rounds` in the project file control this.
- The evaluator only compares candidate vs baseline. A paired candidate-vs-runner-up comparison would sharpen
  close calls.
- Learning is BO + nearest-neighbour transfer, which suits tens of samples per kernel. Once the knowledge base
  spans many kernels, the stored (features, config, outcome) rows can train a cost model to pre-rank candidates.
  It could also learn per-knob "never changes the binary" facts to prune the space; both fit the `warm_starts` hook.
- Knob discovery is manual (project file). An assistant could propose candidates from `opt --help-hidden` /
  compiler docs, but they should enter through the same correctness gate.
