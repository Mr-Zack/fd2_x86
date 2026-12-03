# FD2 REA + Ghidra 重新分析报告 — 2026-12-02

- 目标：`goal_321d7efa3cab`（FD2 原生移植，Linux x86_64 C++17/SDL2）
- 移植目录：`~/workspace/fd2_x86`；原版（只读）：`~/workspace/fd2`
- 输入文件：`~/workspace/fd2/FD2.EXE`，509158 字节，SHA256
  `8f4fdf4a86826b9e6a45a9464d30f313c2506febc67162d4a349094d566cb96b`
  （与 `docs/PLAN.md` 记录一致）
- 方法：全部从头重新验证；旧分析只当待验证线索。原版未做任何写入。
- 约束遵守：未发邮件；未写 C++；未做基线截图。

## 0. 结论总览（旧线索逐项验证）

| # | 旧线索 | 本次验证 | 结论 |
|---|---|---|---|
| 1 | LE 头偏移 0x27acc | 文件 0x27acc 处确为 `LE` 签名头；CPU=2 (80386)、页大小 0x1000、3 对象、EIP=0x2ccb4 等字段自洽；另两处 `LE\0\0`（0x6b668、0x786b0）不解析为合法头 | **证实** |
| 2 | 代码页起 0x36014 | 0x36014 + 70×0x1000 + 1234（末页字节数）= 509158 = 文件大小，精确相等；页表 71 项均为 `(i+1)<<16`（顺序页） | **证实** |
| 3 | 入口 CS=1 / EIP=0x2ccb4 | LE 头：初始 CS 对象 1，EIP=0x2ccb4（对象内偏移）；文件 0x62cc8 处为 `EB 78 jmp`，跳过 Watcom 版权串到 0x62d42 开始执行 | **证实** |
| 4 | 模块名 f2 | 常驻名字表（LE+0x228）第一项：长度 2，`f2`，序号 0 | **证实** |
| 5 | 入口为 Watcom `_cstart_` | 入口反编译：INT 21h AH=30h 取 DOS 版本、判 `DX`/`CB` 扩展器签名、`no87=` 环境变量扫描、BSS 清零、调用 0x460ea/0x4609b/0x4612d、INT 21h AH=4Ch 退出；入口前有 `WATCOM C/C++32 Run-Time system. (c) Copyright by WATCOM International Corp. 1988-1993. All rights reserved.` 字符串 | **证实** |
| 6 | Ghidra 曾导出 511 函数 | 本次 Ghidra headless（32 位，方法见 §5）得 **710 函数**；两次独立运行（修正前后）结果完全一致。旧 511 的方法未知，无法复现 | **未证实**（计数不符；旧方法未知） |
| 7 | Ghidra 曾导出 205 字符串 | 本次得 **205 个已定义字符串**（与旧数精确一致） | **证实** |
| 8 | `_cstart_` 末尾调用 0x460ea / 0x4609b / 0x4612d | 三处调用点确在 `_cstart_` 内：Ghidra 0x3ced5→0x460ea、0x3cedc→0x4609b、0x3cf07→0x4612d；三地址均为函数入口 | **证实** |

新增证实的关键事实：

- MZ 头是标准 DOS MZ（512 字节头，78 个重定位项），0x3c 处不是 `e_lfanew`（该 MZ 早于 PE，0x3c 起是重定位表项），LE 偏移不在 MZ 头中，需扫描定位。
- LE 数据页共 71 页：obj1（代码）63 页、obj2（数据）4 页、obj3 4 页；页表项为 4 字节 DWORD `(页号)<<16`。
- 修正记录（fixup）共 8010 条已解析：目标 obj2 6800 条、obj1 893 条、obj3 266 条；绝对地址经修正后才为真线性地址（见 §4）。
- 绝对地址 `[0x27d8]`、`[0x2818]` 等经修正记录证实为 obj2 内偏移（真线性地址 0x527d8、0x52818），不是低端 DOS 内存地址。
- Miles Sound System（AIL）音频库：大量 `AIL_*` 调试字符串 + `FDMUS.DAT` + `DIG.INI`/`MDI.INI`。
- 存档文件名 `FD2.SAV`（9 处）、`FD2.TMP` 在 obj2 数据区；经修正记录证实，多函数以 `push` 引用（见 §7）。
- VGA 调色板写函数（端口 0x3C8/0x3C9）与垂直回扫等待函数（读 BDA 0x40:0x63 + 轮询状态端口 bit 3）已定位（见 §7）。
- PIT 定时器编程函数（端口 0x43/0x40）已定位（见 §7）。

## 1. 环境核实

- `rea doctor --provider ghidra --json`：`healthy=true`（`environment_healthy=false` 仅因 Hopper/IDA/JADX/Kuna 与 REA skill 未配置，与本次任务无关）。
  - REA 7.0.0（`/usr/bin/rea`），Node v24.22.1；JDK 25.0.5.1（`JAVA_HOME=/usr/lib/jvm/java-25-openjdk-amd64`）；
    Ghidra 12.2（`GHIDRA_INSTALL_DIR=/home/hatch/workspace/tools/ghidra_12.2_PUBLIC`）；Ghidra headless、原生反编译器、Java 检查全过。
  - 输出：`analysis/rea-doctor-2026-12-02.json`。
