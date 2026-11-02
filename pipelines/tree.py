"""New Pass Manager 流水线的树表示与同作用域编辑（插入、删除、移动）。

思路借鉴同组 xjl-llvmthesis 的 pipeline_search.py（按作用域的 AST、只在同一作用域内编辑）；
这里是独立的简化实现，只包含本项目需要的部分。

  parse("function(sroa,instcombine),globaldce")  → (Node("function", (Node("sroa"), ...)), Node("globaldce"))
  serialize(nodes)                                → 与 opt -passes= 兼容的文本

编辑只保证结构合法（pass 留在原作用域）；是否被 LLVM 接受仍以 opt 为准（-verify-each 或实际编译）。
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass

# 适配器名 → 子节点的作用域
SCOPES = {"function": "function", "cgscc": "cgscc", "devirt": "cgscc", "loop": "loop", "loop-mssa": "loop",
          "module": "module"}


@dataclass(frozen=True)
class Node:
    name: str                        # 含参数，例如 "loop-unroll<O3>"
    children: tuple | None = None    # None = 普通 pass；tuple = 适配器（function(...) 等）

    @property
    def base(self):
        return self.name.split("<", 1)[0]


def parse(text):
    nodes, i = _parse_list(text.strip(), 0)
    if i != len(text.strip()):
        raise ValueError(f"unexpected {text.strip()[i]!r} at {i}")
    return nodes


def _parse_list(text, i):
    nodes = []
    while i < len(text):
        start, depth = i, 0
        while i < len(text) and (depth or text[i] not in ",()"):
            depth += {"<": 1, ">": -1}.get(text[i], 0)
            i += 1
        name, children = text[start:i], None
        if i < len(text) and text[i] == "(":
            children, i = _parse_list(text, i + 1)
            if i >= len(text) or text[i] != ")":
                raise ValueError(f"missing ) for {name}")
            i += 1
        if not name:
            raise ValueError(f"empty pass name at {start}")
        nodes.append(Node(name, tuple(children) if children is not None else None))
        if i < len(text) and text[i] == ",":
            i += 1
        elif i < len(text) and text[i] == ")":
            return tuple(nodes), i
    return tuple(nodes), i


def serialize(nodes):
    return ",".join(n.name + (f"({serialize(n.children)})" if n.children is not None else "") for n in nodes)


def containers(nodes, path=(), scope="module"):
    """(路径, 作用域, 子节点) — 路径是从根到该适配器的下标序列；根的路径为 ()。"""
    yield path, scope, nodes
    for i, n in enumerate(nodes):
        if n.children is not None:
            yield from containers(n.children, path + (i,), SCOPES.get(n.base, scope))


def find(nodes, base):
    """名为 base（不含参数）的 pass 的位置：[(容器路径, 下标)]。"""
    return [(path, i) for path, _, children in containers(nodes) for i, n in enumerate(children)
            if n.children is None and n.base == base]


def children_at(nodes, path):
    for i in path:
        nodes = nodes[i].children
    return nodes


def replace_children(nodes, path, new):
    if not path:
        return tuple(new)
    i = path[0]
    node = nodes[i]
    return nodes[:i] + (Node(node.name, replace_children(node.children, path[1:], new)),) + nodes[i + 1:]


def insert(nodes, path, index, new_nodes):
    children = children_at(nodes, path)
    return replace_children(nodes, path, children[:index] + tuple(new_nodes) + children[index:])


def delete(nodes, path, index):
    children = children_at(nodes, path)
    return replace_children(nodes, path, children[:index] + children[index + 1:])


def move(nodes, path, index, new_index):
    """在同一容器内移动一个 pass：new_index 是删除前的位置（插到原第 new_index 个节点之前）。"""
    children = children_at(nodes, path)
    node = children[index]
    rest = children[:index] + children[index + 1:]
    new_index -= new_index > index
    return replace_children(nodes, path, rest[:new_index] + (node,) + rest[new_index:])


def expand(opt, input_bc, base="default<O3>", flags=()):
    """opt 实际展开的流水线（-print-pipeline-passes）；flags 可能影响展开结果（例如 -vectorize-slp=false）。"""
    out = subprocess.run([str(opt), f"-passes={base}", *flags, "-print-pipeline-passes", "-disable-output",
                          str(input_bc)], capture_output=True, text=True, check=True, timeout=120)
    return parse(out.stdout.strip())
