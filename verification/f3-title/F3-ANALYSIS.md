# F3 标题/主菜单分析报告 F3-ANALYSIS.md

- 日期：2026-12-02（北京时间）
- 目标：goal_321d7efa3cab「FD2 原生程序移植」（Linux x86_64 C++17/SDL2）
- 范围：只做 F3 分析（标题菜单行为基线 + 菜单状态机 + 键盘输入路径定位）。未写移植版游戏逻辑，未进入 F4/F9，未发邮件。
- 原版只读：全程只读 `~/workspace/fd2`；运行只用测试副本 `/tmp/fd2-f3-copy/`（`cp -a` 后 `diff -r` 一致）；FD2.EXE SHA256 始终为 `8f4fdf4a86826b9e6a45a9464d30f313c2506febc67162d4a349094d566cb96b`。
- 方法：DOSBox-X 实测（4 轮：Run A 导航/回绕、Run B 其他键/Escape/Enter-START、Run C Enter-LOAD、Run D Enter-CONTINUE）+ Ghidra 平坦地址与 objdump 线性反汇编（`analysis/objdump-obj1-2026-12-02.txt`，79703 行）指令级定位。

## 1. 基线结论（实测，全部有截图/MD5 为证）

### 1.1 菜单结构

- 3 项，上下排列：START / LOAD / CONTINUE（y=164/173/182，x=129）。
- 初始选中 START。选中态精灵为暖色（偶数条目），未选中为蓝色（奇数条目）。
- 精灵映射（像素合成证实，见 §4）：START e1/e2、LOAD e3/e4、CONTINUE e5/e6（奇数=未选中，偶数=选中）。

### 1.2 导航：循环，回绕（双向证实）

| 步骤 | 按键 | 结果（截图 MD5） |
|---|---|---|
| 初始 | — | START（`51c2b649…`） |
| 1 | Down | LOAD（`487d9a16…`，与 F0 基线 LOAD 图相同） |
| 2 | Down | CONTINUE（`5657543b…`） |
| 3 | Down | START（`51c2b649…`）——**回绕** |
| 4 | Up | CONTINUE（`5657543b…`）——**回绕** |
| 5 | Up | LOAD（`487d9a16…`） |
| 6 | Up | START（`51c2b649…`） |

即三项循环链表：Down 为 START→LOAD→CONTINUE→START；Up 反向。无“顶到底部停住”行为。

### 1.3 确认键：Return 与 Space 等价

- Return 与 Space 均确认当前选中项（Run A 的 Space 与 Run B 的 Return 在 START 上均进入同一新游戏地图）。
- 字母键 `a`、方向键 Left/Right 在标题上**无任何反应**（截图 MD5 保持 `51c2b649…`）。
- Escape 在标题上**无任何反应**：不退出游戏、不换画面（进程与窗口仍在，日志无 Release；早先一次“进程消失”是 `pgrep -a dosbox` 误判——进程名是 `ld-linux-x86-64.so.2`，须用 `pgrep -af dosbox-x`）。

### 1.4 Enter 各选项去向（只记录画面，不实现后续逻辑）

| 选项 | Enter 后结果 | 后续画面 | 归属 |
|---|---|---|---|
| START | 开始新游戏，直接进入第一张地图（红地毯大厅，蓝发主角在毯底）+ 开场脚本：主角自动上行至王座前，约 10 秒后弹出带立绘的中文对话窗 | 地图 + 脚本演出 | F4（地图/移动）+ F6（对话） |
| LOAD | 4 槽存档列表屏（静态，+1.5s 与 +8s 同 MD5 `e1e8e167…`）：1) 第三章…途中，2) 第四章 塞拉村前，3) `<< 無儲存記錄 >>`，4) `<< 無儲存記錄 >>` | 存档列表 | F9（存档/读档） |
| CONTINUE | 直接读档进入野外地图（草地+树林，4 人小队，左下框 `A +05 / D +00` + 缩略图；+1.5s 与 +8s 仅主角上方一小标记闪烁差异，疑似待机动画） | 野外地图 | F4 + F9 |