- 注意：本 shell 默认未导出 `JAVA_HOME`/`GHIDRA_INSTALL_DIR`（启动时为空），本次所有命令均在命令内显式导出。
  另见启动检查 `logs/2026-12-02-startup-check.log`（平行工作，非本次写）。
- `rea --help` 输出：`analysis/rea-help-2026-12-02.txt`（246 行）。

## 2. MZ / LE 头核实

### 2.1 MZ 头（文件 0x0）

| 字段 | 值 |
|---|---|
| 签名 | `MZ` |
| e_cblp / e_cp / e_crlc | 164 / 122 / 78（重定位项数） |
| e_cparhdr | 32 段 = 512 字节头 |
| e_minalloc / e_maxalloc | 1 / 0xFFFF |
| e_ss / e_sp | 0x121 / 0x340 |
| e_ip / e_cs | 0x2372 / 0x01BD（16 位 stub 入口） |
| e_lfarlc | 0x1E（重定位表偏移） |

0x3c 处 4 字节为 `00 00 B4 09`，是重定位表中的一对段:偏移项，**不是** `e_lfanew`。该 MZ 无 LE 指针字段；LE 头靠扫描定位，唯一自洽者为 0x27acc。

### 2.2 LE 头（文件 0x27acc）

| 字段（LE+偏移） | 值 | 说明 |
|---|---|---|
| 签名 +0x00 | `LE` | |
| 字节序/字序 +0x02/+0x03 | 0 / 0 | 小端 |
| 格式级 +0x04 | 0 | |
| CPU +0x08 | 2 | 80386 |
| 目标 OS +0x0A | 1 | |
| 模块版本 +0x0C | 0 | |
| 模块类型 +0x10 | 0x200 | |
| 页数 +0x14 | 71 | |
| 初始 CS 对象 +0x18 | 1 | |
| EIP +0x1C | **0x2ccb4** | 对象 1 内偏移 |
| 初始 SS 对象 +0x20 | 2 | |
| ESP +0x24 | 0x56b0 | |
| 页大小 +0x28 | 0x1000 | |
| 末页字节数 +0x2C | 1234 | |
| fixup 段大小 +0x30 | 0xe1ba | 见 §2.4 偏差说明 |
| loader 段大小 +0x38 | 0xe325 | 见 §2.4 偏差说明 |
| 对象表偏移 +0x40 | 0xc4 | 文件 0x27b90 |
| 对象数 +0x44 | 3 | |
| 页表偏移 +0x48 | 0x10c | 文件 0x27bd8 |
| 资源表偏移 +0x50 | 0x228 | 资源数 0 |
| 常驻名字表偏移 +0x58 | 0x228 | 首项 `f2` |
| 入口表偏移 +0x5C | 0x22e | 仅 1 字节 0x00（空表） |
| fixup 页表偏移 +0x68 | 0x22f | 文件 0x27cfb（见 §2.3） |
| fixup 记录表偏移 +0x6C | 0x34f | 文件 0x27e1b（见 §2.3） |
| 自动 DS 对象数 +0x94 | 2 | |
| 其余（+0x60/+0x64/+0x70/+0x74/+0x78/+0x7C/+0x80…） | 见原始输出 | 部分字段与文件内容不符，见 §2.4 |

原始解析输出：`analysis/le-header-2026-12-02.txt`、`analysis/le-header2-2026-12-02.txt`。

### 2.3 对象表与页表

对象表（文件 0x27b90，3 项，每项 24 字节）：

| 对象 | 虚拟大小 | 重定位基址 | 标志 | 页表起始项 | 页数 |
|---|---|---|---|---|---|
| 1（代码） | 0x3ef29 (257833) | 0x10000 | 0x2045（可读+可执行，32 位） | 1 | 63 |
| 2（数据/栈） | 0x56b0 (22192) | 0x50000 | 0x2043（可读+可写，32 位） | 64 | 4 |
| 3（数据） | 0x34d2 (13522) | 0x60000 | 0x2043（可读+可写，32 位） | 68 | 4 |

页表（文件 0x27bd8，71 项，每项 4 字节 DWORD）：第 i 项恒为 `(i+1)<<16`（低 16 位全 0），即页按顺序存放、无压缩/零页。
数据页区：文件 `[0x36014, 0x7c4e6)`，70 个整页 + 末页 1234 字节，恰好填满文件（0x36014 + 70×0x1000 + 1234 = 0x7c4e6 = 文件大小）。
因此对象 1 文件偏移 = 0x36014 + 对象内偏移；对象 2 文件偏移 = 0x75014 + 对象内偏移；对象 3 文件偏移 = 0x79014 + 对象内偏移。

### 2.4 未证实 / 存疑的头字段（诚实记录）

