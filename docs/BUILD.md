# FD2 原生移植 — 构建说明（BUILD.md）

目标：`goal_321d7efa3cab`「FD2 原生程序移植」。平台：**Linux x86_64，原生 C++17 / SDL2 2.30.0**（不是 Win32；Win32 是另一目标 `fd2_86`，勿混淆）。原版数据已复制到本目录 `data/`（与 `~/workspace/fd2` 逐字节一致，2026-12-03），构建与运行从 `data/` 加载，不再依赖 `~/workspace/fd2`；`data/` 不进 Git。

## 1. 依赖

| 依赖 | F10 实测版本（2026-12-03） | 说明 |
|---|---|---|
| g++ / gcc | 13.3.0 | C++17（`CMAKE_CXX_STANDARD 17`） |
| CMake | 3.28.3 | `cmake_minimum_required 3.16` |
| GNU Make | 4.3 | |
| SDL2 开发库 | 2.30.0（`libsdl2-dev 2.30.0+dfsg-1ubuntu3.1`，`sdl2-config --version`） | 唯一外部库依赖；`find_package(SDL2 REQUIRED)` |
| Python 3 + numpy + Pillow | 用于验收脚本（`verify_dat.py`、`accept_f4.py`、`compare.py` 等），非构建必需 | |
| ImageMagick `convert` | 仅 F5 回归用（xwd 转 PNG），非构建必需 | |

无其他第三方库，无网络下载步骤。REA / Ghidra / JDK 只用于反汇编分析（`analysis/`），构建不需要。

## 2. 构建命令（干净构建）

```sh
cd ~/workspace/fd2_x86
rm -rf build-final
cmake -S . -B build-final
cmake --build build-final -j4
```

F10 实测：cmake 退出码 0，make 退出码 0（g++ 13.3.0 / CMake 3.28.3 / SDL2 2.30.0，见 `logs/2026-12-02-f10-final.log` §1）。默认构建类型为 Release（`CMakeLists.txt` 未指定时置 Release）。

> 注：`build/` 目录同样由同一源码重建（`rm -rf build && cmake -S . -B build && cmake --build build -j4`），只因 `verification/f4-map/accept_f4.py` 硬编码 `build/fd2x86`。两个目录产物一致；验收以 `build-final` 为主。

## 3. 产物

| 产物 | 说明 |
|---|---|
| `build-final/fd2x86` | 主程序（标题 / 地图 / 精灵 / 战斗 UI / 音乐 / 文本渲染） |
| `build-final/dat-inspect` | DAT 档案检查工具（`tools/dat-inspect.cpp`）：输出各 DAT 条目数与偏移/长度 |
| `build-final/f6-text-test` | 文本解码/渲染测试工具（`tools/f6-text-test.cpp`）：`--decode/--render/--check-opening` |
| `build-final/f9-save-test` | 存档读写工具（`tools/f9-save-test.cpp`）：`--save-info/--save-write/--save-set-cursor` |
| `build-final/libfd2_*.a` | 8 个静态库：`fd2_dat`、`fd2_render`、`fd2_map`、`fd2_sprite`、`fd2_text`、`fd2_battle`、`fd2_save`、`fd2_audio` |

`tools/verify_dat.py`（Python 独立核对器）与 `tools/f7u/*.py`（原版 F7 解阻塞驱动）不参与构建。

## 4. 源码结构

```
CMakeLists.txt
src/            C++17 源码：dat、image（渲染/调色板）、map、sprite、text、
                battle、save、audio、main；*.inc 为提取的数据表（美术/字形/循环器表）
tools/          dat-inspect、f6-text-test、f9-save-test、verify_dat.py、f7u/
analysis/       反汇编与格式分析（REA/Ghidra 输出、DAT 验证、FDTXT/F8 音频分析）
baseline/       原版基线截图与 DOSBox-X 配置（只读对照用）
verification/   各功能验收报告与证据：f1-dat、f2-render、f3-title、f4-map、
                f5-sprite、f6-text、f7-battle、f8-audio、f9-save、f10（总验收）
docs/           PLAN.md（计划）、BUILD.md（本文）、RUN.md（运行说明）
logs/           全部命令日志（每功能一个日志文件，F10 见 2026-12-02-f10-final.log）
```

## 5. 已知构建注意事项

- 直接运行 `/usr/bin/dosbox-x` 会被 seccomp 拦截（`Operation not permitted`）；原版基线对照须用 `/lib64/ld-linux-x86-64.so.2 /usr/bin/dosbox-x`。移植版构建与运行**不需要** DOSBox-X。
- VM 实例可能被替换（`/usr`、`/tmp` 会丢失）：若 `cmake`/`g++`/`dosbox-x` 等系统工具丢失，先重装/重启并记入日志；`~/workspace` 下的文件不受影响。
- 构建不写数据目录；`--data-dir` 可指向另一数据副本做对照（默认本目录 `data/`，只读使用）。
