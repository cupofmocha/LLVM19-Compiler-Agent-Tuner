# LLVM19-Compiler-Agent-Tuner

[English](README.md) | **简体中文**

这是一个基于 LLVM 19.1.3 的 FlashAttention 2（FA2）编译优化实验项目。工具以 CUDA 内核文件为单位，自动发现和筛选编译选项，再结合预先定义的 pass 流水线进行搜索。搜索中生成的新二进制会接受正确性检查和性能测试，最终配置还会与 nvcc 编译的同一内核比较。

## 快速开始（Linux）

项目已在 Ubuntu、RTX 3090（sm_86）、CUDA 12.0、`g++-12`、Python 3.9 和 PyTorch 2.1.2+cu121 环境中验证。CUDA 工具链需要提供 `nvcc`、`ptxas` 和 `fatbinary`。

```bash
# 1. 准备 FlashAttention v2.5.9，并应用 Clang 兼容补丁
# 本项目放在 FlashAttention 仓库的 llvm-experiment/fa-option-agent 目录下
git clone https://github.com/Dao-AILab/flash-attention.git && cd flash-attention
git checkout v2.5.9 && git submodule update --init csrc/cutlass
git clone https://github.com/cupofmocha/LLVM19-Compiler-Agent-Tuner.git llvm-experiment/fa-option-agent
git apply llvm-experiment/fa-option-agent/patches/flash-attention-v2.5.9-clang.patch
cd llvm-experiment/fa-option-agent

# 2. 下载 LLVM 19.1.3 官方发行包，并校验、解压
# 下载约 1.7 GB，解压后约占 8 GB
wget https://github.com/llvm/llvm-project/releases/download/llvmorg-19.1.3/LLVM-19.1.3-Linux-X64.tar.xz
(cd toolchain && mv ../LLVM-19.1.3-Linux-X64.tar.xz . && sha256sum -c LLVM-19.1.3-Linux-X64.tar.xz.sha256 &&
 tar -xf LLVM-19.1.3-Linux-X64.tar.xz && mv LLVM-19.1.3-Linux-X64 llvm-19.1.3 && rm LLVM-19.1.3-Linux-X64.tar.xz)

# 3. 构建 opt pass 插件，流水线选项会用到它
# 编译器需支持 C++17
(cd pass-plugin && ./build.sh)

# 4. 创建调优工具的 Python 环境
python3 -m venv --system-site-packages autotuner/tuning-agent/.venv
autotuner/tuning-agent/.venv/bin/pip install -r autotuner/tuning-agent/requirements.txt pytest

# 5. 根据本机环境修改 autotuner/project-fa.yaml 中的路径
#    toolchain.opt / toolchain.llc：本目录下 toolchain/llvm-19.1.3/bin/ 中的 opt 和 llc
#    toolchain.ptxas：CUDA 12.0 的 ptxas
#    evaluator.python：安装了 CUDA 版 PyTorch 的 Python
#    nvcc 默认使用 g++-12；CUDA 12.0 不支持 GCC 13，可通过 NVCC_CCBIN 指定其他主机编译器

# 6. 运行检查，再开始调优
autotuner/tuning-agent/.venv/bin/python -m pytest -q tests autotuner/tests
./optagent run --file flash_fwd_hdim64_fp16_sm80.cu

# 也可以一次提交多个内核，依次运行并显示进度
./batch.sh flash_fwd_hdim128_bf16_sm80:30 flash_bwd_hdim64_fp16_sm80:90
```

结果保存在 `LLVM19_kernel_results/`。其中，`kernel_optimization.xlsx` 汇总所有内核的结果，每个内核目录下的 `RECOMMENDATION.md` 给出该内核的推荐配置。

## 工具如何完成一次调优

`fa-option-agent` 会从编译器自己的选项列表中寻找候选参数，再根据实际编译和测试结果缩小搜索范围。每个内核都会生成两份主要报告：`DISCOVERY.md` 说明考虑过哪些选项、为什么保留或排除；`RECOMMENDATION.md` 给出最终配置及其验证结果。