- **LE+0x80 字段读作 0x10e00**：按常规 LE 版式该位置应为“数据页偏移”，但 0x10e00 落在 16 位 DOS stub 区（该处字节确为 16 位 stub 代码），且与 §2.3 精确算术矛盾。故该字段的版式对应关系存疑——可能本 Watcom DOS/4GW 变体的头版式与常规表差一位，或该字段另有含义。**数据页起于 0x36014 本身不受影响**（算术精确证实）。
- **LE+0x6C 后字段**：`imp_mod_off=0x34f` 指向的区域实为修正记录（7 字节记录模式），不是模块名表；`imp_mod_size` 与 `imp_proc_size` 同为 0xe3e8，不可信。0x6C 之前（至 0x68）的字段与文件内容吻合；0x70 之后字段的版式对应关系未证实。
- **fixup/loader 段大小**：fixup 段 0xe1ba、loader 段 0xe325 与实测区间有数十字节偏差（修正记录区实测从 0x27e1b 至 0x36014 共 0xe1f9 字节；loader 段自 0x27cfb 起算 0xe325 得到 0x36020，比数据页起点多 12 字节）。不影响代码分析，记为未解决的小偏差。
- **修正记录解析残留**：8010 条记录中 51 条为 type 0（目标对象 0/253 各 1 条混杂），未完全解释；其余 7959 条解析自洽（见 §4）。

## 3. 入口与 `_cstart_`

- 入口（LE EIP，对象 1 内偏移 0x2ccb4）：文件 0x62cc8，Ghidra 平坦地址 0x3ccb4。
  字节：`EB 78`（`jmp +0x78`）→ 跳过 0x62cca 起的 Watcom 版权串 → 落在 0x62d42（Ghidra 0x3cd2e）。
- 版权串（文件 0x62cca，对象 1 内偏移 0x2ccb6）：
  `WATCOM C/C++32 Run-Time system. (c) Copyright by WATCOM International Corp. 1988-1993. All rights reserved.`
  （注：该串未进入 Ghidra“已定义字符串”列表，见 §5 覆盖缺口。）
- 0x3cd2e 起（Ghidra 反编译 `thunk_FUN_0003cd2e`，函数体 0x3cd2e–0x3cee0，435 字节）：
  `STI; AND ESP,0xFFFFFFFC; MOV EBX,ESP; MOV [0x2818],EBX; MOV [0x2804],EBX; MOV AX,0x24; MOV [0x2810],AX; MOV EBX,0x50484152 ("RAPH"); XOR EAX,EAX; MOV AH,0x30; INT 0x21`（取 DOS 版本）；
  判 `AX==0x4458`（"DX"，DOS/4GW）/`AX==0x4243`（"CB"，CauseWay 系）分支；
  扫描环境块找 `no87=`；BSS 区（0x39ec 起 0x331 个 DWORD）清零；复制命令行到 0x46b0 起的缓冲。
- 尾部调用序列（文件偏移→Ghidra 地址；反汇编与交叉引用双重确认）：
  - 文件 0x62ee9（Ghidra 0x3ced5）：`call 0x460ea`
  - 文件 0x62ef0（Ghidra 0x3cedc）：`call 0x4609b`
  - 文件 0x62ef5（Ghidra 0x3cee1）：`jmp 0x62f1a`（跳过一段打开文件写串的备用块，文件 0x62ef7–0x62f19）
  - 文件 0x62f1a（Ghidra 0x3cf06）：`push eax; call 0x4612d; pop eax; mov ah,0x4c; int 0x21`（退出）
- 调用链补完：
  - `FUN_0004609b`（0x4609b–0x460e9，79 字节）以 2 参数调用 `FUN_00025bf4`（0x25bf4–0x25eba，711 字节；唯一调用点在 0x460dc），随后 `push eax; jmp 0x3713c`。
  - `FUN_0003713c`（0x3713c–0x37164，41 字节）：经由指针 `[0x27d8]`、`[0x27dc]`、`[0x27e0]` 调用退出处理（修正后为 obj2 偏移，见 §4），再 `call 0x3cee1` 返回 `_cstart_` 的 `call 0x4609b` 之后。
  - 因此实际流程：`_cstart_` → 0x460ea（初始化表）→ 0x4609b（调 main 包装）→ 0x25bf4（main 候选）→ 0x3713c（退出跳板）→ 回 `_cstart_` → 0x4612d（终止表）→ INT 21h AH=4Ch。
- 入口反编译全文：`analysis/ghidra-entry-2026-12-02.txt`。

### 3.1 三个关键函数

| 地址 | 大小 | 语义（反编译+反汇编） | 证据 |
|---|---|---|---|
| 0x460ea | 67 字节 | 初始化表执行器：遍历 0x39b0–0x39e0 的 8 条 6 字节记录 `{标志, 优先级, 函数指针 u32}`，每次挑未执行（标志≠2）中优先级最低者调用，执行后标志置 2，循环至全部执行。Watcom 静态初始化表（XI/XE 风格） | 反编译全文见 `analysis/ghidra-targets-2026-12-02.txt`；交叉引用仅来自 0x3ced5 |
| 0x4609b | 79 字节 | 调 main 桩：读 `[0x281c]`（栈大小类变量），调 0x4670c、0x49acd，`push [0x4628]; push [0x462c]; call 0x25bf4; add esp,8; push eax; jmp 0x3713c` | 反汇编见同上；唯一调用点 0x3cedc |
| 0x4612d | 67 字节 | 终止表执行器：与 0x460ea 同构，遍历 0x39e0–0x39ec 的 2 条记录，挑优先级最高者调用并置标志 2 | 反编译见同上；唯一调用点 0x3cf07 |

