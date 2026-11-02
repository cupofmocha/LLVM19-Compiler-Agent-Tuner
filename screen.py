"""筛选：候选选项是否改变最终 cubin（只编译，不用 GPU）。

多数选项对某个内核文件没有任何影响。分组测试：一次编译同时加入一组候选；
结果与基线逐位相同 → 整组都没有效果；改变或编译失败 → 二分后继续测试，直到定位到单个候选。
"""
from __future__ import annotations

import statistics
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

SAME, CHANGED, FAILED = "same", "changed", "failed"
KILLED = "killed"  # 编译被外部信号杀掉（如内存不足）：对选项没有结论
NO_EFFECT, EFFECTIVE, UNSAFE = "no effect", "changes binary", "unsafe"
NOT_SCREENED = "not screened (time budget)"
INTERRUPTED = "not screened (compile killed)"
OUTCOME = {SAME: NO_EFFECT, CHANGED: EFFECTIVE, FAILED: UNSAFE, KILLED: INTERRUPTED}


def plan(seconds, workers, cost, load_factor):
    """在给定时间内大约能完成多少次编译（用于估算与报告；实际以截止时间为准）。"""
    return int(max(0.0, seconds) * max(1, workers) / max(1e-6, cost * load_factor))


def screen_within(items, build, workers, deadline, estimate, now=time.monotonic, on_done=None):
    """每次编译一个候选，按优先级顺序启动；预计无法在 deadline 前完成时不再启动新的编译（已启动的会完成）。

    estimate：单次编译的预计耗时（秒）。实际使用 max(estimate, 已完成的真实编译耗时中位数)；
    命中编译缓存的候选几乎不耗时，不计入中位数，因此不会让估计偏低。
    返回 ({候选: 结论}, 编译次数)；未启动的候选记为 NOT_SCREENED。on_done：每完成一个编译调用一次（进度）。
    """
    result, slow, running = {}, [], {}
    pending = list(items)
    with ThreadPoolExecutor(max(1, workers)) as pool:
        while pending or running:
            expected = max([estimate] + ([statistics.median(slow)] if slow else []))
            while pending and len(running) < max(1, workers) and now() + expected <= deadline:
                item = pending.pop(0)
                running[pool.submit(build, [item])] = (item, now())
            if not running:
                break
            done, _ = wait(running, return_when=FIRST_COMPLETED)
            for future in done:
                item, started = running.pop(future)
                took = now() - started
                if took > 0.2 * estimate:
                    slow.append(took)
                result[item] = OUTCOME[future.result()]
                if on_done:
                    on_done()
    result.update({item: NOT_SCREENED for item in pending})
    return result, len(items) - len(pending)


def pack(items, batch):
    """装箱：每组最多 batch 个候选，同一选项（不同取值）不会进同一组。"""
    groups = []
    for item in items:
        for group in groups:
            if len(group) < batch and all(other.knob != item.knob for other in group):
                group.append(item)
                break
        else:
            groups.append([item])
    return groups


def group_test(items, build, batch, workers):
    """build(group) → SAME / CHANGED / FAILED / KILLED。返回 ({候选: 结论}, 编译次数)。

    整组改变但两半都不变时（选项之间相互作用），两半中的候选都记为无效果。
    编译被杀（KILLED）时整组记为 INTERRUPTED，不再拆分（内存压力下拆分只会再被杀）。
    """
    result, compiles = {}, 0
    queue = pack(items, batch)
    with ThreadPoolExecutor(max(1, workers)) as pool:
        while queue:
            outcomes = list(pool.map(build, queue))
            compiles += len(queue)
            nxt = []
            for group, outcome in zip(queue, outcomes):
                if outcome in (SAME, KILLED):
                    result.update({c: OUTCOME[outcome] for c in group})
                elif len(group) == 1:
                    result[group[0]] = EFFECTIVE if outcome == CHANGED else UNSAFE
                else:
                    half = len(group) // 2
                    nxt += [group[:half], group[half:]]
            queue = nxt
    return result, compiles
