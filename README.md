# LLVM19-Compiler-Agent-Tuner

**English** | [简体中文](README.zh.md)

An experiment with LLVM19.1.3 to construct an agent for tuning the best compiler options &amp; passes for Flash Attention 2.

## Quick start (Linux)

Tested on Ubuntu with an RTX 3090 (sm_86), CUDA 12.0 (`nvcc`, `ptxas`, `fatbinary`), `g++-12`, Python 3.9 and
PyTorch 2.1.2+cu121.

```bash
# 1. FlashAttention v2.5.9 with the clang fix (the build compiles its kernel files); this repo goes inside it
git clone https://github.com/Dao-AILab/flash-attention.git && cd flash-attention
git checkout v2.5.9 && git submodule update --init csrc/cutlass
git clone https://github.com/cupofmocha/LLVM19-Compiler-Agent-Tuner.git llvm-experiment/fa-option-agent
git apply llvm-experiment/fa-option-agent/patches/flash-attention-v2.5.9-clang.patch
cd llvm-experiment/fa-option-agent

# 2. LLVM 19.1.3 (official release, 1.7 GB download, 8 GB unpacked)
wget https://github.com/llvm/llvm-project/releases/download/llvmorg-19.1.3/LLVM-19.1.3-Linux-X64.tar.xz
(cd toolchain && mv ../LLVM-19.1.3-Linux-X64.tar.xz . && sha256sum -c LLVM-19.1.3-Linux-X64.tar.xz.sha256 &&
 tar -xf LLVM-19.1.3-Linux-X64.tar.xz && mv LLVM-19.1.3-Linux-X64 llvm-19.1.3 && rm LLVM-19.1.3-Linux-X64.tar.xz)

# 3. The opt pass plugin (the agent's pipeline choices load it; any C++17 compiler)
(cd pass-plugin && ./build.sh)

# 4. Python environment of the agent
python3 -m venv --system-site-packages autotuner/tuning-agent/.venv
autotuner/tuning-agent/.venv/bin/pip install -r autotuner/tuning-agent/requirements.txt pytest

# 5. Machine-specific paths in autotuner/project-fa.yaml:
#    toolchain.opt / toolchain.llc -> <this folder>/toolchain/llvm-19.1.3/bin/opt and .../llc
#    toolchain.ptxas               -> ptxas of CUDA 12.0
#    evaluator.python              -> a Python with PyTorch (CUDA build)
#    nvcc uses g++-12 as host compiler (CUDA 12.0 does not support GCC 13); override with NVCC_CCBIN=...

# 6. Check, then tune
autotuner/tuning-agent/.venv/bin/python -m pytest -q tests autotuner/tests
./optagent run --file flash_fwd_hdim64_fp16_sm80.cu                   # one kernel file
./batch.sh flash_fwd_hdim128_bf16_sm80:30 flash_bwd_hdim64_fp16_sm80:90   # several, with a progress bar
```

Results go to `LLVM19_kernel_results/` (`kernel_optimization.xlsx`, and `<kernel>/RECOMMENDATION.md` per kernel file).

## fa-option-agent: discover which compiler options matter, then tune them

The main testing tool for compiler-option tuning of FA2 kernel files. It finds the relevant options itself, per
kernel file, from the compilers' own option lists, and hands the promising ones to the search engine. The result
is a `RECOMMENDATION.md`, plus a `DISCOVERY.md` explaining which options were considered and why each one was kept
or dropped. The bundled `autotuner/` provides the build, the FA-API evaluator and the search engine, and can also
be used on its own with a fixed, hand-written list of options (`autotuner/fa.py`).