## 4. 修正记录（fixup）与地址换算

- 修正页表：文件 0x27cfb（LE+0x22f），71 项 u32，首项 0，单调递增（仅第 67/68 项相等，为 0 记录页）。
- 修正记录表：文件 0x27e1b（LE+0x34f）起。记录格式：类型 1 字节（0x07）+ 标志 1 字节 + 源偏移 u16 + 目标对象 1 字节 + 目标偏移（标志 0x00 时 u16，共 7 字节；标志 0x10 时 u32，共 9 字节）。
- 解析结果：8010 条；标志 (7,0) 7067 条、(7,16) 892 条、(0,0) 51 条；目标对象分布 obj2 6800、obj1 893、obj3 266、obj0 50、obj253 1。
  解析脚本输出：`analysis/fixup-parse-2026-12-02.txt`。
- **换算规则（已用两处以上实例验证）**：代码中的绝对地址是修正前值（对象内偏移），加载时加目标对象基址：
  - 目标 obj1 → 真线性地址 = 0x10000 + 偏移（= Ghidra 平坦地址）
  - 目标 obj2 → 真线性地址 = 0x50000 + 偏移（Ghidra 平坦地址 = 0x4f000 + 偏移，低 0x1000）
  - 目标 obj3 → 真线性地址 = 0x60000 + 偏移（Ghidra 平坦地址 = 0x53000 + 偏移，低 0xD000）
- 验证实例：
  - `call *[0x27d8]`（0x3713c 内，页 39 源偏移 0x141）：修正记录（类型 7，obj 2，目标 0x27d8）→ 真地址 0x527d8。
  - `mov [0x2818],ebx`（`_cstart_` 内，页 44 源偏移 0xd36）：修正记录（obj 2，目标 0x2818）→ 真地址 0x52818。
  - `push $0x1b`（0x1006a，`FD2.SAV`）：修正记录（obj 2，目标 0x1b）→ 真地址 0x5001b。
  - `push $0x1a4d`（`FDOTHER.DAT`）、`push $0x1a43`（`FDTXT.DAT`）、`push $0x16f`（`FD2.SAV` 另一副本）：修正记录均为 obj 2，目标与字符串偏移一致。
  - 反例：`mov $0x3c8,%dx`（VGA 调色板端口，0x4e360 处）所在页无对应修正记录 → 0x3C8 是字面 I/O 端口，不是地址。
- Ghidra 平坦映射的后果：Ghidra 显示的绝对地址是修正前值；反编译中的 `_DAT_00002818` 等符号实际指 obj2 数据（真地址 0x52818）；指向 obj2/obj3 数据的引用在 Ghidra 中显示为小程序内偏移（如 0x27d8），需按上表换算。obj1 代码内的相对调用/跳转不受影响。

## 5. Ghidra headless 分析（32 位 LE 程序）

Ghidra 12.2 无 LE 加载器（安装内无 `LeLoader`），故用 BinaryLoader 加载数据页做平坦映像：

```
support/analyzeHeadless <ghidra-project> FD2 -import ~/workspace/fd2/FD2.EXE \
  -loader BinaryLoader -loader-baseAddr 0x10000 -loader-fileOffset 0x36014 \
  -loader-length 0x464D2 -loader-blockName LE_PAGES -processor x86:LE:32:default \
  -preScript EntrySetup.java -postScript DumpFD2.java \
  -scriptPath ~/workspace/fd2_x86/analysis/ghidra-scripts \
  -log analysis/ghidra-headless-2026-12-02.log -analysisTimeoutPerFile 1800
```

- 项目：`analysis/ghidra-project/FD2`（`FD2.gpr` + `FD2.rep`，新建，未用旧项目）。
- 块：`LE_PAGES`，`[0x10000, 0x564d1)`，287954 字节，r/w/x（与数据页区精确一致）。
- 预脚本 `EntrySetup.java`：在入口 0x3ccb4 反汇编并建函数 `_cstart_entry`（实为跳板，Ghidra 记为 `thunk_FUN_0003cd2e`），另标 obj1/obj2/obj3 平坦起点。
- 后脚本 `DumpFD2.java`：导出函数、字符串、块、入口反编译、三目标函数反编译、交叉引用。
- 脚本：`analysis/ghidra-scripts/EntrySetup.java`、`analysis/ghidra-scripts/DumpFD2.java`。
- 结果：**710 函数**，**205 已定义字符串**；分析耗时约 29 秒（另有导入/脚本时间，总计约 60 秒）。
- 两次运行一致性：第一次运行因 `-loader-length 287954` 被按十六进制解析（0x287954 = 2652500 字节，块尾补零），函数/字符串结果已移至 `analysis/run1-padded-length-bug/` 存档；修正为 `0x464D2` 后重跑，函数列表与第一次**完全一致**（710 个，diff 为空），字符串 205 个（第一次多出的 1 个 `SAMPLE`（0x56692）位于补零区，属长度 bug 的伪影，已排除）。

