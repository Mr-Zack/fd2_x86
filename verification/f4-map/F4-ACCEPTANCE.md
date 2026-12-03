# F4 地图 / 移动验收报告 F4-ACCEPTANCE.md

- 日期：2026-12-02（北京时间，晚）
- 目标：goal_321d7efa3cab「FD2 原生程序移植」（Linux x86_64 C++17/SDL2）
- 结论：**F4 通过。** 同一初始状态 + 同一输入序列，原版与移植版在 70 步逐键对比中全部一致；回归 F3/F2/F1 全部通过；干净构建退出码 0；DISPLAY=:99 窗口实测通过。
- 原版只读：FD2.EXE SHA256 验收后仍为 `8f4fdf4a86826b9e6a45a9464d30f313c2506febc67162d4a349094d566cb96b`；运行只用测试副本，未发邮件，未开始 F5。

## 1. 实现内容（相对 F3 的增量）

| 内容 | 位置 |
|---|---|
| FDFIELD 地图解析（u16 w/h + w*h u32 格，`len == 4 + w*h*4` 校验） | `src/map.h` / `src/map.cpp`（`FieldMap::load`） |
| FDSHAP 图块集解码（24×24，F2 token 流复用；解码失败帧留空并计数） | `src/map.cpp`（`Tileset::load`）、`src/image.cpp`（`decodeTokenStream` 抽出） |
| 地图渲染（312×192 视口，屏上 (4,4)，4 像素黑边；FDOTHER entry 0 调色板） | `src/map.cpp`（`MapView::render`） |
| 光标：四角括号（204 环像素，见 F4-ANALYSIS.md §4.1） | `src/cursor_frame.inc`、`src/map.cpp` |
| HUD：69×34 斜面边框环 + 63×28 蓝框 + 缩略图（1 像素斜面边框）+ A/D 文字（实测 36 帧表） | `src/hud_frame.inc`、`src/hud_glyphs.inc`、`src/map.cpp` |
| 镜头规则（光标视口行 [1,6] 列 [1,11]，24 像素步进滚动，钳制） | `src/map.cpp`（`MapView::applyKey`） |
| 测试入口 `--map N [--cursor X Y] [--camera OX OY] [--move-sequence KEYS] [--dump-steps DIR] [--dump-frame PATH] [--no-window] [--quit-after-ms N]` | `src/main.cpp` |
| 地图库 | `CMakeLists.txt`（`fd2_map`） |

- 地图 3 默认初始态 = CONTINUE 读档稳定帧：光标 (10,15)、镜头 (96,240)；`--cursor`/`--camera` 可显式指定（供 edge/edge2 序列的接续初始态）。
- 不实现：精灵（F5）、对话文本与开场脚本（F6）、单位选择/移动范围/战斗（F7）、存档读写（F9）。Return/Escape 在地图模式为无操作（F7）。

## 2. 验收方法（`verification/f4-map/accept_f4.py`，完整输出见 `accept_f4-output.txt`）

- 4 条序列、70 步（初始步 + 每个按键一步）：
  - seq1-B：`Up,Up,Left,Left,Down,Right,Right,Down,Up,Left`（原版 Run B，10 键）
  - seq1-C：同一序列（原版 Run C，确定性重复跑）
  - edge：`Up×6,Left×8`（从 seq1 终态 (9,14) 接续；原版 Run B-edge，14 键）
  - edge2：`Down×8,Right×14,Up×8,Left×2`（从 edge 终态 (1,8) 镜头 (0,168) 接续；原版 Run B-edge2，32 键）
- 每步三重核对（均独立于移植版）：
  1. **镜头**：原版帧地图区与纯地图渲染（`allmaps/map03.png`）模板匹配（24 像素步进），实测镜头 = 移植版镜头；
  2. **光标**：原版帧亮色铆钉像素 (195,211,211) 包围框推算光标格 = 移植版光标格；
  3. **像素**：移植版帧与原版原生帧逐像素比较，容差 0。掩码只含精灵（F5）：70 帧基线中（原版帧 ≠ 纯地图渲染）的并集转地图坐标、膨胀 2 像素（3032 像素），另加光标环上被精灵盖住的像素与队员格缩略图头像。地图、光标角括号、HUD（边框环、缩略图边框、A/D 文字）、黑边全部逐像素比较，不掩码。
- HUD 左右切换与 A/D 由像素比较覆盖（文字区不掩码）；trace（光标/镜头/HUD 侧/A/D）逐键核对。

## 3. 验收结果：70/70 步通过，0 差异

| 序列 | 步数 | 结果 |
|---|---|---|
| seq1-B | 11（0–10） | 全部 PASS，0 差异；光标 (10,15)→(9,14)；镜头恒 (96,240)；HUD 全左 |
| seq1-C | 11（0–10） | 全部 PASS，0 差异；与 seq1-B 逐键一致（原版确定性） |
| edge | 15（0–14） | 全部 PASS，0 差异；光标 (9,14)→(1,8)；镜头 (96,240)→(0,168)；HUD 全左 |
| edge2 | 33（0–32） | 全部 PASS，0 差异；光标 (1,8)→(13,8)；镜头 (0,168)→(96,168)，中途 (0,240)/(96,240)；HUD 在行 6 列 ≤9 时切右（步 5–16），列 10 时切回左（步 17） |

