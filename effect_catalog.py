"""补齐 Effect 页右侧说明；不重建左侧历史实验或覆盖用户已有的说明。"""
from copy import copy
import math
import re
import unicodedata

SHEET = 'Effect of Plugin LLVM passes'
DESCRIPTIONS = {
    'fa-merge-tail-stores': '将两条分支末尾的普通全局存储合并到汇合块，保留原分支选择的值和地址；地址须经 ScalarEvolution 证明等价。随后运行 load-store-vectorizer，将 2+2+4+8 字节存储恢复为一条 128 位存储。',
    'fa-sink-half-converts': '把 CuTe 中两种已知、无副作用的 FP16→FP32 转换移到同一块的首次使用之前，缩短结果存活时间；不改转换指令。仅实验，未加入 agent 的流水线选择。',
    'fa-preprocess-regcap': '只给反向预处理 dot_do_o 设置寄存器上限，测试占用率与溢出的取舍；不限制主 attention 内核。仅实验，未加入 agent 的流水线选择。',
}
LATEST = '最新完整搜索：bwd256_fp16（自动更新）'


def custom_passes(args):
    return list(dict.fromkeys(p for arg in args for p in re.findall(r'fa-[a-z0-9-]+', arg.partition('=')[2])))


def _shift(ws, start, count):
    # 只移动右侧 I:L；A:F 的手工历史表保持原位置。
    end = max((c.row for row in ws for c in row if 9 <= c.column <= 12 and c.value is not None), default=start)
    ws.move_range(f'I{start}:L{max(start, end)}', rows=count)


def _put(ws, row, col, value, template):
    cell = ws.cell(row, col, value)
    cell._style = copy(ws.cell(template, col)._style)
    align = copy(cell.alignment)
    align.wrap_text, align.vertical = True, 'top'
    cell.alignment = align
    # 中文按两列宽估算，只增大新增行的高度，避免说明被截断。
    text_width = sum(2 if unicodedata.east_asian_width(ch) in ('W', 'F') else 1 for ch in str(value))
    width = ws.column_dimensions[cell.column_letter].width or 13
    height = 15 * max(1, math.ceil(text_width / max(width - 2, 1)))
    ws.row_dimensions[row].height = max(ws.row_dimensions[row].height or 15, height)


def sync_effect_catalog(wb, choices, result=None):
    """只添加缺少的 pass / 流水线，刷新单独标记的最新结果；已有手工文字原样保留。"""
    if SHEET not in wb.sheetnames:
        return
    ws = wb[SHEET]
    header = next((c.row for row in ws for c in row if c.column == 9 and c.value == '流水线选择'), None)
    if header is None:
        return  # 不猜测用户改过的布局。
    present = {ws.cell(row, 9).value for row in range(2, header)}
    names = list(DESCRIPTIONS)
    names += [p for choice in choices.values() for p in custom_passes(choice['args']) if p not in names]
    missing = [p for p in dict.fromkeys(names) if p not in present]
    free = [row for row in range(2, header) if all(ws.cell(row, col).value is None for col in (9, 10))]
    grow = max(0, len(missing) - len(free))
    if grow:
        _shift(ws, header, grow)
        free += list(range(header, header + grow))
        header += grow
    for row, name in zip(free, missing):
        _put(ws, row, 9, name, 2)
        _put(ws, row, 10, DESCRIPTIONS.get(name, '自定义优化；作用详见 pass-plugin/README.md。'), 2)
    present = {ws.cell(row, 9).value for row in range(header + 1, ws.max_row + 1)}
    missing = [(name, choice) for name, choice in choices.items() if name not in present]
    footer = next((row for row in range(header + 1, ws.max_row + 1)
                   if str(ws.cell(row, 9).value or '').startswith('注：')), None)
    insert = footer or (ws.max_row + 1)
    if missing:
        _shift(ws, insert, len(missing))
    for offset, (name, choice) in enumerate(missing):
        row = insert + offset
        own = custom_passes(choice['args'])
        skipped = next((a.split('=', 1)[1] for a in choice['args'] if a.startswith('--fa-skip=')), '')
        builtin = []
        for arg in choice['args']:
            if arg.startswith(('--fa-pipeline-start=', '--fa-optimizer-last=')):
                builtin += [p for p in re.findall(r'[a-z][a-z0-9-]*', arg.partition('=')[2])
                            if not p.startswith('fa-') and p not in ('function', 'module', 'cgscc', 'loop', 'loop-mssa')]
        text = ('跳过默认 ' + skipped + '；' if skipped else '') + '额外运行：' + '、'.join(builtin)
        if 'fa-merge-tail-stores' in own:
            text += '；fa-merge-tail-stores 之后再次运行 load-store-vectorizer，以恢复完整的 128 位存储'
        values = [name, '、'.join(own) or '无', len(own), text]
        for col, value in enumerate(values, 9):
            _put(ws, row, col, value, header + 1)
    if result and result.get('tuned_vs_nvcc') is not None:
        row = next((row for row in range(1, ws.max_row + 1) if ws.cell(row, 9).value == LATEST), ws.max_row + 2)
        _put(ws, row, 9, LATEST, 2)
        ratio = lambda value: f'{value:.4f}×' if isinstance(value, (float, int)) else '未测'
        text = (f"最佳流水线：{result['pipeline'].splitlines()[0]}。完整配置相对 LLVM -O3：{ratio(result['speedup'])}；"
                f"相对 NVCC：{ratio(result['tuned_vs_nvcc'])}，原评测器未见形状：{ratio(result['tuned_vs_nvcc_unseen'])}。\n"
                f"{result['flags']}\n这些是流水线与编译参数联合搜索的结果，不能全部归因于单个 pass。"
                "来源：flash_bwd_hdim256_fp16_sm80/search.json、nvcc.json。")
        _put(ws, row, 10, text, 2)
