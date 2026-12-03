"""批处理（batch.sh）的实时进度：./optagent progress [--once] [--interval 秒]

只读取 LLVM19_kernel_results/logs/ 下的状态文件与日志，不影响正在运行的进程。
进度按阶段估计：screen 按时间预算（或计划中预计的编译量），rank 按已测量数 / 待测量数，
search 按 TPE 试验数、细化、消融与确认的步骤；剩余时间是粗略估计。
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "LLVM19_kernel_results"
LOGS = RESULTS / "logs"
PHASES = ("discover", "screen", "rank", "search", "nvcc")
TIME = re.compile(r"^(?:\d{4}-\d{2}-\d{2} )?(\d{2}):(\d{2}):(\d{2}) ")
def settings(config=None):
    """TPE 试验数与确认的候选数（批处理用的配置，默认 discovery.yaml；候选数默认来自 project-fa.yaml），
    用于进度说明；读不到时用默认值。"""
    try:
        import yaml
        cfg = yaml.safe_load(Path(config or HERE / "discovery.yaml").read_text())
        base = yaml.safe_load((HERE / cfg["base_project"]).read_text())
        return cfg["search"]["trials"], cfg["search"].get("finalists") or base["policy"]["finalists"]
    except Exception:
        return 12, 3


# 尚未开始的阶段的预计分钟数（来自已完成的运行：前向 rank 4–9、search 8–10；反向 rank 7–23、search 21–31）
DEFAULT_MINUTES = {"fwd": {"rank": 8, "search": 10, "nvcc": 3}, "bwd": {"rank": 20, "search": 28, "nvcc": 8}}


def batch_alive():
    """批处理是否仍在运行：pid 文件中的进程，或任何 bash 运行的 batch.sh（旧版本没有 pid 文件）。"""
    try:
        os.kill(int((LOGS / "batch.pid").read_text().strip()), 0)
        return True
    except (OSError, ValueError):
        pass
    # 只匹配真正运行中的批处理（命令行以 bash …batch.sh 开头），不匹配恰好提到 batch.sh 的其他 shell
    return subprocess.run(["pgrep", "-f", r"^(\S*/)?bash \S*batch\.sh (--worker |flash_)"],
                          capture_output=True).returncode == 0


def bar(frac, width=30):
    """tqdm 风格：百分比 + |实心块（八分之一精度的末端块）+ 空格|，例如 ' 16%|███▍                |'。"""
    frac = max(0.0, min(1.0, frac))
    full, part = divmod(int(frac * width * 8), 8)
    blocks = "█" * full + (" ▏▎▍▌▋▊▉"[part] if full < width else "")
    return f"{frac:4.0%}|{blocks.ljust(width)}|"


def clock(seconds):
    """tqdm 风格的时间：05:12 或 1:20:05。"""
    seconds = max(0, int(seconds))
    h, rest = divmod(seconds, 3600)
    return f"{h}:{rest // 60:02d}:{rest % 60:02d}" if h else f"{rest // 60:02d}:{rest % 60:02d}"


def stamp(line, today):
    m = TIME.match(line)
    if not m:
        return None
    t = dt.datetime.combine(today, dt.time(*map(int, m.groups())))
    return t - dt.timedelta(days=1) if t > dt.datetime.now() + dt.timedelta(minutes=5) else t


def read_batch():
    status = LOGS / "batch.status"
    if not status.exists():
        return None
    lines = status.read_text().splitlines()
    starts = [i for i, line in enumerate(lines) if line.startswith("=== batch started")]
    if not starts:
        return None
    m = re.match(r"=== batch started (\S+ \S+): (.*?)(?: \| parallel (\d+))?(?: \| (only|redo) (\w+))?(?: \| config (\S+))?$",
                 lines[starts[-1]])
    started = dt.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M")
    specs = []
    for spec in m.group(2).split():
        name, _, mins = spec.partition(":")
        specs.append((name[:-3] if name.endswith(".cu") else name, float(mins or 30)))
    rest = lines[starts[-1] + 1:]
    done = {}
    for line in rest:
        d = re.search(r"\] (\S+): done, exit (\d+)", line)
        if d:
            done[d.group(1)] = int(d.group(2))
    retries = [line for line in rest if "retrying" in line]
    attempted = {a.group(1) for a in (re.search(r"\] (\S+): attempt", line) for line in rest) if a}
    return {"started": started, "specs": specs, "done": done, "retries": retries, "parallel": int(m.group(3) or 1),
            "only": m.group(5) if m.group(4) == "only" else None, "config": m.group(6), "attempted": attempted,
            "finished": any("batch finished" in line for line in rest),
            "stopped": any("batch stopped" in line for line in rest)}


def kernel_state(name, budget, batch_start, alive=True, only=None, config=None):
    """当前（最近一次）运行中每个阶段的状态、进度（0–1）与用时。"""
    fam = "bwd" if "_bwd_" in name else "fwd"
    log = LOGS / f"{name}.log"
    lines = log.read_text(errors="replace").splitlines() if log.exists() else []
    marks = [i for i, line in enumerate(lines) if line.startswith("##### attempt")]  # batch.sh 写入的分隔行
    begin = marks[-1] if marks else max((i for i, line in enumerate(lines) if "=== discover" in line), default=None)
    seg = lines[begin:] if begin is not None else []
    today = dt.date.today()
    st = {p: {"state": "waiting", "frac": 0.0, "start": None, "end": None} for p in PHASES}
    order = []
    for i, line in enumerate(seg):
        m = re.search(r"=== (discover|screen|rank|search|nvcc)(: done earlier)?", line)
        if m:
            phase = m.group(1)
            if order:
                st[order[-1]].update(state="done", frac=1.0, end=stamp(line, today))
            st[phase].update(state="done" if m.group(2) else "running", frac=1.0 if m.group(2) else 0.0,
                             start=stamp(line, today), line=i)
            order.append(phase)
    for phase in ("rank", "search", "nvcc"):  # 并行运行时：排队等待 GPU（等待时间不算进度）
        if st[phase]["state"] == "running":
            sub_lines = seg[st[phase]["line"]:]
            waits = [i for i, line in enumerate(sub_lines) if f"{phase}: waiting for the GPU" in line]
            got = [i for i, line in enumerate(sub_lines) if f"{phase}: got the GPU" in line]
            if waits and (not got or got[-1] < waits[-1]):
                st[phase]["state"] = "queued"
            elif got:
                st[phase]["start"] = stamp(sub_lines[got[-1]], today)
    finished = any(line.startswith("Options tested:") for line in seg)
    if finished and order:
        st[order[-1]].update(state="done", frac=1.0, end=st[order[-1]]["end"] or dt.datetime.now())
    info = {}
    now = dt.datetime.now()
    if not alive:  # 已停止：进度停在最后一条日志的时间
        now = next((stamp(line, today) for line in reversed(seg) if TIME.match(line)), now)

    # screen：计划行给出预计能完成的编译量；进度 = 用时 / 预计用时
    plan = next((line for line in seg if "screen budget" in line), "")
    workers = int((re.search(r"(\d+) parallel", plan) or [0, 8])[1])
    expected = budget * 60
    m = re.search(r"per compile ≈ (.*?) → about (\d+) of (\d+)", plan)
    if m:
        est = {s: float(v) for s, v in re.findall(r"(\w+) ([\d.]+) s", m.group(1))}
        fits = dict((s, int(a)) for s, a, _ in re.findall(r"(\w+) (\d+)/(\d+)", plan.split("fit (")[-1]))
        expected = min(budget * 60, sum(fits.get(s, 0) * est.get(s, 0) for s in est) / max(1, workers) + 60)
    counter = RESULTS / name / "screen.progress"  # optagent 写入：已完成 / 计划的编译数
    if st["screen"]["state"] == "running" and st["screen"]["start"]:
        st["screen"]["frac"] = min(0.99, (now - st["screen"]["start"]).total_seconds() / max(60, expected))
        if counter.exists() and dt.datetime.fromtimestamp(counter.stat().st_mtime) >= st["screen"]["start"]:
            done, planned = (int(x) for x in counter.read_text().split()[:2])
            st["screen"]["frac"] = min(0.99, done / planned) if planned else 0.0
            st["screen"]["at"] = dt.datetime.fromtimestamp(counter.stat().st_mtime)
            info["screen"] = f"compiled {done}/{planned} values" if done <= planned else f"compiled {done} values"
        else:
            info["screen"] = "baseline build"

    # rank：第 1 轮（单独）与第 2 轮（叠加在最佳 flag 上）的测量数
    n1 = int((re.search(r"rank: measuring (\d+) candidates", "\n".join(seg)) or [0, 0])[1])
    n2m = re.search(r"rank: measuring (\d+) values on top", "\n".join(seg))
    r = sum(" [R] rank" in line for line in seg)
    c = sum(" [C] rank-context" in line for line in seg)
    if st["rank"]["state"] == "running" and n1:
        total = n1 + (int(n2m.group(1)) if n2m else n1)
        st["rank"]["frac"] = min(0.99, (r + c) / total)
        info["rank"] = (f"measured {c}/{n2m.group(1)} on top of best flag" if n2m else
                        f"measured {r}/{n1} alone")
    elif st["rank"]["state"] == "running":
        info["rank"] = "baseline check"

    # search：热启动 → TPE 试验 → 细化 → 消融 → 确认
    if st["search"]["state"] == "running":
        a = sum(" [A] " in line for line in seg)
        b = sum(" [B] " in line for line in seg)
        s = sum(" [S] " in line for line in seg)
        pol = sum(" [P] " in line for line in seg)
        k = sum(re.search(r"\] confirm ", line) is not None for line in seg)
        trials, finalists = settings(config)
        if k:
            frac, what = 0.85 + 0.15 * min(1, k / finalists), f"confirming {min(k, finalists)}/{finalists} finalists"
        elif s:
            frac, what = 0.70 + 0.15 * min(1, s / 8), f"ablation, {s} configs"
        elif pol:
            frac, what = 0.65 + 0.05 * min(1, pol / 20), f"polishing, {pol} configs"
        elif b:
            frac, what = 0.55 + 0.10 * min(1, b / 10), f"refining, {b} configs"
        elif a:
            frac, what = 0.05 + 0.5 * min(1, a / trials), f"TPE trial {min(a, trials)}/{trials}"
        else:
            frac, what = 0.02, "warm start"
        st["search"]["frac"], info["search"] = min(0.99, frac), what

    # nvcc：编译，然后 4 次测量（nvcc vs clang、调优后的 clang vs nvcc，各 2 个进程）
    if st["nvcc"]["state"] == "running":
        n = sum("nvcc: measuring" in line for line in seg)
        st["nvcc"]["frac"] = min(0.99, 0.3 + 0.7 * max(0, n - 1) / 4) if n else 0.05
        info["nvcc"] = f"measuring vs clang, run {n}/4" if n else "compiling with nvcc"

    # 剩余时间：运行中的阶段按最近一次进度更新时的速度外推，之后每秒倒计时；未开始的阶段用预计分钟数
    last = next((line for line in reversed(seg) if TIME.match(line)), "")
    for phase in ("rank", "search", "nvcc"):  # GPU 阶段的进度来自日志：最近一次进度 = 最后一条日志的时间
        st[phase].setdefault("at", stamp(last, today))
    left = {"cpu": 0.0, "gpu": 0.0}  # 筛选（CPU，可并行）与 rank/search（GPU，排队）分开估计
    weights = {"discover": 0.1, "screen": expected / 60, **DEFAULT_MINUTES[fam]}
    active = [only] if only else list(PHASES)  # --only：只有这一个阶段要运行
    for p in active:
        s, kind = st[p], "gpu" if p in ("rank", "search", "nvcc") else "cpu"
        if s["state"] == "running" and s["start"]:
            s["used"] = (now - s["start"]).total_seconds()
            at = min(now, max(s["start"], s.get("at") or now))
            s["left"] = (max(0.0, (at - s["start"]).total_seconds() / s["frac"] - s["used"]) if s["frac"] > 0.05
                         else max(0.0, weights[p] * 60 - s["used"]))
            left[kind] += s["left"]
        elif s["state"] in ("waiting", "queued") and not finished:
            left[kind] += weights[p] * 60
    total_w = sum(weights[p] for p in active)
    frac = sum(weights[p] * st[p]["frac"] for p in active) / total_w
    result = None
    srch = RESULTS / name / "search.json"
    if srch.exists():  # 只在已完成的行显示：此时 search.json 就是当前的推荐（本次写入，或各阶段已完成而跳过）
        data = json.loads(srch.read_text())
        if data.get("speedup"):
            result = f"{data['speedup']:.3f}x speedup"
        else:  # 没有通过确认门限的配置，或没有可搜索的选项
            result = "no speedup found, keep baseline"
        cmp = RESULTS / name / "nvcc.json"
        if cmp.exists():  # 与 nvcc 的比较（nvcc 阶段）
            vs = json.loads(cmp.read_text())["tuned_vs_nvcc"]["geomean"]
            result += f" · vs nvcc {vs:.3f}x" if vs else " · vs nvcc failed"
    return {"phases": st, "info": info, "frac": 1.0 if finished else frac,
            "left": {"cpu": 0.0, "gpu": 0.0} if finished else left,
            "weight": total_w, "finished": finished, "result": result, "last": last, "started": bool(seg)}


def render(batch=None, alive=True):
    """简洁的画面：一行总进度，每个内核一行（当前阶段 + 该阶段的进度条）。"""
    batch = batch or read_batch()
    if not batch:
        return "No batch found. Start one with ./batch.sh"
    rows = []
    for name, budget in batch["specs"]:
        s = kernel_state(name, budget, batch["started"], alive, batch["only"], batch["config"])
        if name not in batch["attempted"]:  # 本批次还没轮到它：日志里是以前的运行，剩余时间是全部要运行的阶段
            fam = "bwd" if "_bwd_" in name else "fwd"
            gpu = sum(v for p, v in DEFAULT_MINUTES[fam].items() if batch["only"] in (None, p))
            s.update(started=False, finished=False, frac=0.0, left={"cpu": (s["weight"] - gpu) * 60, "gpu": gpu * 60})
        if name in batch["done"]:
            s.update(finished=True, frac=1.0, left={"cpu": 0.0, "gpu": 0.0})
        rows.append((name, s))
    total = sum(s["weight"] for _, s in rows)
    overall = 1.0 if batch["finished"] else sum(s["frac"] * s["weight"] for _, s in rows) / total
    if batch["finished"]:
        note = "finished"
    elif not alive:
        note = "stopped (rerun the same ./batch.sh command to resume)"
    else:
        cpu = [s["left"]["cpu"] for _, s in rows]
        gpu = [s["left"]["gpu"] for _, s in rows]
        if batch["parallel"] > 1:  # 筛选并行；GPU 阶段一次一个
            left = max(max(c + g for c, g in zip(cpu, gpu)), sum(gpu))
        else:
            left = sum(cpu) + sum(gpu)
        try:  # 批处理开始的时间：pid 文件写入时（精确到秒），否则状态行（精确到分钟）
            begun = dt.datetime.fromtimestamp((LOGS / "batch.pid").stat().st_mtime)
        except OSError:
            begun = batch["started"]
        note = f"[{clock((dt.datetime.now() - begun).total_seconds())}<{clock(left)}]"
    width = max([len("Overall")] + [len(short(name)) for name, _ in rows])
    out = [f"{'Overall':<{width}}  {'':<8} {bar(overall, 20)} {note}"]
    for name, s in rows:
        code = batch["done"].get(name)
        label = short(name)
        if s["finished"]:
            if code not in (None, 0):
                out.append(f"{label:<{width}}  {'failed':<8} exit {code}, see LLVM19_kernel_results/logs")
            else:
                out.append(f"{label:<{width}}  {'done':<8} {bar(1, 20)} {s['result'] or ''}".rstrip())
            continue
        stage = next((p for p in PHASES if s["phases"][p]["state"] in ("running", "queued")), None)
        if not s["started"] or stage is None:
            out.append(f"{label:<{width}}  waiting")
            continue
        if s["phases"][stage]["state"] == "queued":
            out.append(f"{label:<{width}}  {stage:<8} waiting for GPU")
            continue
        frac = s["phases"][stage]["frac"]
        what = s["info"].get(stage, "reading option lists" if stage == "discover" else "")
        ph = s["phases"][stage]  # [已用<剩余]，与 tqdm 相同；放在说明之前，窄终端截断时也能看到
        tick = f"[{clock(ph['used'])}<{clock(ph['left'])}] " if "used" in ph else ""
        out.append(f"{label:<{width}}  {stage:<8} {bar(frac, 20)} {tick}{what}".rstrip())
    return "\n".join(out)


def short(name):
    """显示用的短名称：所有内核文件都以 flash_ 开头、以 _sm80 结尾。"""
    return re.sub(r"^flash_|_sm80$", "", name)


def fit(text):
    """每行截断到终端当前的宽度（换行会打乱画面）。"""
    try:
        width = os.get_terminal_size(sys.stdout.fileno()).columns
    except OSError:
        width = shutil.get_terminal_size((100, 20)).columns
    return "\n".join(line[:max(20, width - 1)] for line in text.split("\n"))


def main(once=False, interval=1):
    """运行期间使用终端的备用屏幕（像 htop / less）：每秒原地重画（逐行覆盖，不清屏，因此不闪烁），
    不进入滚动历史，终端改变大小时立即重画；结束或停止后回到普通屏幕，只打印一次最终画面。"""
    if once or not sys.stdout.isatty():
        print(render(alive=batch_alive()))
        return
    resized = [False]
    signal.signal(signal.SIGWINCH, lambda *_: resized.__setitem__(0, True))
    stop = False
    sys.stdout.write("\033[?1049h\033[?25l")  # 进入备用屏幕，隐藏光标
    try:
        while True:
            batch, alive = read_batch(), batch_alive()
            running = bool(batch) and alive and not batch["finished"]
            if not running:
                break
            screen = fit(render(batch, alive) + "\n\nCtrl-C stops the batch.")  # 每行末尾清除旧内容，最后清除下方
            sys.stdout.write("\033[H" + "\n".join(line + "\033[K" for line in screen.split("\n")) + "\033[J")
            sys.stdout.flush()
            waited = 0.0
            while waited < interval and not resized[0]:  # 每 0.25 秒检查一次终端大小是否改变
                time.sleep(0.25)
                waited += 0.25
            resized[0] = False
    except KeyboardInterrupt:  # Ctrl-C：停止整个批处理
        stop = True
    finally:
        sys.stdout.write("\033[?25h\033[?1049l")  # 恢复光标，回到普通屏幕
        sys.stdout.flush()
    if stop:
        subprocess.run([str(HERE / "batch.sh"), "--stop"])
    print(render(alive=batch_alive()))  # 最终画面：只打印一次（不截断，静态文字换行无妨）