- 未证实：CONTINUE 读的是 2 个有效存档槽中的哪一个（属 F9 划界）。
- 附带发现：开始新游戏会重写副本内 FD2.TMP（Run A 后 mtime 变化但内容 SHA256 不变 `9bce91a0…`）；读档（Run D 后）FD2.TMP 内容变化（SHA256 `441ab4c1…`）；FD2.SAV 全程未动（`1ed49d72…`，2002-02-01）。原版未动。
- Run A 中 `a`/Left/Right 后主角“上移”实为开场脚本自动行走，非按键移动（Run B 无键 +12s 同样走到毯顶并弹出对话窗）。

### 1.5 基线时序

- 标题到达时间：Run A 约 35s、Run B/C/D 约 45s（无键等待；片头时序波动已知，见 F0）。`wait_title.sh` 以标题截图 MD5 匹配判定到达，超过 8 次轮询（约 80s）后按 Return 逐场景推进片头。
- 标题帧在测试窗口内（约 1 分钟）稳定，MD5 不变。

## 2. 键盘输入路径（已定位，端到端）

### 2.1 结论总览

键盘输入**不走**直接端口 0x60/0x64 轮询，**不走** DPMI INT 31h AX=0300；路径为：**BDA 键盘缓冲轮询（kbhit）→ C 库 int86 经跳板表执行 INT 16h AH=0x10 读键**。轮询（polling），非中断驱动。

### 2.2 轮询原语：kbhit / kbflush（BDA 直接读写）

| 函数 | 地址 | 行为（指令级） |
|---|---|---|
| `kbhit` = FUN_00010620 | 0x10620–0x10651 | `return *(u16*)0x41A != *(u16*)0x41C`（BDA 键盘缓冲头/尾指针，平坦寻址，DS 基址 0）。17 处调用（游戏代码内） |
| `kbflush` = FUN_0004e381 | 0x4e381–0x4e38f | `*(u16*)0x41C = *(u16*)0x41A`（清空键盘缓冲）。约 70 处调用，每次等待输入前调用 |

- 排除端口轮询：IN/OUT 全量清单仅 11 处（函数内）：PIT 0x43/0x40、DX 变量端口（0x3DA 回扫、0x3C8/0x3C9 调色板、通用 `outp` 助手 FUN_00037ae5）、`0x4de05 in $0xb`（已知的线性扫描失同步疑似误报，REA §7.3）。无任何 `IN 0x60/0x64`。
- 同款 BDA 直接读：计时用 `*(u16*)0x46C`（BDA 定时滴答），数十处；回扫等待 FUN_0003f1ed 读 BDA 0x40:0x63。

### 2.3 读键：INT 16h AH=0x10，经跳板表（非 DPMI AX=0300）

调用链（游戏等待键原语 FUN_00011aa8 内，见 §2.4）：

```
FUN_00011aa8 (wait_key)
  → kbhit FUN_00010620               # 轮询 BDA
  → int86 FUN_000370f0 (intno=0x16, inregs/outregs=&regs, regs.AH 预置 0x10)
    → FUN_0003da76 (段修正 → 分派)
      → FUN_00046870 (跳板调用器；objdump 在 0x4686f 处失同步 1 字节，实际入口 0x46870)
        → FUN_000468a7 (lea 3*intno + 0x36948；CS 基址 0x10000 → 跳板表项；装载 REGS)
          → 跳板 0x4698a: int $0x16; ret   # 0x46948 + 3*0x16；全二进制唯一的 int 0x16
            → DOS/4G 反射到实模式 BIOS INT 16h AH=0x10 → 扫描码回于 outregs.AH
```

- 跳板表：0x46948 起，`int N; ret`（3 字节/项，N=0–255 全覆盖）；分发器 FUN_00046915（EAX=中断号，EDX=REGS 结构指针）仅 1 处直接调用者（0x468d3，位于 FUN_000468cb 内）。
- DPMI INT 31h AX=0300 包装器 FUN_000382e9 → FUN_0003f113（`mov $0x300,%eax; mov $0x66,%ebx; int $0x31`，即模拟实模式 INT 66h）：约 30 处调用**全部在运行库区 0x3f950–0x443d0**，游戏代码不直接调用——与键盘无关。任务假设中的“DPMI 跳板 INT 16h”路径被证伪（键盘走上述跳板表直达 INT 16h，不经 DPMI AX=0300）。
- 函数体内无直接 `int 16h/10h/33h`（复核 REA §7.3；F2 报告的纠正仍然成立：跳板表里三者都存在）。

