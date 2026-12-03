# F9 存档/读档验收 (F9-ACCEPTANCE.md)

日期：2026-12-03。执行员：F9 subagent。目标 goal_321d7efa3cab。

## 结论：F9 通过

双向兼容全部通过：移植版读原版 FD2.SAV（4 槽，含空槽）逐字段一致；
移植版写出的 FD2.SAV 与原版自身写出的文件逐字节一致，且原版可读档进入、状态一致；
保存→读档→继续操作的链条闭合。回归全部通过，干净构建退出码 0，DISPLAY=:99 窗口实测通过。

## 1. 验收 (a)：移植版读原版存档

工具：`./build/f9-save-test --save-info <file>`（`src/save.{h,cpp}` + `tools/f9-save-test.cpp`）。

### 1.1 原版旧存档 `~/workspace/fd2/FD2.SAV`（SHA256 `1ed49d72…62af`）

| 检查项 | 移植版输出 | 地面实况（分析/基线） | 结果 |
|---|---|---|---|
| 文件大小 | 22987 | 22987 | ✓ |
| 校验和 | stored=computed=`0x00232538` OK | 独立 Python 重算 `0x232538` | ✓ |
| head 章节 / live 数 / roster 数 | 3 / 24 / 7 | Ghidra + 解密分析 | ✓ |
| head 光标 / 镜头 / 屏内 | (10,15) / (4,10) / (6,5) | L6 差分证实 | ✓ |
| head `0x3bf3` | `0x00000053` | 解密分析 | ✓ |
| 槽 1 | chapter=2 count=6 `0x3bf3=0x00000c7f` | 解密分析 | ✓ |
| 槽 2 | chapter=3 count=7 `0x3bf3=0x0000088d` | 解密分析 | ✓ |
| 槽 3 / 槽 4 | EMPTY (chapter=`0xff`) | LOAD 菜单 `<< 無儲存記錄 >>` | ✓ |
| live u0 hero | (10,16) cls 0 lv 5 HP 79/79 MP 0/0 AP 52 DP 38 HIT 105 EV 10，武器 1（鋼劍），防具 133（鹿皮甲），携带 6 | 画面装备栏 + AP/DP 数学 | ✓ |
| live u1–u6 | 位置/HP/MP/AP/DP 与 §1.3 表逐项一致（见下） | 解密分析 | ✓ |
| live u7–u23（敌军） | 12× cls 96 HP 70，1× cls 97 HP 144，2× cls 93 HP 36 MP 12，2× cls 90 HP 30 MP 15 | 解密分析 | ✓ |
| 槽 1 roster（6 人） | hero LV4 HP 71/71 武器 0（短劍），余 5 人位置/HP 一致 | 解密分析 | ✓ |
| 槽 2 roster（7 人） | hero (8,11) LV5 HP 79/79 武器 1 防具 129（鎖子行裝），余 6 人一致；u6 位置 (232,245) 为陈旧值，逐字节保留 | 解密分析 | ✓ |

live u1–u6（移植版输出，与解密分析逐项一致）：u1 (10,17) cls 9 lv 4 HP 51/51 MP 24/24；
u2 (9,17) cls 4 lv 5 HP 86/86；u3 (9,18) cls 30 lv 3 HP 69/69；u4 (11,17) cls 1 lv 3 HP 57/57；
u5 (11,18) cls 8 lv 3 HP 44/44；u6 (10,18) cls 2 lv 4 HP 61/61。

注：槽 2 roster 的 hero 防具为 129（鎖子行裝），而 live hero 为 133（鹿皮甲）——
roster 是章节检查点快照，与当前战场 live 状态不同，属正常语义差异，移植版均逐字节保留。

### 1.2 原版保存的槽 3 文件（L8，`/tmp/f9-sav-slot3.bin`，已归档于分析记录）