### 5.1 与旧数 511 的差异

710 ≠ 511。可能原因（均未证实）：旧方法未知（导入方式、分析器集合、Ghidra 版本均无记录）；本次为默认分析器全集 + 入口种子 + 平坦映像。函数体总字节 163956（obj1 共 257833 字节），分布遍及 obj1 全部 16 个 16KB 区（最少 8 个、最多 104 个），最小函数 2 字节（16 个 <8 字节，多为跳板），最大 3876 字节。不能排除少量误报（如数据区被识别为函数），但两次运行稳定、且 205 字符串精确复现，710 可作为当前方法的基线数。
函数列表：`analysis/ghidra-functions-2026-12-02.txt`（711 行含表头）。

### 5.2 字符串（205 个）

定义字符串列表：`analysis/ghidra-strings-2026-12-02.txt`。要点：

- DAT 文件名：`FDTXT.DAT`（0x50a43）、`FDOTHER.DAT`（0x50a4d）、`FDFIELD.DAT`（0x50a59）、`FDSHAP.DAT`（0x50a65）、`DATO.DAT`（0x50a70）、`FDMUS.DAT`（0x50a79）、`FIGANI.DAT`（0x51495）。
  （以上为平坦地址；真线性地址 = 平坦 + 0x1000，即 obj2 偏移 0x1a43 等。）
- `FDICON.B24`（多处）、`Out of Memory !!!`（多处）、`File not found %s!!!`、`Out of Memory at Load %s Number:%d!!`、`Sorry your password is wrong !!!`、`Stack Overflow!`、`RATIONAL DOS/4G`。
- Miles AIL 全套调试串（0x4f313 起约 150 条）：`AIL_startup()`、`AIL_shutdown()`、`AIL_install_DIG_driver_file(%s,0x%X)`、`AIL_install_MDI_driver_file(%s,0x%X)`、`AIL_allocate_sequence_handle`、`AIL_set_sequence_tempo/volume/loop_count`、`AIL_install_timbre`、`AIL_start_sample`/`AIL_set_sample_volume/pan/loop_count`、`AIL_register_timer`、`AIL_set_timer_period/frequency/divisor`、`AIL_delay(%d)`、`DIG.INI`/`MDI.INI` 相关串（`Unable to open file DIG.INI/MDI.INI`）、`Invalid XMIDI sequence`、`Out of timer handles`。
- 数学库串：`acosh`、`cotan`、`Domain error`、`Overflow range error` 等；`0123456789abcdefghijklmnopqrstuvwxyz`（0x46df4、0x46e9d）。
- **覆盖缺口**：Ghidra 已定义字符串未包含 Watcom 版权串（0x3ccb6，原始字节确认）与 `FD2.SAV`/`FD2.TMP`（obj2 数据区原始字节确认，文件 0x7502f 等 9 处 `FD2.SAV`、2 处 `FD2.TMP`）。即“205”仅为分析器已定义数，非文件中全部字符串。

### 5.3 反编译警告

`FUN_000406b0` 反编译时出现 `Unable to read bytes at ram:01000002 / ram:f4248403`、`Could not follow disassembly flow into non-existing memory`。该函数可能为误报函数或含有越界引用；不影响入口与关键函数结论，记为局限。

## 6. REA 分析

### 6.1 `rea inspect ~/workspace/fd2/FD2.EXE --provider ghidra`（出口 0，约 75 秒）

- REA 将文件识别为 `dos-mz`，用 Ghidra `MzLoader` + 语言 `x86:LE:16:Real Mode`（加载段 0x1000）分析，即**只分析了 16 位 MZ stub**，未进入 32 位 LE 程序。
- 结果：6 段（CODE_0/CODE_1/CODE_2/DATA/HEADER）、**306 程序、63 字符串**——均为 stub 的计数，**不可与 32 位程序的 710/205 混淆**。
- 输出：`analysis/rea-inspect-2026-12-02.json`（另有 `rea-inspect-2026-12-02.log`，仅含首次失败调用的报错）。

### 6.2 REA 对 32 位代码（raw-binary 方式）

因 REA 无 LE 目标格式，将对象 1 的 63 页（文件 0x36014 起 258048 字节）抽出为 `/tmp/fd2_obj1.bin`（SHA256 `041b51505815fb4a1731973599664049c4de2175d331dc231f4b5e6431d470af`；入口字节 0x2ccb4 处确为 `EB 78`），再分析：

```
rea analyze /tmp/fd2_obj1.bin --target-format raw-binary --architecture x86 \
  --entry-point 0x10000 --provider ghidra --format json
```

- 结果（出口 0，约 63 秒）：`BinaryLoader` + `x86:LE:32:default`，段 `ram [0x10000, 0x4f000)`，**476 程序、2 字符串**。
- 476 与 Ghidra headless 的 710 不同：REA 从 0x10000（填充区）而非真入口 0x3ccb4 出发，且未运行 Ghidra 的字符串定义分析器（仅得 2 串）。两者方法不同，计数不可直接比较。
- 输出：`analysis/rea-obj1-2026-12-02.json`。