```
discover  opt/llc: --help-hidden (types) + --print-all-options (defaults); ptxas: hand list in
   │      discovery.yaml (13 of the 40 options in `ptxas --help`; ptxas prints no defaults or value lists)
   │      filter (include patterns, exclude other targets / debug / numerics-changing / ABI options)
   │      values: bool → flipped, number → default × ¼, ×4, ×16 (0 → 1, 16), enum → the other choices
   │      + pipeline choices (discovery.yaml `pipelines`): one opt option `pipeline` whose values edit
   │        default<O3> through the pass plugin; always given to the search
   ▼
screen    compile only: does the candidate change the final cubin? One candidate per compile (exact), within
   │      a time budget (screening.minutes, default 30): cheap llc/ptxas first, then opt by priority.
   │      Failures = unsafe; candidates that do not fit the budget = not screened.
   ▼
rank      GPU (autotuner evaluator: FA-API validation incl. kernel coverage + paired timing), two rounds:
   │      1) each binary-changing candidate alone vs the default build; 2) every safe value of those options
   │      on top of the best flag from round 1. Keep the top N options by the better of the two scores; options
   │      whose best value builds the same cubin as a higher-ranked option's share its slot
   ▼
search    tuning-agent on the selected options: TPE (opt) + grid refinement (llc/ptxas) + polish (each
   │      llc/ptxas value changed one at a time on the best, incl. cheap values that passed ranking but were
   │      not selected) + ablation + confirmation on held-out shapes with the accuracy and kernel-coverage
   │      gate → RECOMMENDATION.md; a rerun first measures the previous recommendation and its one-step
   │      pipeline extensions
   ▼
nvcc      the same file compiled by nvcc with FlashAttention's setup.py flags (not tuned), measured head to
          head: nvcc vs clang -O3, and tuned clang vs nvcc (same evaluator, validation, paired timing)
```

## Batch execution (`batch.sh`)

After completing the setup above, run the following from the FlashAttention checkout. Kernels run
**one at a time, in the order listed**, through `discover → screen → rank → search → nvcc`:

```bash
cd llvm-experiment/fa-option-agent
./batch.sh \
  flash_fwd_hdim224_fp16_sm80:30 \
  flash_fwd_hdim256_fp16_sm80:30 \
  flash_fwd_split_hdim32_fp16_sm80:30
```

Each argument is `kernel_name:screening_minutes`; the `.cu` suffix is optional. Omitting `:minutes`
uses 30 minutes. This controls screening only. Other settings come from `discovery.yaml`, including
the normal TPE budget of 12 newly recorded configurations or 30 minutes. The complete batch has no
global time limit. Each completed kernel updates `LLVM19_kernel_results/kernel_optimization.xlsx`.

To run in tmux, first open or attach a session with `tmux new-session -A -s fa2`, change into this
project directory, and execute the batch command there. Detach with **Ctrl-B, then D**. The batch
continues in the background when the terminal closes.

```bash
./batch.sh --progress   # reopen the live progress display
./batch.sh --stop       # stop the batch; keep completed phases and cached compiles
```

**Ctrl-C in the progress display stops the entire batch.** To resume, rerun the same batch command;
finished phases are reused. Starting another batch while one is active shows its progress instead.

Optional controls go before the kernel arguments:

| Option | Behavior |
|---|---|
| `--parallel 3` | Run up to three kernel workflows concurrently; screening compiles overlap, while GPU phases take turns. `--parallel` alone also uses three. |
| `--redo rank` | Repeat ranking and all later phases for each listed kernel. |
| `--only nvcc` | Run only the nvcc comparison for kernels whose earlier phases are complete. |
| `--config path/to/config.yaml` | Use another discovery/search configuration. |

With `--parallel`, screening targets the estimated compilation coverage of running alone and allows
up to three times the screening wall-time budget.

GPU0 is checked once at batch startup; all kernels and retries inherit that check. Per-kernel logs
are in `LLVM19_kernel_results/logs/<kernel_name>.log`, and `batch.status` in the same directory records
the queue and completion status. On the RTX 3090, omit backward head-dimension-224 kernels: this FA2
version requires A100/A800 or H100/H800 for those kernels.

## Optional nvcc-target search mode

For a kernel that has already completed the normal flow, enable the separate mode with `--target-nvcc`:

```bash
./optagent run --file flash_fwd_hdim96_bf16_sm80.cu --target-nvcc
# Explicit target and total wall-clock budget (including final validation):
./optagent run --file flash_fwd_hdim96_bf16_sm80.cu --target-nvcc --target-speedup 1.05 --target-minutes 300
```