整个流程分为五个阶段：

| 阶段 | 具体做什么 |
|---|---|
| `discover`：发现候选 | 从 opt、llc 的 `--help-hidden` 读取选项类型，从 `--print-all-options` 读取默认值；ptxas 使用 `discovery.yaml` 中手工列出的候选。按规则排除无关目标、调试、ABI 等选项，并加入预设的 pass 流水线选择。 |
| `screen`：编译筛选 | 只编译，不使用 GPU。检查选项是否改变最终 cubin；默认每次只改变一个候选值。先测成本较低的 llc、ptxas，再按优先级测 opt。预算不足、未开始编译的候选会标记为“未筛选”。 |
| `rank`：测量并排序 | 通过 FA 接口检查正确性和内核覆盖情况，再做配对计时。先单独测试改变二进制的候选，再把各选项的安全取值叠加到第一轮最佳选项上，检查组合效果。 |
| `search`：搜索组合 | 对较昂贵阶段的参数做 TPE 搜索，对较便宜的参数做网格细化，再逐个尝试其他有潜力的取值、移除没有贡献的选项，并在确认用形状上复测。 |
| `nvcc`：直接比较 | 使用 FlashAttention `setup.py` 的参数编译同一个文件，分别测量 nvcc 相对 LLVM -O3、调优后 LLVM 相对 nvcc 的性能。nvcc 本身不参与调优。 |

数值选项通常测试默认值的 1/4、4 倍和 16 倍，部分内联阈值还会尝试更大的倍数；默认值为 0 时测试 1 和 16。布尔选项测试另一个状态，枚举选项测试其他允许值。实际候选范围以 `discovery.yaml` 为准。

排序时，如果两个选项的最佳取值生成相同的 cubin，它们会共享一个入选名额，避免重复占用搜索空间。通过筛选的流水线选择也会进入搜索，与其他参数一起组合测试。

`autotuner/` 提供构建、FA 接口级评测和搜索引擎。如果想使用自己固定的一组参数，也可以单独运行 `autotuner/fa.py`。

## 使用 batch.sh 批量运行

完成环境配置后，可以从 FlashAttention 仓库目录执行下面的命令。工具会**按照列出的顺序，一次运行一个内核**，每个内核都经过 `discover → screen → rank → search → nvcc` 的完整流程：

```bash
cd llvm-experiment/fa-option-agent
./batch.sh \
  flash_fwd_hdim224_fp16_sm80:30 \
  flash_fwd_hdim256_fp16_sm80:30 \
  flash_fwd_split_hdim32_fp16_sm80:30
```

每个参数的格式是 `内核名:筛选分钟数`，内核名末尾的 `.cu` 可以省略。例如，`:30` 表示给这个内核的编译筛选阶段分配 30 分钟；不写时间时也默认使用 30 分钟。

这个时间只控制 `screen` 阶段。其余设置来自 `discovery.yaml`，例如普通模式的 TPE 搜索预算是新增 12 条配置记录或运行 30 分钟。达到其中一个条件后，工具会停止提交新试验，已经开始的任务可能继续完成。排序、细化和确认还需要额外时间，整个批处理没有统一的总时限。每完成一个内核，工具会更新 `LLVM19_kernel_results/kernel_optimization.xlsx`。

如果要在 tmux 中运行，先用 `tmux new-session -A -s fa2` 创建或进入会话，再切换到本项目目录执行批处理命令。按 **Ctrl-B，再按 D** 可以离开会话。关闭终端后，后台批处理仍会继续。

```bash
./batch.sh --progress   # 重新打开实时进度界面
./batch.sh --stop       # 停止批处理，保留已完成阶段和编译缓存
```

**在进度界面按 Ctrl-C 会停止整个批处理。** 如果只是想暂时离开，使用 tmux 的分离操作即可。需要继续时，重新执行原来的批处理命令，工具会复用已完成的阶段。已有批处理正在运行时，再次启动会转到它的进度界面。