### 6.3 REA CLI 限制（实测，非推测）

- `rea inspect` 不接受 `--evidence_output`（`Unknown flag`，出口 1）；`rea analyze` 对原生目标不接受 `--detail` / `--evidence_output`（`--detail requires the static JavaScript ASAR/directory analysis lane`，出口 1）。
- `--base-address` 仅与 `--architecture-variant`（ARM M-profile）联用；x86 raw-binary 时加载地址恒等于 `--entry-point`。因此无法同时指定“基址 0x10000 + 入口 0x3ccb4”，本次取入口 0x10000（基址正确、入口为填充区）作为折中，并记录于此。
- `rea list-procedures` / `rea decompile` 未单独跑（与 `analyze` 共用同一临时分析，结论已由 Ghidra 导出覆盖）。

## 7. 输入 / 计时 / 图形 / 音频 / 存档 候选函数

约定：地址均为 Ghidra 平坦地址（= 真线性地址，仅对象 1 内；对象 2/3 引用需按 §4 换算）。
证据分级：**证实** = 指令/端口/修正记录直接支持；**未证实推断** = 仅有间接线索（文件名引用、字符串、调用关系），未确认行为。

方法：Ghidra 函数边界 + objdump 全量线性反汇编归因（`analysis/objdump-obj1-2026-12-02.txt`，79703 行）+ 修正记录校验。
扫描输出：`analysis/io-scan-2026-12-02.txt`（INT/IN/OUT/REP 统计、INT 21h AH 启发值、文件名引用 v3）。

### 7.1 图形（证实 2 项）

| 函数 | 证据 | 结论 |
|---|---|---|
| `FUN_0004e31c`（0x4e31c–0x4e380，101 字节） | `mov $0x3c8,%dx; out %al,(%dx); inc %dx` 后循环 16 次、每次 3 字节（RGB）从 DS:ESI 表写入 0x3C9，起始索引 0xE0 递增；0x3C8 处无修正记录（字面端口） | **证实：VGA 调色板写函数**（写 16 项，起于索引 0xE0） |
| `FUN_0003f1ed`（0x3f1ed–0x3f229，61 字节） | `mov $0x63,%bx; mov $0x40,%eax; mov %ax,%ds; mov (%ebx),%eax`（读 BDA 0x40:0x63 = 视频控制器基址 0x3D4/0x3B4），`+6` 得状态口 0x3DA/0x3BA，`in (%dx),%al; test $0x8` 轮询 bit 3（垂直回扫位），按参数循环 | **证实：等待垂直回扫函数** |
| `FUN_00037ae5`（0x37ae5–0x37af0，12 字节） | `mov 0x8(%ebp),%edx; mov 0xc(%ebp),%al; out %al,(%dx)`——通用端口写助手（`outp`） | **证实：通用 outp 助手**（调用者未追踪） |
| `FUN_00010010`（0x10010–0x1061f，1552 字节） | 引用 `FDTXT.DAT`、`FDFIELD.DAT`、`FDSHAP.DAT`、`FDOTHER.DAT`、`FDICON.B24`、`FD2.SAV`、`FD2.TMP`（修正记录证实，见 §4）；被 0x1a251、0x26130 两处调用 | 未证实推断：资源加载/初始化大函数（具体分工未拆） |

### 7.2 计时（证实 2 项，推断 1 项）

| 函数 | 证据 | 结论 |
|---|---|---|
| `FUN_0003ebb4`（0x3ebb4–0x3ebe3，48 字节） | `cli; mov $0x36,%al; out %al,$0x43; out %al,$0x40`（低字节）`out %al,$0x40`（高字节）；分频值存 `[0x2bde]`（obj2）；按标志决定 `sti` | **证实：PIT 8253/8254 定时器编程函数**（模式 3，通道 0） |
| `FUN_0003e01d` / `FUN_000470b1` | INT 21h AH=0x2C（取时间）/ AH=0x2A（取日期），AH 值由紧邻的 `mov` 启发确认 | 证实：DOS 取时间/日期调用点；**未证实推断**：是否为游戏主计时（可能仅用于存档时间戳 `[%.02u:%.02u:%.02u.%.02u]` 格式串） |
| `FUN_00049c26`（0x49c26–0x49cf4） | INT 2Fh ×5、INT 31h（DPMI）、INT 21h AH=0x30（取 DOS 版本） | 未证实推断：DPMI/多路复用助手（AIL 定时器安装可能经此） |
| INT 1Ah | 函数体内未发现 INT 1A | 未证实：未定位 BIOS 计时中断调用 |

### 7.3 输入（未证实）

- 函数体内未发现 INT 16h（键盘）、INT 10h（视频 BIOS）、INT 33h（鼠标）调用。
  （方法局限：objdump 线性扫描可能在个别函数内失同步，如 `FUN_0004dda3` 内 `in $0xb,%al` 一处即疑似失同步误报，见下。）
- `FUN_0004dda3`（0x4dda3–0x4de49）的 `in $0xb,%al`：线性扫描在其体内失同步（后续字节多为 `add %al,(%eax)` 垃圾），Ghidra 指令流未独立核实 → **未证实，疑似误报**。
- 键盘/鼠标输入路径未定位。可能路径（均未证实）：经 DPMI INT 31h 模拟实模式中断、直接读 BDA 键盘缓冲（与 0x3f1ed 读 BDA 的手法同类）、或经 AIL/扩展器回调。

