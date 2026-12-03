# F3 标题/主菜单验收报告 F3-ACCEPTANCE.md

- 日期：2026-12-02（北京时间）
- 目标：goal_321d7efa3cab「FD2 原生程序移植」（Linux x86_64 C++17/SDL2）
- 结论：**F3 通过。** 同一按键序列在原版与移植版重放，结果一致：每步菜单选中项、画面像素（容差 0）、Enter/Escape 的转移结果一致；F0/F1/F2 回归通过。
- 原版只读：全程只读 `~/workspace/fd2`；FD2.EXE SHA256 始终为 `8f4fdf4a86826b9e6a45a9464d30f313c2506febc67162d4a349094d566cb96b`，FD2.TMP `9bce91a0…`、FD2.SAV `1ed49d72…` 均未变，48 文件。未发邮件。未开始 F4。

## 1. 实现范围

- `src/main.cpp`（修改，F2 基础之上）：
  - `TitleMenu` 状态机：`selected` 0=START/1=LOAD/2=CONTINUE；`down()`=(s+1)%3，`up()`=(s+2)%3（双向回绕）；`confirm()` 返回动作；`applyMenuKey()` 统一处理按键名（Down/Up/Return/Enter/Space 确认，其余无操作）。
  - `composeTitleFrame()`：背景 e0 + 6 精灵（e1–e6 全解码）按选中态二选一（奇数=未选中，偶数=选中），位置 (129,164/173/182)，written 掩码 blit（复用 F2）。
  - `--menu-state N`（0/1/2）设初始选中；`--load-selected` 保留为 `--menu-state 1` 的别名。
  - `--menu-sequence <keys>` + `--dump-steps DIR`：脚本化按键重放（与 SDL 实时输入同一处理函数），每步写 PPM（step-00.ppm 为初始帧）；确认键打印 `menu action: <START|LOAD|CONTINUE>` 后退出 0——F3 止于菜单转移，目标流程（新游戏地图、存档列表、读档）属 F4/F9，不在 F3 实现。
  - SDL 循环：SDLK_DOWN/UP/RETURN/KP_ENTER/SPACE 经同一处理；忽略 key repeat；**Escape 不再退出**（F2 的 `Escape/q 退出`已改：原版 Escape 在标题上无反应）；仅 SDL_QUIT 与 `--quit-after-ms` 退出；窗口仍为 640x400（2x 整数缩放）+ vsync。
- `verification/f3-title/`（新）：分析报告、基线截图、等待/按键/提取/合成脚本、调用映射脚本、重放步骤帧、验收用端口帧。

### 关键修正（实现中发现并修复）

精灵索引表初版用 1-based 条目号（1..6）直接索引 0-based `sprites[]` 数组，精灵整体错位一格：START 帧 692 像素差异（首差异点 (x=131,y=164)，port=(36,0,0) ref=(0,12,40)，即画成了 LOAD 未选中精灵的颜色）。定位后改为 0-based 表 `{{0,1},{2,3},{4,5}}`，改完重跑整项验收（构建、三态比较、序列重放、确认/无操作、窗口实测、F1/F2 回归），全部通过，无跳过项。

## 2. 构建

- 干净构建（`build-clean`，`rm -rf build-clean && mkdir build-clean && cmake .. && make`）：退出码 0。
- 默认目录重建（`rm -rf build && mkdir build && cmake .. && make`）：cmake 退出码 0，make 退出码 0。
- 工具链：g++ 13.3.0 / CMake 3.28.3 / SDL2 2.30.0。构建日志见 `logs/2026-12-02-f3-title.log`。

## 3. 基线行为（原版，Run A–D，见 F3-ANALYSIS.md）

- 菜单 3 项循环：Down START→LOAD→CONTINUE→START（回绕），Up 反向回绕。
- Return 与 Space 均确认；字母 `a`、Left/Right、Escape 在标题上无反应（Escape 不退出游戏）。
- Enter START → 新游戏地图（红地毯大厅）+ 开场脚本（自动上行 + 对话窗）；Enter LOAD → 4 槽存档列表（2 有效）；Enter CONTINUE → 直接读档进野外地图。后续流程画面只记录，属 F4/F9。

## 4. 像素比较与重放一致性（比较口径与结果）

- 口径：移植版 `--dump-frame`/`--dump-steps` 产出的 320x200 RGB 帧（PPM），与原版原生帧（DOSBox-X 标题截图裁游戏区后 2x2 取 1 像素，`extract_native.py`）做 RGB 逐像素比较，容差 0（与 F2 同方法，`verification/f2-render/compare.py`）。
- 三态静态帧：START / LOAD / CONTINUE 各 **64000/64000（100%），0 差异**（`--menu-state 0/1/2`；CONTINUE 参考帧为原版 Run A Down-Down 后原生帧，其合成 e1/e3/e6 已在分析阶段独立证实 64000/64000）。
- 确定性重放 `--menu-sequence Down,Down,Down,Up,Up,Up`（`--no-window --dump-steps`）：trace 与原版 Run A 逐键一致（START→LOAD→CONTINUE→START→CONTINUE→LOAD→START），7 步帧与原版对应原生帧各 **64000/64000，0 差异**。
- 确认动作（`--menu-sequence`，退出码均为 0）：

  | 序列 | 移植版动作 | 原版去向 | 一致 |
  |---|---|---|---|
  | `Return` | START | 开始新游戏 | 是 |
  | `Down,Return` | LOAD | 存档列表 | 是 |
  | `Down,Down,Return` | CONTINUE | 读档进图 | 是 |
  | `Space` | START | 开始新游戏（与 Return 等价） | 是 |
  | `Down,Down,Down,Return` | START（回绕后确认） | （回绕行为已证实，确认等价） | 是 |