下面这些可选参数要放在内核列表之前：

| 参数 | 用法 |
|---|---|
| `--parallel 3` | 最多同时推进 3 个内核的流程。编译筛选可以重叠，GPU 测量阶段仍会排队。只写 `--parallel` 也默认使用 3 个并行任务。 |
| `--redo rank` | 对列出的每个内核重新执行排序及其后的阶段。 |
| `--only nvcc` | 只做 nvcc 对比，要求前面的阶段已经完成。 |
| `--config path/to/config.yaml` | 使用另一份发现和搜索配置。 |

使用 `--parallel` 时，筛选会按单独运行时的预计编译覆盖量安排任务，允许的实际筛选时间最多为原预算的 3 倍。

整个批处理只在开始时检查一次 GPU0，后续内核和重试都会复用这份检查记录。各内核的日志位于 `LLVM19_kernel_results/logs/<内核名>.log`，同目录下的 `batch.status` 记录任务顺序和完成状态。

在 RTX 3090 上，反向计算中头维度为 224 的 FP16、BF16 内核无法运行，请勿把它们加入队列。当前 FA2 版本要求使用 A100/A800 或 H100/H800 才能运行这两个内核。

## 可选的 nvcc 目标搜索模式

对已经完成普通流程的内核，可以通过 `--target-nvcc` 开启目标搜索模式，让工具在总时间预算内继续寻找达到指定 nvcc 加速比的配置：

```bash
./optagent run --file flash_fwd_hdim96_bf16_sm80.cu --target-nvcc

# 显式设置目标加速比和总时间预算，预算包含最终确认
./optagent run --file flash_fwd_hdim96_bf16_sm80.cu --target-nvcc --target-speedup 1.05 --target-minutes 300
```

默认目标是达到 **nvcc 的 1.03 倍性能**，总预算为 **300 分钟**。其他控制项在 `discovery.yaml` 的 `target_search` 中，`--target-seed` 可以修改随机种子。这个模式不能与 `--redo`、`--only`、`--until`、`--parallel` 或 `--screen-minutes` 一起使用。

目标模式会固定已有的原始 IR、初始调优二进制、nvcc 二进制和已测试的搜索空间。每次调用都会新建一个带时间戳的目录和独立的 Optuna SQLite 数据库，保存到 `LLVM19_kernel_results/<内核名>/target-runs/`，同时复用已有编译缓存。普通流程的阶段记录、推荐配置和 Excel 汇总表保持不变。

如果要增加新的选项取值或自定义 pass，需要先走普通模式的发现、筛选流程。目标模式只在该内核已经保存的搜索空间内继续搜索。

### 每次试验如何进行

一次试验对应一套完整配置，包括 opt、llc、ptxas 选项和一个流水线选择。工具不会为每次试验重新做初始筛选：

1. 根据配置编译，并复用没有变化的阶段。
2. 检查最终 cubin 的哈希。如果与本次运行中已测过的二进制完全相同，就复用其分数；完全相同的配置还会跳过编译。
3. 新的二进制需要通过正确性、覆盖检查和与固定 nvcc 基线的配对计时。
4. 有潜力的结果再做独立复测；最终确认不会复用搜索阶段的计时结果。

加速比统一按“基线耗时 ÷ 候选耗时”计算，小于 1 的结果会如实保留。

TPE 会联合搜索三个编译阶段的参数，并穿插局部探索。默认每三次配置建议中，最多一次来自局部探索；进入扩展搜索后也保持这个比例。每新增 12 个正确且二进制不同的候选，工具会复测当前搜索结果中分数最高的配置。

只有独立复测确认至少改善 0.5% 后，局部搜索才会更换中心，并清空围绕旧中心排队的候选。如果其他参数完全相同，而某个选项的两个不同取值生成了不同的 cubin，且分数都比当前中心低超过 10%，该选项剩余的单项变化会延后尝试。这只影响相同配置上下文中的局部优先级，TPE 仍然可以探索这些取值，也可以测试它们与其他参数的组合。