The default target is **1.03x vs nvcc**, with a **300-minute total budget**. `discovery.yaml: target_search`
contains the remaining controls; `--target-seed` changes the Optuna/random seed. The default mode is unchanged.
Do not combine this mode with phase redo/only/until flags or `--parallel`.

This mode freezes the existing raw IR, tuned build, nvcc build, and tested search space. It reuses the compile
cache but creates a separate timestamped run and Optuna SQLite database under
`LLVM19_kernel_results/<kernel>/target-runs/`. Every invocation preserves the previous run. It does not modify
the normal phase checkpoints, recommendation, or Excel workbook. To discover new option values or new custom
passes, first run the normal discovery/screening process; this mode searches the already-tested space.

The loop searches opt/llc/ptxas jointly with multivariate TPE. At most one in every three proposals is forced
local refinement (`local_every`); the other slots use TPE, including after a plateau broadens exploration.
Every 12 distinct valid changed binaries, it retests the current search winner. Only a correct, independently
retested improvement of at least 0.5% replaces the local center and clears its old queued neighbours.
Local refinement learns from this run's measurements: if two different values of an option produce distinct
binaries with speedup scores more than 10% below the center in the same context, its remaining single-option neighbours get
lower priority. This is not a global blacklist: changing other settings creates a different context, and TPE
can still propose any tested value. `local_bad_values` and `local_regression_fraction` control this rule.
Historical results seed configurations only; today's measurements all compare directly with the fixed nvcc
binary. A duplicate cubin reuses its measured score from this run, including scores below 1.

Initial screening is reused, not repeated per trial. Each new configuration passes through opt, llc and
ptxas, reusing unchanged stages from the compile cache. A new cubin runs accuracy, coverage and paired GPU
timing tests; a known cubin reuses its score. Exact known configurations skip compilation as well. Independent
checkpoint/final confirmation runs do not reuse timing scores.

GPU0 is checked once at startup. Compilations can run in parallel; GPU evaluations use the cooperative lock
and inherit that startup record. There is no per-trial idle check or runtime monitor. Compiler and evaluator
process groups have deadline-aware timeouts, including CUDA worker children. A budget interruption is not
cached as a bad compiler configuration.

The default reserves 20% of the budget (at most 60 minutes) for final validation. Up to three finalists,
including the original incumbent, are independently measured in three fresh processes. The selected config
then sees four additional reserved shapes, also in three fresh processes. Those reserved timings are never
fed back to Optuna or used to pick another finalist; they are reserved for this invocation, not claimed to be
globally unseen. Numerical-reference, output-guard, input-immutability and kernel-coverage checks remain;
per-case output/LSE errors cannot exceed the initial tuned build's errors by more than 1e-6.

Stopping reasons are explicit:

- `target_reached`: every independent full-suite and reserved-shape repeat reaches the target, with no
  workload below 0.98x and no accuracy regression.
- `budget_exhausted`: the global deadline is reached, or exploration reaches the reserved finalization period.
- `stagnated`: after at least 40 valid distinct binaries, no independently checked improvement of at least
  0.5% for 30 further valid binaries and 60 minutes; one broader local phase is attempted first. Repeated
  proposals of known configurations can also stop a sampler that remains stuck after broadening.
- `space_exhausted`: the finite configured space has been exhausted.
- `target_not_confirmed` / `validation_failed`: a provisional search winner fails final checks. Reserved
  performance results are not recycled into another search round.
- `invalid_baseline` / `runtime_failed` / `interrupted`: preserve partial evidence and stop explicitly.

Each run updates `RESULTS.md`, `SUMMARY.json`, individual trial flags/compile times, raw evaluator reports,
and `optuna.sqlite3`. Final validation can write `best-validated.cubin`; it is never automatically applied.
If the deadline prevents final confirmation, the report explicitly keeps the existing recommendation.
On every exit, the terminal and `agent.log` print the best observed trial, score, compile time and config
overrides, plus the final selection's independent full-suite/reserved results when available. Search scores
are explicitly provisional; a failed or incomplete final validation is never presented as a confirmed win.
The same summary is saved in `SUMMARY.json: final_summary` and `RESULTS.md`.

## Layout