- 光标环验证：63 步 204/204 环像素与原版一致；7 步因光标在队员格上、环被精灵盖住而部分掩码（主角格 156–158/204，队员格 116–162/204），被盖像素均在地图坐标精灵掩码内（即确为精灵像素，非环错误）。
- A/D 覆盖：验收序列经过草地 (+05/+00)、路 (+00/+00)、树 (−05/+10) 三类地形与 (0,0) 占位帧（edge 步 4–5、edge2 步 1 等，A/D 表未列出帧的 (0,0) 与原版一致——原版在这些格同样显示 +00/+00，见 §4）。
- `accept_f4.py` 退出码 0；`== RESULT: PASS (camera/cursor independent check OK, 0 frame failures)`。

## 4. 验收中发现并修正的 3 处问题（均已改完重跑整项验收）

1. **HUD 框边框**：初版只画 63×28 纯色框，原版实为 69×34 斜面边框环（582 像素）。修正：`src/hud_frame.inc`（t8 帧提取，右 HUD 核对 582/582 一致）。
2. **光标形状**：初版为 24×24 实心描边框（索引 187），原版实为四角括号（204 环像素，中点 4 像素缺口，铆钉亮点）。修正：`src/cursor_frame.inc`（step3 帧提取，step1/step5 核对 204/204 一致；初版提取漏 12 像素——下铆钉前两行——已补）。
3. **缩略图**：初版只画裸图块。原版缩略图带 1 像素斜面边框（上/右深色索引 75，下/左浅色索引 207）；且**队员格显示 24×24 头像而非图块**（主角格与空格显示图块）。修正：边框按实测画；头像属 F5，验收时队员格缩略图整体掩码（图块本身由地图区比较覆盖）。另：主角格缩略图 = 裸图块已单独核对（移植版缩略图与 t8 原版逐像素相等，576/576），但因主角精灵落在该格、accept 脚本按规则掩码了该缩略图，特此说明。

## 5. 回归

| 项目 | 结果 |
|---|---|
| F1 `dat-inspect` | FDTXT 34 / FDFIELD 99 / FDSHAP 66 / FIGANI 408 / FDMUS 20 |
| F2 | `--menu-state 0` START 64000/64000；`--load-selected` LOAD 64000/64000；`--no-window --palette-cycle` 退出码 0 |
| F3 | `--menu-state 0/1/2` 各 64000/64000；`--menu-sequence Down,Down,Down,Up,Up,Up` 7 步各 64000/64000 |
| 干净构建 | `rm -rf build && cmake -S . -B build && cmake --build build` 退出码 0 |
| 窗口实测 | DISPLAY=:99，`--map 3` 窗口 `FD2 (native port) - map` 640x400+192+184（本 Xvfb 无标题栏偏移，客户区即 (192,184)）；真实 Down 按键生效（trace 步 1 光标 (10,16) HUD 切右）；窗口截图 2x 降采样后与 headless 同步帧 64000/64000 一致；进程退出码 0 |

## 6. 未覆盖 / 阻塞项（F4 不解决）

- **精灵（F5）**：主角/队员渲染与待机动画未实现；验收中精灵区、光标环被盖像素、队员格缩略图头像均掩码。掩码口径：地图坐标并集（70 帧）+ 膨胀 2 像素，非固定矩形。
- **对话文本与开场脚本（F6）**：START 新游戏为长过场（85+ 句对话未走完），F4 只验收 CONTINUE 野外地图；FDTXT 编码未破解。
- **单位选择/移动范围/战斗（F7）**：Return 高亮、TURN-001 横幅、单位移动未实现；`--map` 模式 Return/Escape 无操作。
- **未证实**：FDFIELD 格高 16 位、FDSHAP 奇数项、A/D 表来源与未观测帧（实现以 (0,0) 占位；验收序列中经过的未列出帧原版同样显示 +00/+00，故不影响本次结论，但表本身未定位）、FDSHAP 50 的 2 帧解码失败（留空计数）、大厅/夜林过场背景来源、缩略图头像来源档案与主角格例外原因。详见 `F4-ANALYSIS.md` §5。
- **光标边缘**：原版基线只到行/列 1，未验证光标能否停在地图最外圈行/列 0；实现将光标钳制在地图内（与镜头钳制一致）。

## 7. 证据路径

| 内容 | 路径 |
|---|---|
| 本报告 | `~/workspace/fd2_x86/verification/f4-map/F4-ACCEPTANCE.md` |
| 分析报告 | `~/workspace/fd2_x86/verification/f4-map/F4-ANALYSIS.md` |
| 验收脚本与完整输出 | `~/workspace/fd2_x86/verification/f4-map/accept_f4.py`、`accept_f4-output.txt` |
| 移植版逐键帧 | `/tmp/f4-accept-{seq1-B,seq1-C,edge,edge2}/step-*.ppm`（临时目录，按需重跑） |
| 原版基线帧 | `~/workspace/fd2_x86/verification/f4-map/runB-cont-t8s-native.png`、`runB-move-step*-native.png`、`runC-move-step*-native.png`、`runB-edge-step*-native.png`、`runB-edge2-step*-native.png` |
| 代码 | `~/workspace/fd2_x86/src/map.{h,cpp}`、`src/image.{h,cpp}`、`src/hud_glyphs.inc`、`src/hud_frame.inc`、`src/cursor_frame.inc`、`src/main.cpp`（`--map`/`--cursor`/`--camera`/`--move-sequence`）、`CMakeLists.txt`（`fd2_map`） |
| 工作日志 | `~/workspace/fd2_x86/logs/2026-12-02-f4-map.log` |
