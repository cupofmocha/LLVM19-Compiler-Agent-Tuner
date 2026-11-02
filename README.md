# LLVM19-Compiler-Agent-Tuner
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

# 3. Python environment of the agent
python3 -m venv --system-site-packages autotuner/tuning-agent/.venv
autotuner/tuning-agent/.venv/bin/pip install -r autotuner/tuning-agent/requirements.txt pytest

# 4. Machine-specific paths in autotuner/project-fa.yaml:
#    toolchain.opt / toolchain.llc -> <this folder>/toolchain/llvm-19.1.3/bin/opt and .../llc
#    toolchain.ptxas               -> ptxas of CUDA 12.0
#    evaluator.python              -> a Python with PyTorch (CUDA build)
#    nvcc uses g++-12 as host compiler (CUDA 12.0 does not support GCC 13); override with NVCC_CCBIN=...

# 5. Check, then tune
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
   ▼
screen    compile only: does the candidate change the final cubin? One candidate per compile (exact), within
   │      a time budget (screening.minutes, default 30): cheap llc/ptxas first, then opt by priority.
   │      Failures = unsafe; candidates that do not fit the budget = not screened.
   ▼
rank      GPU (autotuner evaluator: FA-API validation incl. kernel coverage + paired timing), two rounds:
   │      1) each binary-changing candidate alone vs the default build; 2) every safe value of those options
   │      on top of the best flag from round 1. Keep the top N options by the better of the two scores.
   ▼
search    tuning-agent on the selected options: TPE (opt) + grid refinement (llc/ptxas) + ablation +
   │      confirmation on held-out shapes with the accuracy and kernel-coverage gate → RECOMMENDATION.md
   ▼
nvcc      the same file compiled by nvcc with FlashAttention's setup.py flags (not tuned), measured head to
          head: nvcc vs clang -O3, and tuned clang vs nvcc (same evaluator, validation, paired timing)
```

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
./optagent run      --file flash_fwd_hdim64_fp16_sm80.cu   # all four phases
./optagent run      --file flash_fwd_hdim64_fp16_sm80.cu --redo rank   # rerun rank and search only
./optagent run      --file flash_bwd_hdim64_fp16_sm80.cu --screen-minutes 60   # larger screening budget
./optagent run      --file flash_fwd_hdim64_fp16_sm80.cu --until screen       # stop after screening
./optagent show     --file flash_fwd_hdim64_fp16_sm80.cu   # paths of DISCOVERY.md / RECOMMENDATION.md
./optagent summary                                         # rebuild LLVM19_kernel_results/kernel_optimization.xlsx
./batch.sh flash_fwd_hdim128_bf16_sm80:30 flash_bwd_hdim128_fp16_sm80:90   # several files (file:screen minutes), one
                                                         # after another, with a live progress bar (Ctrl-C stops all)
./batch.sh --parallel flash_fwd_hdim128_bf16_sm80:30 ...  # up to 3 at once: screening in parallel, GPU phases take turns
./batch.sh --progress                                      # reopen the progress bar of a running batch
./batch.sh --stop                                          # stop the running batch (checkpoints and compiles are kept)
./batch.sh --only nvcc flash_fwd_hdim64_fp16_sm80 ...      # add the nvcc comparison to already tuned files (no re-tuning)
```

Each phase writes a checkpoint (`LLVM19_kernel_results/<file>/{discover,screen,rank,search}.json`); `run` skips finished
phases unless `--redo PHASE` is given (that phase and all later ones are rerun); `--until PHASE` stops after
that phase. At the end, `run` prints how many options per compiler were found, screened, changed the binary and
went into the search (the same table is in `DISCOVERY.md` and `RECOMMENDATION.md`). `--file` takes any of the 48
FA2 kernel files; without it, `default_file` from `discovery.yaml` is used. The GPU must be idle for `rank` and
`search` (same rule as `autotuner/fa.py`). By default the LLVM pipeline uses the same numerics as nvcc
`--use_fast_math` (`frontend_flags` and the `nvptx-prec-*` options in `discovery.yaml`; the reason and the
experiment results are in the comment at `NVCC_FLAGS` in `autotuner/build.py`).

`LLVM19_kernel_results/kernel_optimization.xlsx` has one row per kernel file and setup with a finished search
(`agent-tuned` = normal runs; `llvm19-agent-tuned` = the earlier default without the fast-math numerics, for files
not rerun yet; the other experiments are compared in `LLVM19_kernel_results/RESULTS.md`): suggested
flags, compile time (baseline and suggested), confirmed speedup (all shapes and unseen shapes), runtime
change, kernel error (suggested, baseline) with the plain PyTorch fp16 error for the same worst case,
accuracy and agent run time; a `Notes` sheet defines each column. `run` updates it after the
search; `summary` rebuilds it from saved results.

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