### 7.4 音频（库证实，调用点未证实）

- **证实**：音频库为 Miles Sound System（AIL）：约 150 条 `AIL_*` 调试字符串（`AIL_install_DIG_driver_file`、`AIL_install_MDI_driver_file`、`AIL_allocate_sequence_handle`、`AIL_set_sequence_tempo/volume/loop_count`、`AIL_install_timbre`、`AIL_start_sample` 等）、`Invalid XMIDI sequence`、`DIG.INI`/`MDI.INI`（原始字节在 obj2：文件 0x763e4、0x765c4）、`SAMPLE`。
- `FDMUS.DAT` 仅 1 处代码引用：`FUN_00025977`（`push`，修正记录待核）。
- 具体播放调用点（哪一函数调 `AIL_start_sequence`/`AIL_start_sample`）未映射 → **未证实推断**，需后续以 AIL 字符串交叉引用追踪。

### 7.5 存档读写（候选函数，有修正记录支撑）

`FD2.SAV`（obj2 偏移 0x1b 等 9 个副本）、`FD2.TMP`（偏移 0x5c、0x2bd）经修正记录证实的 `push` 引用分布：

| 函数 | 引用 | 说明 |
|---|---|---|
| `FUN_00019df7` | `push FD2.SAV` ×3（0x16f、0x17a、0x185 三个不同副本） | **最强存档候选**（同函数三次引用不同 SAV 串） |
| `FUN_00010010` | `push FD2.SAV`（0x1b）、`push FD2.TMP`（0x5c） | 资源初始化亦触存档/临时文件 |
| `FUN_00020c6f`、`FUN_00025ebb`、`FUN_0002968d`（×2）、`FUN_0002986f`、`FUN_0002ac7d`、`FUN_0002d80d`、`FUN_0001f894` | 各 `push FD2.SAV` 1–2 次 | 存档读写候选 |
| `FUN_00011019`、`FUN_00015f84`、`FUN_0001ceed`（×2）、`FUN_0002e95b`、`FUN_0002f7b6` | `push FD2.TMP` | 临时文件候选 |
| `FUN_0003d093`（448 字节） | INT 21h AH=0x3D（打开）、0x3E（关闭）、0x40（写）、0x3C（创建）共 7 处 | 文件 I/O 底层簇（打开/读/写/关闭/创建） |
| `FUN_0003d3e5`（473 字节） | INT 21h AH=0x42（寻址）+ AH=0x40（写）×3 | 文件寻址/写簇 |
| `FUN_0003cf9b`、`FUN_0003dce0` | INT 21h AH=0x3F（读） | 文件读簇 |
| `FUN_0003d79e` | INT 21h AH=0x48/0x49（分配/释放内存）+ INT 31h（DPMI） | DPMI 内存管理（Watcom 运行时） |

哪一函数是“保存”、哪一是“读取”，以及存档字段格式，均**未证实**（需追踪各 `push FD2.SAV` 后续的打开模式 `rb`/`wb` 与 AH=0x3D/0x3C 调用）。

### 7.6 其他 INT 21h 调用点（AH 启发值，43/45 处已确认）

`_cstart_`：AH=0x30（版本）、0x4A（改内存块）、0xFF00（查扩展器）、0x4C（退出）；
`FUN_0003cee3`：AH=0x3D01（打开）/0x40（写）；`FUN_0003cf06`：AH=0x4C；
`FUN_0003cf50`：AH=0x42；`FUN_0003d842`：1 处 AH 未确认；`FUN_0003dcf2`（0x3dce0 内）：AH=0x3F；
`FUN_0003ed6a`：AH=0x25（置中断向量）；`FUN_0003eda5`：AH=0x35（取中断向量）；
`FUN_0003fe5f`：AH=0x44（IOCTL）；`FUN_00046728`：1 处 AH 未确认；
`FUN_000467c5`：AH=0xED（启发值异常——DOS 无此功能号，可能为启发误 attribution，**未证实**）/ AH=0x4A ×2；
`FUN_00046d38`：AH=0x01；`FUN_00046d53`：AH=0x42/0x40；`FUN_00046dd0`：AH=0x41（删除文件）；
`FUN_0004d656`：AH=0x25 ×2（置中断向量）。

## 8. 阻塞与限制