历史结果只用来提供起始配置，旧的性能分数不会直接混入本次与 nvcc 的比较。

### 时间预算与最终确认

默认从总预算中预留 20% 用于最终确认，最多预留 60 分钟。工具最多复测三个入围配置，其中包括初始调优配置；每个配置都在三个独立进程中测量。选定最终配置后，再用四个本次运行保留的额外形状测试，同样重复三次。

这些额外形状的计时不会反馈给 Optuna，也不会用来重新挑选另一个入围配置。这里的“保留”是指本次运行中不用于搜索，并不表示这些形状在项目历史中从未测试过。

精度、输出边界、输入不变性和内核覆盖检查仍然有效。对于每个验证输入，输出和 LSE 的误差不能比初始调优配置的对应误差高出 `1e-6` 以上。编译器、评测器及其子进程都会遵守总截止时间；计时不稳定时最多额外重试两次。因预算耗尽而中断的编译不会被当作“配置不可用”缓存。

停止原因会明确写入报告：

| 状态 | 含义 |
|---|---|
| `target_reached` | 完整形状集和额外保留形状的每次独立确认都达到目标，没有形状低于 0.98 倍，也没有精度退步。 |
| `budget_exhausted` | 总预算已用完，或探索阶段已经用完分配给它的时间，需要转入预留的最终确认阶段。 |
| `stagnated` | 至少测过 40 个有效且不同的二进制后，连续新增 30 个有效二进制、且持续 60 分钟都没有独立复测确认的 0.5% 改善。工具会先尝试一次扩展搜索；扩展后仍反复提出已知配置，也可能以此状态停止。 |
| `space_exhausted` | 已用尽当前有限的配置空间。 |
| `target_not_confirmed` / `validation_failed` | 搜索中的暂时最佳结果未通过最终目标或验证检查。保留形状上的性能结果不会再送回搜索。 |
| `invalid_baseline` / `runtime_failed` / `interrupted` | 分别表示基线无效、运行出错或被中断，已有证据会保留下来。 |

每次运行会更新 `RESULTS.md`、`SUMMARY.json`、各 trial 的配置和编译时间、原始评测报告及 `optuna.sqlite3`。最终确认可以生成 `best-validated.cubin`，但不会自动替换普通流程中的推荐配置。如果时间不足以完成确认，报告会明确说明继续保留原推荐。

结束时，终端和 `agent.log` 会打印本次找到的最佳 trial、分数、编译时间和实际参数；若已完成最终确认，也会列出最终选择在完整形状集及额外形状上的复测结果。同一份摘要还会写入 `SUMMARY.json` 的 `final_summary` 字段和 `RESULTS.md`。搜索分数会明确标为暂时结果，不会把未确认的结果写成已验证的提升。

## 目录说明

```text
fa-option-agent/
├── README.md / README.zh.md  英文和简体中文使用说明
├── optagent / optagent.py    命令行入口，负责五个阶段
├── batch.sh                 批量运行与进度显示
├── discover.py / screen.py  选项发现与编译筛选
├── discovery.yaml           候选规则、流水线选择和预算
├── target_search.py         可选的 nvcc 目标搜索模式
├── tests/                   调优工具的无 GPU 测试
├── pipelines/               pass 顺序实验、逐内核计时和 Nsight Compute 分析
├── pass-plugin/             LLVM pass 插件、自定义 pass 和相关实验
├── LLVM19_kernel_results/   LLVM 19 的各内核结果、日志、Excel 汇总及实验配置
├── llvm18_kernel_results/   LLVM 18 的历史结果，只读保留
└── autotuner/
    ├── build.py             内核构建
    ├── evaluate.py          通过 FA 接口检查正确性并计时
    ├── project-fa.yaml      基础编译流水线、评测器与验证门限
    ├── fa.py                使用固定候选参数进行调优的入口
    ├── build/               共享构建产物
    ├── state/               知识库和共享编译缓存
    └── tuning-agent/        搜索、细化、消融、确认和报告生成
```

