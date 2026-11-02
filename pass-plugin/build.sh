#!/bin/bash
# 构建 libFAPasses.so（针对 fa-option-agent 的 LLVM 19.1.3；opt 导出了 LLVM 符号，插件不链接 LLVM 库）
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
LLVM=${LLVM:-$HERE/../toolchain/llvm-19.1.3}
"${CXX:-c++}" $("$LLVM/bin/llvm-config" --cxxflags) -O2 -fPIC -shared -Wall -Wno-unused-parameter \
  "$HERE/FAPasses.cpp" -o "$HERE/libFAPasses.so"
echo "built $HERE/libFAPasses.so"