- 无操作键 `Escape,a,Left,Right`：选中保持 START，无动作，退出码 0（与原版“无反应”一致）。

## 5. 窗口实测（DISPLAY=:99，实时 SDL 输入）

- 移植版窗口 `0x200008 "FD2 (native port) - title"`，实测 `640x400+192+184`；`--quit-after-ms 90000` 运行。
- xdotool 向窗口发真实按键 Down / Down / Up：窗口内容截图裁窗口区（640x400+192+184）并 2x2 降采样，与原版 LOAD / CONTINUE / LOAD 原生帧各 **64000/64000，0 差异**（`port_extract.py`）。
- Escape：截图 MD5 与 LOAD 帧相同（`de70a508…`），进程仍在运行——无反应、不退出，与原版一致。
- Return（选中 LOAD）：进程退出，日志 `menu action: LOAD` + `fd2x86: ok`，退出码 0。

## 6. 回归 F0/F1/F2

- F2：`--menu-state 0` START 与 `--load-selected` LOAD（`build` 目录重建后）各 64000/64000；`--no-window --palette-cycle` 退出码 0。
- F1：`tools/dat-inspect`（5 个 DAT）：FDTXT 34 / FDFIELD 99 / FDSHAP 66 / FIGANI 408 / FDMUS 20，退出码 0；计数行与 `verification/f1-dat/dat-inspect-output.txt` diff 一致。
- F0：原版标题截图 MD5 在 Run A–D 四次运行中均为 `51c2b649…`（START 选中），与基线一致。

## 7. 差异与返工记录

- 仅 1 次返工：精灵索引 0-based/1-based 错位（见 §1 关键修正）。定位后修复，改完重跑整项验收，全部通过，无跳过项。最终无像素差异记录（全部比较均为 0 差异）。

## 8. 未覆盖项

- **原版标题菜单循环函数未精确定位**（见 F3-ANALYSIS.md §3.2）：输入路径（BDA kbhit/kbflush + INT 16h AH=0x10 跳板读键）、按键码表、菜单行为已证实；菜单循环本身的函数地址与选中态变量地址未 pin 出。恢复条件：DOSBox-X 调试器下在标题显示时对 wait-key 原语下断点追踪调用栈。不影响 F3 验收（行为重放一致）。
- **归一化语义未完全证实**：等待键原语中 `{0xE0,0x52}→0x1C、0x53→0x01` 的触发语义（F3-ANALYSIS.md §2.4）。不影响 F3（SDL 侧直接取扫描码，映射表按实测）。
- **CONTINUE 读哪一存档槽未证实**：属 F9 划界。
- F2 遗留：调色板循环器触发场景/tick 单位未经运行时证实（F2-ACCEPTANCE.md §7），F3 未覆盖（标题静态帧上循环器默认关闭）。

## 9. 证据路径

| 内容 | 路径 |
|---|---|
| 本报告 | `~/workspace/fd2_x86/verification/f3-title/F3-ACCEPTANCE.md` |
| 分析报告 | `~/workspace/fd2_x86/verification/f3-title/F3-ANALYSIS.md` |
| 实施日志（全部命令/退出码/输出位置） | `~/workspace/fd2_x86/logs/2026-12-02-f3-title.log` |
| 实现 | `~/workspace/fd2_x86/src/main.cpp` |
| 基线截图（原版 Run A–D） | `~/workspace/fd2_x86/verification/f3-title/run{A,B,C,D}*.png` |
| 原版原生帧（Run A 导航） | `~/workspace/fd2_x86/verification/f3-title/runA-nav-*-native-320x200.png` |
| 移植版三态帧 | `~/workspace/fd2_x86/verification/f3-title/port-f3-{start,load,continue}.ppm` |
| 重放步骤帧 | `~/workspace/fd2_x86/verification/f3-title/steps-nav/step-0{0..6}.ppm` |
| 窗口实测截图/原生帧/日志 | `~/workspace/fd2_x86/verification/f3-title/port-live*.png`、`port-live-step*-native-320x200.png`、`port-live.log` |
| 回归输出 | `~/workspace/fd2_x86/verification/f3-title/dat-inspect-f3.txt` |
| 脚本 | `~/workspace/fd2_x86/verification/f3-title/wait_title.sh`、`key_steps.sh`、`port_key_steps.sh`、`extract_native.py`、`port_extract.py`、`synth_continue.py`、`map_calls.py` |
| DOSBox 日志 | `~/workspace/fd2_x86/logs/dosbox-f3-run{A,B,C,D}.log` |
| 计划 | `~/workspace/fd2_x86/docs/PLAN.md`（F3 状态已改为通过） |