各阶段都以 `autotuner/project-fa.yaml` 为基础，再把发现的选项写入该阶段自己的项目文件。`fa-option-agent` 和 `autotuner/fa.py` 共用评测器、构建产物与按内容寻址的编译缓存，满足缓存条件的已有编译结果可以直接复用。

`LLVM19_kernel_results/` 中还保存了实验配置、`run_experiments.sh` 和用于汇总对比的 `compare.py`。流水线实验与 Nsight 分析分别使用其中的 `pipeline-experiment/`、`ncu/`；旧版 LLVM 18 的同类结果留在 `llvm18_kernel_results/` 中。

## 单个内核的常用命令

```bash
cd llvm-experiment/fa-option-agent

# 只列出候选选项，不编译
./optagent discover --file flash_fwd_hdim64_fp16_sm80.cu

# 执行完整流程，包含 nvcc 对比
./optagent run --file flash_fwd_hdim64_fp16_sm80.cu

# 从排序阶段重新运行，随后继续搜索和 nvcc 对比
./optagent run --file flash_fwd_hdim64_fp16_sm80.cu --redo rank

# 增加编译筛选预算
./optagent run --file flash_bwd_hdim64_fp16_sm80.cu --screen-minutes 60

# 完成筛选后停止
./optagent run --file flash_fwd_hdim64_fp16_sm80.cu --until screen

# 查看报告位置
./optagent show --file flash_fwd_hdim64_fp16_sm80.cu

# 根据已保存的结果重新生成 Excel 汇总
./optagent summary
```