### 2.4 等待键原语（共享，动画 + 计时）

- FUN_00011aa8（0x11aa8–0x11b47，160 字节）：“等待键（带调色板动画）”：
  ```
  for (;;) {
      if (kbhit()) break;
      palette_cycler();                    // FUN_0004e31c
      tick = *(u16*)0x46C;                 // BDA 计时
      if (tick != lastTick) { lastTick = tick; FUN_00011cac(0); }  // 动画帧
  }
  regs.AH = 0x10; int86(0x16, &regs, &regs);
  code = regs.AH;                          // 扫描码（0x3a8e 字节）
  if (code == 0xE0 || code == 0x52) code = 0x1C;
  if (code == 0x53) code = 0x01;
  return code;
  ```
  唯一调用者：FUN_000117e7（0x117f3，地图实体循环函数内）。
- 同款循环另有：FUN_00017898（0x17898–0x179d4，地图等待键：kbhit + cycler + BDA 0x46C 计时 + 地图绘制，同一归一化逻辑）、FUN_00016c57、FUN_00012dac、FUN_00019953、FUN_0001b1e7（地图方向分派，见 §3.2）、FUN_0001e5c0（0x1e5c0–0x1e610，限时等待键：参数为 tick 数，主循环 FUN_00019df7 以 10 tick 步进调用）。
- 归一化语义**未完全证实**：`{0xE0, 0x52} → 0x1C（Enter）、0x53 → 0x01（Esc）` 的字节级含义（0x3a8e 为 outregs.AH=扫描码时，0xE0 不是合法扫描码；0x52/0x53 为小键盘 Insert/Delete 扫描码，游戏可能将其分别映射为确认/取消）。恢复条件：DOSBox-X 调试器 BPINT 16 下按小键盘 Insert/Delete/Enter 观察返回的 AX，或核对 0x370f0/0x46870 的 REGS 结构布局。不影响 F3 实现（SDL 侧直接取扫描码，映射表按 §3.1）。

### 2.5 按键码表（证实）

游戏逻辑比较的扫描码（数十处 `cmp $0xNN,%eax`，EAX 为等待键原语返回值）：

| 键 | 扫描码（PS/2 Set 1） | 标题行为 |
|---|---|---|
| Up | 0x48 | 选中项上移（回绕） |
| Down | 0x50 | 选中项下移（回绕） |
| Left | 0x4B | 无反应（标题） |
| Right | 0x4D | 无反应（标题） |
| Enter | 0x1C | 确认 |
| Space | 0x39 | 确认（与 Enter 等价） |
| Esc | 0x01（返回 1 的路径，见 §2.4） | 无反应（标题） |

地图侧另有方向状态全局 `[0x3c57]`：0=上、1=左、2=右、3=下（8 向扩展时 ±4），属 F4。

## 3. 菜单状态机

### 3.1 行为规格（基线证实，移植版按此实现）

```
state ∈ {0=START, 1=LOAD, 2=CONTINUE}，初始 0
Down  → state = (state + 1) % 3；重绘（选中精灵换为对应偶数条目）
Up    → state = (state + 2) % 3；重绘
Enter / Space → action(state)：START=开始新游戏，LOAD=存档列表，CONTINUE=读档
Escape / 字母 / Left / Right → 无操作（状态与画面不变）
```

- 每次按键后重绘整个标题帧（背景 e0 + 三精灵按选中态二选一）；静态帧与原版逐像素一致（容差 0，见 §4）。
- F3 验收边界：移植版只实现“菜单导航与选择响应”——Enter 后打印所选动作并退出标题循环（目标流程属 F4/F9，不在 F3 实现）。验收时比较：每步选中项与帧像素（与原版一致）+ 最终动作与原版去向一致。

### 3.2 原版状态机函数：未精确定位（已排除候选，见下）