1. **Ghidra 无 LE 加载器**：12.2 安装内无 `LeLoader`；本次用 BinaryLoader 平坦映像 + 手工修正记录换算绕过。后果：绝对地址需人工换算（§4）；obj2/obj3 在平坦映像中的地址与真线性地址有偏移（obj2 低 0x1000，obj3 低 0xD000）；反编译中的低地址符号（如 `_DAT_00002818`）实际指 obj2 数据。
2. **Ghidra headless `-process` + `-postScript` 失败**：两次尝试均报 `java.lang.IllegalArgumentException: invalid filename specified`（`HeadlessOptions.setRunScriptsNoImport`），无论脚本名带/不带 `.java` 后缀。I/O 扫描因此改用“Ghidra 函数边界 + objdump 线性反汇编归因”完成（§7 方法说明）；`ScanIO.java` 保留在 `analysis/ghidra-scripts/`，未成功运行。
3. **REA 的 LE 支持缺失**：`rea inspect` 只分析 16 位 stub；raw-binary 模式强制加载地址 = 入口地址，无法同时指定基址 0x10000 与入口 0x3ccb4。REA 的 476 程序 / 2 字符串与 Ghidra 的 710 / 205 计数不可直接比较。
4. **输入路径未定位**：未发现键盘/鼠标中断调用（§7.3）。
5. **旧 511 函数无法复现**：旧方法无记录；710 为当前方法的基线数。
6. **头字段小偏差**：§2.4 的三项（LE+0x80、0x70 后字段、fixup/loader 段大小）未解决，不影响代码分析。
7. 本次未做：C++ 编写、基线截图、DAT 内容验证（`analysis/DAT-VERIFICATION.md` 为平行工作，非本次产物）。

## 9. 证据路径索引

| 内容 | 路径 |
|---|---|
| 本报告 | `~/workspace/fd2_x86/analysis/REA-GHIDRA-2026-12-02.md` |
| 命令日志 | `~/workspace/fd2_x86/logs/2026-12-02-analysis-rea-ghidra.log` |
| REA doctor（JSON） | `~/workspace/fd2_x86/analysis/rea-doctor-2026-12-02.json` |
| REA help | `~/workspace/fd2_x86/analysis/rea-help-2026-12-02.txt` |
| REA inspect（EXE，16 位 stub） | `~/workspace/fd2_x86/analysis/rea-inspect-2026-12-02.json` |
| REA analyze（obj1 raw-binary） | `~/workspace/fd2_x86/analysis/rea-obj1-2026-12-02.json`（`.log` 为首次失败调用的报错） |
| LE 头解析 | `~/workspace/fd2_x86/analysis/le-header-2026-12-02.txt`、`~/workspace/fd2_x86/analysis/le-header2-2026-12-02.txt` |
| 修正记录解析 | `~/workspace/fd2_x86/analysis/fixup-parse-2026-12-02.txt` |
| Ghidra 项目（新建） | `~/workspace/fd2_x86/analysis/ghidra-project/FD2` |
| Ghidra 脚本 | `~/workspace/fd2_x86/analysis/ghidra-scripts/EntrySetup.java`、`DumpFD2.java`、`ScanIO.java`（未成功运行） |
| Ghidra headless 日志/输出 | `~/workspace/fd2_x86/analysis/ghidra-headless-2026-12-02.log`、`~/workspace/fd2_x86/analysis/ghidra-headless-stdout-2026-12-02.txt` |
| 函数列表（710） | `~/workspace/fd2_x86/analysis/ghidra-functions-2026-12-02.txt` |
| 字符串（205） | `~/workspace/fd2_x86/analysis/ghidra-strings-2026-12-02.txt` |
| 块信息 | `~/workspace/fd2_x86/analysis/ghidra-blocks-2026-12-02.txt` |
| 入口反编译 | `~/workspace/fd2_x86/analysis/ghidra-entry-2026-12-02.txt` |
| 三目标函数反编译 | `~/workspace/fd2_x86/analysis/ghidra-targets-2026-12-02.txt` |
| 入口/目标交叉引用 | `~/workspace/fd2_x86/analysis/ghidra-xrefs-entry-2026-12-02.txt` |
| obj1 全量反汇编 | `~/workspace/fd2_x86/analysis/objdump-obj1-2026-12-02.txt` |
| I/O 扫描 | `~/workspace/fd2_x86/analysis/io-scan-2026-12-02.txt` |
| 第一次运行（长度 bug）存档 | `~/workspace/fd2_x86/analysis/run1-padded-length-bug/` |
| obj1 原始抽出（/tmp，临时） | `/tmp/fd2_obj1.bin`（SHA256 见 §6.2；原版未动） |
| 计划 | `~/workspace/fd2_x86/docs/PLAN.md` |

## 10. 给后续工作的建议（未执行，仅记录）

- 以 `FUN_00019df7` 为起点追踪存档读写（确认 `rb`/`wb` 模式与 AH=0x3D/0x3C/0x3F/0x40 的配对），解析 `FD2.SAV` 字段。
- 以 `FUN_0004e31c`（调色板）、`FUN_0003f1ed`（垂直回扫）为起点追踪渲染路径；找 `INT 10h` 的等价物（可能经 DPMI INT 31h 或直接端口）。
- 以 AIL 字符串交叉引用定位 `AIL_start_sequence` / `AIL_start_sample` 调用点，对应 `FDMUS.DAT` 的播放。
- 键盘输入：排查 DPMI INT 31h 调用点（`FUN_0003d79e` 等）与 BDA 直接读取。
- 复核 `FUN_000406b0` 反编译警告与少量疑似误报函数；复核 710 vs 511 的差异来源（如用旧版 Ghidra 或不同分析器集重跑一次作对照——需先找到旧方法记录，目前没有）。