多个内核的运行方法见前面的[批量运行说明](#使用-batchsh-批量运行)。

### 流水线选择如何生效

`discovery.yaml` 的 `pipelines` 列出了对 `default<O3>` 的命名修改方案。插件通过 `--fa-skip` 跳过默认流水线中的指定 pass，通过 `--fa-pipeline-start` 和 `--fa-optimizer-last` 在开头、末尾加入 pass，其中也包括项目自己的 `fa-*` pass。具体实现和实验说明见 [pass-plugin/README.md](pass-plugin/README.md)。

每种方案是 opt 选项 `pipeline` 的一个取值，报告中显示为 `pipeline=<名称>`。实际编译时，会加入 `-load-pass-plugin` 和该方案对应的参数，其他 opt 选项照常作用于 `default<O3>`。因此，一次试验可以同时改变流水线方案和编译参数。这里搜索的是预先定义好的方案，不会自动生成任意 pass 排列。

流水线候选会像其他选项一样参与筛选和排序，并优先安排在 opt 候选前面；`always_search` 让符合条件的流水线取值即使未被普通排序选中，也能进入搜索。插件从 `autotuner/state/plugins/<sha>/` 中按内容哈希保存的副本加载，使推荐配置始终指向实际测量时的版本。修改流水线列表或重建出内容不同的插件后，发现设置的指纹会改变，普通流程会重新执行相关阶段。

### 继续运行与重新搜索

阶段记录保存在 `LLVM19_kernel_results/<内核名>/{discover,screen,rank,search,nvcc}.json`。再次执行 `run` 会跳过已经完成的阶段；`--redo PHASE` 会重跑该阶段及其后续阶段，`--until PHASE` 则在指定阶段完成后停止。

普通流程在重跑某个阶段前，会清除该阶段及后续阶段的旧记录，避免中途停止后误用过期结果。重新搜索时，工具会先测上一次的推荐配置，并尝试只增加一个流水线组成部分的变体，例如从 `late-slp+mem` 扩展到 `late-slp+mem+narrow`。即使排序结果有变化，上一次推荐中用到的、仍可表示的取值也会保留，尽量避免重新运行时丢失已找到的好配置。

运行结束时，工具会统计各编译阶段发现、筛选、改变二进制和进入搜索的选项数，并把同样的信息写入 `DISCOVERY.md` 和 `RECOMMENDATION.md`。

`--file` 可指定 FA2 的 48 个内核文件之一；不指定时使用 `discovery.yaml` 中的 `default_file`，实际能否运行还取决于 GPU 支持情况。默认 LLVM 流程采用与 nvcc `--use_fast_math` 对应的数值设置，相关配置在 `frontend_flags` 和 `nvptx-prec-*` 选项中，原因与对比结果见 `autotuner/build.py` 的 `NVCC_FLAGS` 注释。

### Excel 汇总与结果文件

`LLVM19_kernel_results/kernel_optimization.xlsx` 按内核文件和实验设置记录结果。`agent-tuned` 表示普通运行；`llvm19-agent-tuned` 是早期未采用相同 fast-math 数值设置的实验结果，在尚无普通运行结果的内核上保留展示。其他实验的对比见 `LLVM19_kernel_results/RESULTS.md`。

表中包含推荐参数、默认和调优后的编译时间、全部确认形状与未参与搜索形状上的加速比、运行时间变化、数值误差、验证状态，以及整个调优过程的耗时。误差列同时列出同精度普通 PyTorch 实现的误差，方便判断数值差异。`Notes` 工作表说明各列的定义。普通 `run` 完成后会更新汇总，也可以用 `summary` 从已有结果重新生成。

各内核目录中的主要文件如下：

| 文件或目录 | 内容 |
|---|---|
| `DISCOVERY.md` | 各阶段选项统计、候选单独使用时的加速比、入选原因、无效或不安全的候选，以及最终结果。 |
| `RECOMMENDATION.md` | 推荐配置和验证证据，并附上已测试选项的统计。 |
| `*.json` | 各阶段记录；`timings.json` 保存阶段实际耗时，并用 `reused` 记录复用早期编译缓存所节省的工作量折算时间。 |
| `screen/`、`rank/`、`search/` | 阶段项目文件、知识库与评测报告；其中的编译缓存链接到共享的 `autotuner/state/cache`。 |
| `nvcc/` | nvcc 对比阶段的原始评测报告。 |

### GPU 只在启动时检查

`batch.sh` 在运行任何内核前检查一次 GPU0；独立调用 `optagent run` 或 `autotuner/evaluate.py` 时，也只在各自启动时检查。检查要求连续三次采样都没有外部计算进程，且 GPU 利用率不高于 5%；采样间隔为一秒，最多等待 60 秒。

`FA_GPU_STARTUP_REPORT` 指向保存下来的 JSON 检查记录，所有阶段、内核、重试和评测子进程都会继承它，后续不再反复查询空闲状态，也不会启动运行期间的监控。报告里的 `gpu_isolation.mode` 为 `startup-only`，`runtime_monitoring` 为 `false`，`clean` 只表示启动时的检查情况。项目自己的 GPU 锁仍会串行安排 GPU 测量，但不会阻止其他用户启动任务。

批处理的检查记录位于 `LLVM19_kernel_results/logs/gpu-startup-*.json`，独立调用的记录位于 `autotuner/state/gpu-checks/`。历史报告保留当时实际使用的检查方式。

## 运行测试

下面的测试不需要运行 GPU 内核；pass 插件测试会调用 LLVM 工具检查 IR 变换。

```bash
# 调优工具
autotuner/tuning-agent/.venv/bin/python -m pytest -q tests/

# 构建与评测器
autotuner/tuning-agent/.venv/bin/python -m pytest -q autotuner/tests/

# 搜索引擎
(cd autotuner/tuning-agent && .venv/bin/python -m pytest -q tests/)

# pass 插件的 IR 级测试
(cd pass-plugin && ./build.sh && python3 tests/test_plugin.py)
```

测试覆盖选项列表解析、取值生成规则、数值语义及 ABI 等排除规则、编译筛选，以及生成项目文件时的参数渲染。目标模式还会检查时间预算、子进程清理、搜索策略和结果输出；Excel 相关测试会检查工作表和手工内容的保留。