- 已定位的共享原语（§2.4）是各场景等待键循环的公共部件；标题菜单循环本身未在反汇编中单独 pin 出。
- 已排除的候选：FUN_00010652（片头场景图绘制，按全局 `[0x3c03]` 选场景）、FUN_00017898 / FUN_0001b1e7 / FUN_000115b6（地图方向/移动分派；`[0x3c57]` 为地图方向态）、FUN_000117e7（地图实体循环）、FUN_0001e5c0（限时等待键）、FUN_00010620/FUN_0004e381（kbhit/kbflush 原语本身）。
- 最可能的上层容器：FUN_00019df7（0x19df7–0x1a30b，1300 字节；调用 init FUN_00010010 与存档 `push FD2.SAV` ×3，REA §7.5 最强存档候选）或其调用的 FUN_00025ebb（另一 init 调用者）。恢复条件：DOSBox-X 调试器下在标题显示时对 wait-key 原语（0x11aa8/0x16c57/0x17898）下断点，追踪调用栈；或对标题精灵 blit 调用（FUN_0004e98d）下条件断点。
- 不阻塞 F3：行为已由基线完全确定；移植版状态机按 §3.1 实现，验收以重放一致性为准。

## 4. 标题合成（复核，CONTINUE 态新增证实）

- 背景 TITLE.DAT e0（320x200）+ 精灵 @ (129,164/173/182)，精灵 written 掩码 blit（F2 格式 FUN_0004e98d）。
- START 选中：e2/e3/e5；LOAD 选中：e1/e4/e5（F2 已证实，64000/64000）。
- **CONTINUE 选中：e1/e3/e6——本次新增证实**：Python 合成（`verification/f3-title/synth_continue.py`，掩码 blit + FDOTHER e8 调色板）与原版 Run A Down-Down 后原生帧比较 **64000/64000，0 差异**（`title-continue-synthesized-320x200.png` vs `runA-nav-continue-native-320x200.png`）。
- LOAD 原生帧复核：Run A Down 后原生帧与 F2 的 LOAD 参考帧 **64000/64000 一致**（提取脚本 `verification/f3-title/extract_native.py` 的口径验证）。

## 5. 与 F4/F9 的划界

- F3 只验收：菜单导航（Up/Down 回绕）、按键响应（Enter/Space 确认、Escape/字母/左右无反应）、选中帧像素、Enter 动作与原版去向一致（以动作记录为准）。
- 进入后续流程的画面只记录、不实现其游戏逻辑：START 后的开场脚本与地图（F4/F6）、LOAD 后的存档列表及选槽读档（F9）、CONTINUE 后的读档进图（F4/F9；读哪一槽未证实，属 F9）。
- FD2.TMP 的写行为（新游戏重写同内容、读档改写内容）已记录在案，供 F9 参考；F3 不实现存档读写。

## 6. 证据路径

| 内容 | 路径 |
|---|---|
| 本报告 | `~/workspace/fd2_x86/verification/f3-title/F3-ANALYSIS.md` |
| 工作日志 | `~/workspace/fd2_x86/logs/2026-12-02-f3-title.log` |
| 基线截图（Run A–D） | `~/workspace/fd2_x86/verification/f3-title/run{ A-nav, A-other, B-other, B-esc, B-enter-start, C-load, D-cont }*.png` |
| 原版配置 | `~/workspace/fd2_x86/verification/f3-title/dosbox-fd2-f3.conf` |
| 等待标题脚本 | `~/workspace/fd2_x86/verification/f3-title/wait_title.sh` |
| 按键+截图脚本 | `~/workspace/fd2_x86/verification/f3-title/key_steps.sh` |
| 截图→原生帧提取 | `~/workspace/fd2_x86/verification/f3-title/extract_native.py` |
| CONTINUE 合成 | `~/workspace/fd2_x86/verification/f3-title/synth_continue.py`、`title-continue-synthesized-320x200.png` |
| 调用映射脚本 | `~/workspace/fd2_x86/verification/f3-title/map_calls.py` |
| DOSBox 日志 | `~/workspace/fd2_x86/logs/dosbox-f3-run{A,B,C,D}.log` |
| 反汇编依据 | `~/workspace/fd2_x86/analysis/objdump-obj1-2026-12-02.txt`、`analysis/ghidra-functions-2026-12-02.txt` |