```
fa-option-agent/
├── optagent, optagent.py     command line and the four phases
├── discover.py, screen.py    option discovery; compile-only screening
├── discovery.yaml            which options to consider, value rules, budgets
├── tests/                    no-GPU tests for the agent
├── pipelines/                experiments beyond options: opt pass order (experiment.py; tree.py edits New PM
│                         pipelines), per-kernel GPU times (kernel_times.py), Nsight Compute profiles (ncu_profile.py)
├── pass-plugin/              opt pass plugin (libFAPasses.so) for the FA2 kernels and its experiments; see its README
├── LLVM19_kernel_results/    all runs (LLVM 19.1.3): <file>/ per kernel file (phase checkpoints, DISCOVERY.md,
│                         RECOMMENDATION.md, knowledge bases), logs/, kernel_optimization.xlsx; experiment configs,
│                         run_experiments.sh, compare.py → RESULTS.md, experiment results in results/<experiment>/;
│                         pipeline-experiment/ and ncu/ for pipelines/
├── llvm18_kernel_results/    read-only archive of the LLVM 18.1.3 runs (same layout; experiments/ holds the
│                         LLVM 18 experiments standard, exp1-ftz, exp2-nvccmath and their configs)
└── autotuner/                build (build.py), FA-API evaluator (evaluate.py), project file (project-fa.yaml),
    │                         fa.py (fixed-option tuning), build/ (shared build outputs)
    ├── state/                autotuner knowledge base and the shared compile cache (state/cache)
    └── tuning-agent/         search engine (TPE, refinement, ablation, confirmation, reports) and the venv
```

The agent uses `autotuner/project-fa.yaml` as the base for every phase (pipeline, evaluator, checks) and generates
one tuning-agent project file per phase whose `knobs` are the discovered options. There is one copy of each
piece: the evaluator, the build outputs (`autotuner/build/`) and the content-addressed compile cache
(`autotuner/state/cache/`) are shared by the agent and `autotuner/fa.py`, so a binary compiled by either is never
compiled again.

## Run

```bash
cd llvm-experiment/fa-option-agent
./optagent discover --file flash_fwd_hdim64_fp16_sm80.cu   # list candidates only (seconds, no compile)
./optagent run      --file flash_fwd_hdim64_fp16_sm80.cu   # full flow, including the nvcc comparison
./optagent run      --file flash_fwd_hdim64_fp16_sm80.cu --redo rank   # rerun rank, search and nvcc
./optagent run      --file flash_bwd_hdim64_fp16_sm80.cu --screen-minutes 60   # larger screening budget
./optagent run      --file flash_fwd_hdim64_fp16_sm80.cu --until screen       # stop after screening
./optagent show     --file flash_fwd_hdim64_fp16_sm80.cu   # paths of DISCOVERY.md / RECOMMENDATION.md
./optagent summary                                         # rebuild LLVM19_kernel_results/kernel_optimization.xlsx
```

