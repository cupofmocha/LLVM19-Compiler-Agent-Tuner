#!/usr/bin/env bash
# 依次运行若干实验配置（LLVM19_kernel_results/*.yaml），每个实验对同一组内核文件跑完整流程（含 nvcc 比较）。
# 实验前备份这些内核的标准结果，每个实验结束后把结果复制到 LLVM19_kernel_results/results/<实验>/，
# 全部结束（或被 Ctrl-C 停止）后恢复标准结果，并写出 LLVM19_kernel_results/RESULTS.md。
#
#   LLVM19_kernel_results/run_experiments.sh "llvm19-agent-tuned llvm19-nvccmath" flash_fwd_hdim160_fp16_sm80:30 ...
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$HERE" || exit 1
EXPS=$1; shift
KERNELS=("$@")
R=LLVM19_kernel_results   # 主结果（optagent 写入这里）
OUT=$R/results

for spec in "${KERNELS[@]}"; do  # 普通运行的结果（只在第一次运行时备份，避免覆盖；还没有普通结果的内核不备份）
  k=${spec%%:*}
  if [ ! -d "$OUT/standard/$k" ] && [ -d "$R/$k" ]; then mkdir -p "$OUT/standard" && cp -a "$R/$k" "$OUT/standard/$k"; fi
done

restore() {
  for spec in "${KERNELS[@]}"; do
    k=${spec%%:*}
    rm -rf "$R/$k"
    if [ -d "$OUT/standard/$k" ]; then cp -a "$OUT/standard/$k" "$R/$k"; fi   # 没有备份：实验前没有普通结果
  done
  ./optagent summary > /dev/null
  autotuner/tuning-agent/.venv/bin/python $R/compare.py
}

trap 'echo "Ctrl-C: stopping after the current step"' INT   # Ctrl-C 也会到达本脚本：不退出，下面检查并恢复
for exp in $EXPS; do
  echo "=== experiment $exp ($(date '+%F %H:%M'))"
  ./batch.sh --config "$R/$exp.yaml" "${KERNELS[@]}"
  while [ -f "$R/logs/batch.pid" ]; do sleep 30; done   # 进度条关闭后，等待批处理真正结束
  mkdir -p "$OUT/$exp"
  for spec in "${KERNELS[@]}"; do
    k=${spec%%:*}
    rm -rf "$OUT/$exp/$k" && cp -a "$R/$k" "$OUT/$exp/$k"
    # 记录里的绝对路径指向 $R/$k（恢复时会被删除）：改为指向复制后的位置
    grep -rlI "$HERE/$R/$k" "$OUT/$exp/$k" | xargs -r sed -i "s#$HERE/$R/$k#$HERE/$OUT/$exp/$k#g"
  done
  if tail -n 3 "$R/logs/batch.status" | grep -q "batch stopped"; then
    echo "batch stopped: restoring the standard results"
    restore
    exit 1
  fi
done
restore
echo "=== all experiments finished ($(date '+%F %H:%M')); see LLVM19_kernel_results/RESULTS.md"