`--save-info`：校验和 `0x0025d8fa` OK；槽 3 chapter=3 count=7 `0x3bf3=0x0000088d`，
与槽 2 完全相同；槽 1/2、head 均不变；槽 4 仍 EMPTY。✓

### 1.3 往返一致性（round-trip）

`--save-write ~/workspace/fd2/FD2.SAV /tmp/f9-roundtrip.SAV`：输出 SHA256 与原版
`1ed49d725b5efb667fb0a4c869b0a05b7a01aebca0f0b15ea61006550fe662af` **完全相同**。
加密/解密对称、校验和重算正确。✓

## 2. 验收 (b)：移植版写出的存档可被原版读取

`--save-set-cursor ~/workspace/fd2/FD2.SAV /tmp/f9-port-saved.SAV 13 17 4 11`：
输出光标 (13,17)、镜头 (4,11)、屏内 (9,6)、校验和 `0x00232542`。
与原版 L6 的**存档仅差 6 字节**（`0x30c7–0x30cb` + `0x59c7`），且与原版 L6 保存的文件
**逐字节相同**（SHA256 同为 `eef05af22c1f71ae…`，校验和同为 `0x232542`）——
移植版写出器与原版写出器对同一状态变化产生完全相同的字节。✓

L10（原版 DOSBox-X，测试副本，恢复移植版文件后 CONTINUE）：
地图帧 MD5 `f2c5ecfd1c6d`，与 L6 保存后帧、L7b 重载后帧**相同**；光标目视确认在 (13,17)；
读档后 SAV 不变（`eef05af2…`），TMP 为确定性重写值 `441ab4c106b0180d`。✓

## 3. 验收 (c)：保存前 / 读档后 / 继续操作一致

- 原版链（L6→L7b）：光标 (10,15)→移动到 (13,17)→保存（SAV 仅变 6 字节）→
  CONTINUE 光标在 (13,17) → 移开到 (11,16) → 菜单读档 → 光标回到 (13,17)，
  帧 MD5 `e5608205c8ee` 与 L6 移动后帧相同。✓
- 原版槽链（L8→L9）：槽 3 保存后标题 LOAD 列表显示「第四章 塞拉村前」；
  读槽 3 进入营地，帧 MD5 `e27e246e04c2` 与读槽 2 的营地帧完全相同。✓
- 移植版闭环（L10→L11）：原版读入移植版文件（光标 (13,17)）→ 操作光标到 (12,16) →
  原版保存 → 移植版 `--save-info` 读回：光标 (12,16)、镜头 (4,11)、屏内 (8,5)、
  校验和 `0x0023253e` OK；与移植版文件仅差 5 字节（`0x30c8–0x30cb` + `0x59c7`，
  镜头 Y 未变——镜头迟滞，未滚动）。✓

## 4. 回归

| 项目 | 命令 / 方法 | 结果 |
|---|---|---|
| 干净构建 | `rm -rf build && cmake -S . -B build && cmake --build build -j4` | 退出码 0，全部目标建成（含 `f9-save-test`、`fd2x86`） |
| F6 | `./build/f6-text-test --check-opening` | 退出码 0 |
| F4 | `python3 verification/f4-map/accept_f4.py` | PASS（70 步，0 帧失败） |
| F1 | `./build/dat-inspect ~/workspace/fd2/<DAT>.DAT` | FDTXT 34 / FDOTHER 103 / FDFIELD 99 / FDSHAP 66 / FDMUS 20 |
| F2/F3 烟囱 | `./build/fd2x86 --menu-state 0/1/2 --no-window`、`--menu-sequence Down,Down,Down,Up,Up,Up --no-window`、`--no-window --palette-cycle` | 全部退出码 0 |
| 窗口实测 | DISPLAY=:99，`./build/fd2x86 --map 3 --quit-after-ms 6000` | 窗口出现（xdotool 找到 FD2 窗口），地图 + 光标 + HUD 可见，退出码 0 |
| F7 UI | F7 未通过（攻击阻塞），无移植版侧战斗 UI 可回归；F9 未改 `battle.cpp`/`map.cpp`/`text.cpp`/`main.cpp`，仅新增 `src/save.{h,cpp}`、`tools/f9-save-test.cpp` 与 CMake 条目；F4 70 步 + F6 通过即覆盖共享渲染路径 | 无回归风险项 |