For several kernel files, see [Batch execution](#batch-execution-batchsh) above.

**Pipeline choices.** `discovery.yaml` `pipelines` lists named edits of `default<O3>`, made by the pass plugin
(`pass-plugin/`, see its README): skip passes of the default pipeline (`--fa-skip`) and insert passes, including
the plugin's own, at its start and end (`--fa-pipeline-start`, `--fa-optimizer-last`). All other opt flags still
act on `default<O3>`, so the search combines a pipeline choice with flags. Each choice is a value of one opt option,
`pipeline` (shown as `pipeline=<name>`; the compile adds `-load-pass-plugin` and the choice's arguments). Choices
are screened and ranked like other values, first among the opt candidates, and go to the search whether or not
ranking selects them (`always_search`). The plugin is loaded from a copy named by its content
(`autotuner/state/plugins/<sha>/`), so a rebuilt plugin never reuses old compiles, and changing the choices or
rebuilding the plugin reruns all phases (like a changed candidate list).

Each phase writes a checkpoint (`LLVM19_kernel_results/<file>/{discover,screen,rank,search}.json`); `run` skips finished
phases unless `--redo PHASE` is given (that phase and all later ones are rerun); `--until PHASE` stops after
that phase. Before a phase reruns, its checkpoint and the later ones are deleted, so a rerun that stops halfway
(for example because the GPU is busy) resumes at that phase next time instead of keeping older results. When the
search reruns, its warm start includes the previous recommendation (its option values join the search even if
ranking no longer selects them) and that recommendation with each pipeline choice that adds one part to its pipeline
(names join their parts with `+`, e.g. `late-slp+mem` → `late-slp+mem+narrow`), so a rerun does not lose an earlier
result to ranking changes or search noise. At the end, `run` prints how many options per compiler were found, screened, changed the binary and
went into the search (the same table is in `DISCOVERY.md` and `RECOMMENDATION.md`). `--file` takes any of the 48
FA2 kernel files; without it, `default_file` from `discovery.yaml` is used. GPU availability is checked once at
process/batch startup, as described below. By default the LLVM pipeline uses the same numerics as nvcc
`--use_fast_math` (`frontend_flags` and the `nvptx-prec-*` options in `discovery.yaml`; the reason and the
experiment results are in the comment at `NVCC_FLAGS` in `autotuner/build.py`).

`LLVM19_kernel_results/kernel_optimization.xlsx` has one row per kernel file and setup with a finished search
(`agent-tuned` = normal runs; `llvm19-agent-tuned` = the earlier default without the fast-math numerics, for files
not rerun yet; the other experiments are compared in `LLVM19_kernel_results/RESULTS.md`): suggested
flags, compile time (baseline and suggested), confirmed speedup (all shapes and unseen shapes), runtime
change, kernel error (suggested, baseline) with the plain PyTorch fp16 error for the same worst case,
accuracy and agent run time; a `Notes` sheet defines each column. `run` updates it after the
search; `summary` rebuilds it from saved results.

**GPU availability: startup only.** `batch.sh` checks GPU0 once before starting any kernel. A standalone
`optagent run` or `autotuner/evaluate.py` checks once at its own startup. Three consecutive samples one
second apart must show no foreign compute processes and at most 5% utilization; the check waits up to
60 seconds. `FA_GPU_STARTUP_REPORT` points to the saved JSON record inherited by all stages, kernels,
retries and evaluator workers in that process tree. They reuse that record, without further idle checks
or runtime monitoring. Reports label `gpu_isolation.mode` as `startup-only` and `runtime_monitoring` as
false; `clean` describes the startup check only. The project's GPU locks still serialize its own GPU work.
Batch records are stored in `LLVM19_kernel_results/logs/gpu-startup-*.json`; standalone records are in
`autotuner/state/gpu-checks/`. Historical reports retain their original monitoring mode.

Outputs in `LLVM19_kernel_results/<file>/`:

| File | Content |
|---|---|
| `DISCOVERY.md` | per-stage counts, every binary-changing candidate with its speedup alone, what was selected, unsafe candidates, options with no effect, the final result |
| `RECOMMENDATION.md` | link to the tuning-agent report for the selected options (same format as `autotuner/fa.py`, plus an "Options tested" section) |
| `*.json` | phase checkpoints; `timings.json` = wall time per phase, plus (`reused`) the compile time taken from earlier runs' cache, as wall time |
| `screen/`, `rank/`, `search/` | generated tuning-agent project files, knowledge bases, evaluator reports (`cache` links to `autotuner/state/cache`) |

## Test

```bash
autotuner/tuning-agent/.venv/bin/python -m pytest -q tests/                        # agent, no GPU, ~1 s
autotuner/tuning-agent/.venv/bin/python -m pytest -q autotuner/tests/              # build/evaluator, no GPU
(cd autotuner/tuning-agent && .venv/bin/python -m pytest -q tests/)                # search engine, ~20 s
(cd pass-plugin && ./build.sh && python3 tests/test_plugin.py)                      # pass plugin, IR level
```

The tests cover parsing of the option listings, the value rules (e.g. `--inlinehint-threshold` gets 5200, the
range where the hand-written search found its best results), the exclusion of numerics/ABI/debug options against the real
`opt`/`llc`, group testing (finds every effective and unsafe candidate with fewer compiles than candidates), and
the generated project files (flags rendered exactly as the compilers expect).
