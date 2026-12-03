#!/usr/bin/env bash
# 对多个内核文件运行完整流程（discover → screen → rank → search），并显示实时进度条。
#
#   ./batch.sh [--parallel [N]] 内核文件:筛选分钟数 ...   开始；默认依次运行，--parallel 最多 N 个（默认 3）同时运行
#   ./batch.sh --progress                       重新打开进度条
#   ./batch.sh --stop                           停止正在运行的批处理
#
# 并行：筛选只用 CPU，多个内核可以同时筛选；rank 与 search 在 GPU 上计时，一次只有一个内核
# 使用 GPU（optagent 的全局 GPU 锁），其他内核排队。同时筛选时编译变慢（实测约 2 倍），因此并行模式下
# 筛选预算按编译数计算（optagent --parallel）：覆盖范围与单独运行时相同。进度条中按 Ctrl-C 停止整个批处理；
# 关闭终端不会停止它（批处理在后台运行）。日志与状态在 LLVM19_kernel_results/logs/。
# 一次失败（例如 GPU 被其他用户占用）时每 10 分钟重试，最多 6 次；已完成的阶段从检查点继续，编译来自缓存。
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOGS="$HERE/LLVM19_kernel_results/logs"
STATUS="$LOGS/batch.status"
PIDFILE="$LOGS/batch.pid"
mkdir -p "$LOGS"
cd "$HERE" || exit 1

run_one() {  # 一个内核文件：完整流程，失败时重试
  local f=${1%%:*} m=${1##*:} code=1 try
  f=${f%.cu}; [ "$m" = "$1" ] && m=30
  for try in 1 2 3 4 5 6; do
    echo "[$(date '+%F %H:%M')] $f: attempt $try (screening budget $m min)" >> "$STATUS"
    echo "##### attempt $try $(date '+%F %H:%M:%S')" >> "$LOGS/$f.log"  # 进度条从这里开始读日志
    ./optagent run --file "$f.cu" --screen-minutes "$m" $PARALLEL_FLAG $REDO_FLAG $CONFIG_FLAG >> "$LOGS/$f.log" 2>&1
    code=$?
    [ "$code" -eq 0 ] && break
    echo "[$(date '+%F %H:%M')] $f: exit $code; retrying in 10 min" >> "$STATUS"
    sleep 600
  done
  echo "[$(date '+%F %H:%M')] $f: done, exit $code" >> "$STATUS"
}

if [ "$1" = "--worker" ]; then  # 后台进程：实际的批处理
  jobs_max=$2; redo=$3; config=$4; shift 4
  CONFIG_FLAG=""; [ "$config" != "-" ] && CONFIG_FLAG="--config $config"
  PARALLEL_FLAG=""; [ "$jobs_max" -gt 1 ] && PARALLEL_FLAG="--parallel"
  REDO_FLAG=""; [ "$redo" != "-" ] && REDO_FLAG="--redo $redo"
  case "$redo" in only:*) REDO_FLAG="--only ${redo#only:}" ;; esac
  echo $$ > "$PIDFILE"
  trap 'rm -f "$PIDFILE"' EXIT
  trap 'exit 143' TERM INT
  echo "=== batch started $(date '+%F %H:%M'): $* | parallel $jobs_max${REDO_FLAG:+ | ${REDO_FLAG#--}}${CONFIG_FLAG:+ | config $config}" >> "$STATUS"
  # 整个批处理只在这里检查一次；所有内核、重试和评测子进程继承同一份记录。
  unset FA_GPU_STARTUP_REPORT
  startup_report="$LOGS/gpu-startup-$(date '+%Y%m%d-%H%M%S')-$$.json"
  if ! "$HERE/autotuner/tuning-agent/.venv/bin/python" "$HERE/autotuner/gpu_guard.py" --device 0 --output "$startup_report"; then
    echo "=== batch stopped: GPU0 startup idle check failed $(date '+%F %H:%M')" >> "$STATUS"
    exit 1
  fi
  export FA_GPU_STARTUP_REPORT="$startup_report"
  echo "GPU0 startup check passed: $startup_report (no per-trial checks or monitoring)" >> "$STATUS"
  for spec in "$@"; do
    while [ "$(jobs -rp | wc -l)" -ge "$jobs_max" ]; do wait -n; done
    run_one "$spec" &
    sleep 2
  done
  wait
  echo "=== batch finished $(date '+%F %H:%M')" >> "$STATUS"
  exit 0
fi

running() {  # 正在运行的批处理：pid 文件中的进程，或旧版本脚本启动的运行（没有 pid 文件）
  local pid
  pid=$(cat "$PIDFILE" 2>/dev/null)
  if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then echo "$pid"; return; fi
  pgrep -f "[o]ptagent.py run" | head -1
}

case "$1" in
  --progress) exec ./optagent progress ;;
  --stop)
    pid=$(cat "$PIDFILE" 2>/dev/null)
    if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
      kill -TERM -- "-$pid"
      rm -f "$PIDFILE"
      echo "=== batch stopped $(date '+%F %H:%M')" >> "$STATUS"
      echo "Stopped the batch. Finished phases and cached compiles are kept; rerun the same command to resume."
    elif [ -n "$(running)" ]; then
      echo "A run started by an older batch.sh is active (no pid file); stop it with Ctrl-C in the window that started it."
    else
      echo "No batch is running."
    fi
    exit 0 ;;
  ""|-h|--help)
    cat <<'USAGE'
Run the full pipeline (discover → screen → rank → search) on several kernel files, with a live progress bar.

  ./batch.sh [--parallel [N]] flash_fwd_hdim128_bf16_sm80:30 flash_bwd_hdim128_fp16_sm80:90 ...
             kernel file:screening minutes (default 30); one kernel at a time, or with --parallel up to N at once
             (default 3)
  --redo PHASE             rerun that phase (discover, screen, rank, search or nvcc) and the later ones for every file
  --only PHASE             run only that phase on the existing results, e.g. --only nvcc (no re-tuning)
  --config FILE            use another discovery config (default: discovery.yaml), e.g. LLVM19_kernel_results/<experiment>.yaml
  ./batch.sh --progress    reopen the progress bar
  ./batch.sh --stop        stop the running batch

With --parallel, screening (CPU) runs in parallel and ranking/search (GPU timing) take turns. Parallel compiles run
about 2x slower, so in parallel mode each kernel's screening budget counts compiles, not minutes: it screens
exactly what its budget covers when running alone (wall time up to 3x the budget).
Ctrl-C in the progress bar stops the whole batch; closing the terminal does not (it runs in the background).
Finished phases and cached compiles are kept, so rerunning the same command resumes. Logs: LLVM19_kernel_results/logs/.
USAGE
    exit 0 ;;
esac

jobs_max=1
redo=-
config=-
while true; do
  case "$1" in
    --parallel) jobs_max=3; shift; if [[ "$1" =~ ^[0-9]+$ ]]; then jobs_max=$1; shift; fi ;;
    --redo) redo=$2; shift 2 ;;
    --only) redo="only:$2"; shift 2 ;;
    --config) config=$(realpath "$2"); shift 2 ;;
    *) break ;;
  esac
done
if [ -n "$(running)" ]; then
  echo "A batch is already running; showing its progress instead."
  sleep 2
  exec ./optagent progress
fi
setsid nohup "$HERE/batch.sh" --worker "$jobs_max" "$redo" "$config" "$@" >> "$LOGS/batch.out" 2>&1 < /dev/null &
sleep 1
exec ./optagent progress