## 5. 验收中遇到的事故与处理（均已解决，非存档格式问题）

1. **VM 替换（验收中途）**：`/tmp` 与 `/usr` 被清空——SDL2 开发包消失（干净构建一度因找不到 SDL2 失败）、
   Xvfb :99 停掉、`/tmp/f7u-title-ref-strict.png` 与 `/tmp/f9-port-saved.SAV` 等临时文件丢失。
   处理：并发的 apt 进程装回 `libsdl2-dev` 2.30.0（本轮 `apt-get install` 两次撞锁后确认头文件/库已就位）；
   重启 Xvfb :99；用 `tools/f9/regen_title_ref.py` 重生成标题参照帧；用 `--save-set-cursor` 重生成移植版文件
   （确定性输出，SHA 与替换前相同 `eef05af2…`）。工作区文件未受影响。
2. **L7 轮次无效**：`launch()` 内含 `fresh_copy()`，L7 的启动抹掉了待测的 L6 保存文件。
   处理：纠正为 L7b（启动后立即恢复目标 SAV），原 L7 结果作废。
3. **L11 首轮失败（孤儿 DOSBox 抢窗口 id）**：第一次 L11 在 `launch()` 后、`try/finally` 前因临时文件缺失而崩溃，
   其 DOSBox（pid 11264，窗口 2097163）未被杀掉；后续轮次的 `find_window()` 取 `ids[0]`，按键全发往孤儿窗口，
   根截图显示的却是新窗口（仍停留在标题），SAV/TMP 全程不变。
   处理：杀掉孤儿进程后重跑 L11，全部通过。教训：驱动应在 `launch()` 失败路径也清理 DOSBox（后续改进项，未纳入本次验收）。

## 6. 未覆盖 / 阻塞项（不影响本次通过，见 F9-ANALYSIS.md §7）

回合数位置未找到；法术位图与 F7 红魔法框矛盾；`[0x3a55]` 块语义不透明；武器表位置未定位；
`0x3bf3` u32、`+0x28..0x2f` / `+0x30..0x36` / `+0x3d`、flags bit `0x80`、隐藏物品 id、
`0x23e7` 表归属、`26152` else 分支、部署选项 0 标签文本（字形未覆盖）未证实。
移植版对以上字段均逐字节往返，不解释、不改写，故不影响字节级兼容验收。

## 7. 证据路径

- 本文档：`verification/f9-save/F9-ACCEPTANCE.md`；分析：`verification/f9-save/F9-ANALYSIS.md`
- 实现：`src/save.h`、`src/save.cpp`、`tools/f9-save-test.cpp`、`CMakeLists.txt`（新增 `fd2_save` 库 + `f9-save-test`）
- 基线/验收截图：`verification/f9-save/f9-L{1,2,3,4,5,6,7b,8,9,10,11}-*-strict.png`
- 驱动与回合脚本：`tools/f9/f9_drive.py`、`tools/f9/f9_round_L{1..11}.py`、`tools/f9/regen_title_ref.py`
- 反编译：`analysis/decompile-save{,2,3,4}-2026-12-03.txt`
- 日志：`logs/2026-12-02-f9-save.log`；DOSBox 日志：`logs/dosbox-f9-L*.log`
- 临时文件（`/tmp`，VM 替换会丢失；均可由工作区证据重算）：`/tmp/f9-port-saved.SAV`（移植版写出）、
  `/tmp/f9-resaved-by-orig.SAV`（原版重保存）、`/tmp/f9-roundtrip.SAV`（往返）、`/tmp/f7u-title-ref-strict.png`（标题参照）
