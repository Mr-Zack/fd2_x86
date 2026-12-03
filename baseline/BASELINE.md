# FD2 基线采集报告（F0）

- 目标：goal_321d7efa3cab「FD2 原生程序移植」（Linux x86_64 C++17/SDL2）
- 日期：2026-12-02，时间均为北京时间（CST，UTC+8）
- 结论：**基线通过（带一项时序波动记录）**——两次启动均到达同一标题画面，标题截图逐字节相同（MD5 一致）；片头动画到达标题的 wall-clock 时间两次差异大（49 秒 vs 约 208 秒），见“可复现性”。
- 原版只读：全程未写 `~/workspace/fd2`；运行只用测试副本 `/tmp/fd2-baseline-copy/`。
- 未发任何邮件。

## 1. 环境与配置

| 项目 | 值 |
|---|---|
| 模拟器 | DOSBox-X 2024.03.01（Commit 02f36ba，Linux SDL2 64-bit），`/usr/bin/dosbox-x` |
| 启动方式 | `/lib64/ld-linux-x86-64.so.2 /usr/bin/dosbox-x -conf <配置>`（直接运行被 seccomp 拦，`Operation not permitted`） |
| 显示 | Xvfb `:99`，1024x768x24（PID 7049，启动前已在运行）；`DISPLAY=:99` |
| 音频 | PulseAudio 16.1 已安装；但本机无声卡，DOSBox-X 日志报 ALSA `cannot find card '0'` / `Unknown PCM default`，MT32 ROM 缺失，MIDI 设备 none——本次基线实际无声（见问题） |
| 机器 | `machine=svga_s3`，`memsize=16` |
| CPU | `core=auto`，`cycles=auto`（日志显示切到 max cycles） |
| 混音 | `rate=44100`，`nosound=false` |
| 声卡 | SB16，`sbbase=220`，`irq=7`，`dma=1`，`hdma=5` |
| 窗口 | `windowresolution=1024x768`，`output=surface`，`fullscreen=false`，`autolock=false` |
| DOSBox 窗口实测 | 640x417，位于 +192+184；日志 `match=(320,208)`，即游戏帧 320x208 经 2x 缩放显示（640x400 游戏区 + 约 17px 菜单栏 Main/CPU/Video/Sound/DOS/Capture/Drive/Help） |
| 测试配置 | `baseline/dosbox-fd2-test.conf`（基于 `~/workspace/dosbox-fd2.conf`，仅 mount 点由 `/home/hatch/workspace/fd2` 改为 `/tmp/fd2-baseline-copy`，其余逐行相同） |
| 原版 | `~/workspace/fd2`，48 文件；FD2.EXE 509158 字节，1995-07-07，SHA256 `8f4fdf4a86826b9e6a45a9464d30f313c2506febc67162d4a349094d566cb96b` |

## 2. 测试副本与初始存档

- 复制：`cp -a ~/workspace/fd2/. /tmp/fd2-baseline-copy/`（2026-12-02 18:26:02），48 文件，`diff -r` 与原版完全一致。
- 初始存档 FD2.SAV：22987 字节，修改时间 2002-02-01 15:11:06，SHA256 `1ed49d725b5efb667fb0a4c869b0a05b7a01aebca0f0b15ea61006550fe662af`——2002 年的旧存档，随原版一起复制而来，未在本基线中加载（只在标题菜单移动光标，未按确认键进 LOAD/CONTINUE）。
- FD2.TMP：207360 字节，修改时间 2026-12-02 10:11:52，SHA256 `9bce91a08c0e35519f9dccf907dbd80fd5c0812ed98e9bf4873719745153ea5d`（此前运行遗留，见 PLAN.md）。

## 3. 输入条件

- Run 1（18:26:11 启动）：启动后全程无键，直到标题出现；标题出现后按一次 `Down`（菜单光标 START→LOAD），截图；再按 `Ctrl+F9` 退出。
- Run 2（18:28:19 启动）：启动后无键等待 125 秒仍在片头；按 `Return` 一次、按 `Escape` 两次（每次只推进一个片头场景，未直达标题）；随后无键等待 40 秒，标题出现。退出同 Run 1。
- 按键方法：`DISPLAY=:99 xdotool key <键>`（直接发往当前聚焦窗口）；退出确认用鼠标点击。`xdotool windowactivate` 在无窗口管理器的 Xvfb 下失败（`_NET_ACTIVE_WINDOW` 不支持），改用 `xdotool windowfocus 0x20000b` 聚焦（见问题）。

## 4. 截图说明（全部为 `DISPLAY=:99` 下 `import -window root` 的 1024x768 PNG）

### Run 1（PID 13124）

| 文件 | 时间 | MD5 | 内容 |
|---|---|---|---|
| `2026-12-02_182625_startup-dark-intro.png` | 18:26:25（启动+14s） | `6aacbec9b5f8f79a87ad334178aa2b9d` | 启动过程：DOSBox 窗口内几乎全黑，仅零星微光像素（片头暗场/星空） |
| `2026-12-02_182644_intro-artwork.png` | 18:26:44（启动+33s） | `41938b3fc8b0579103f737a8bc668eb0` | 片头画：两名肌肉战士（蓝发持刀者与蓝甲大汉），蓝渐变背景 |
| `2026-12-02_182700_title-screen-start-selected.png` | 18:27:00（启动+49s） | `51c2b6490887e2b9ac75abaa72bd2c0f` | **标题画面**：火焰字 `FLAME DRAGON 2`，副标题 `LEGEND OF GOLDEN CASTLE`，菜单 START / LOAD / CONTINUE，START 被选中（两侧 ◉ 标记） |
| `2026-12-02_182710_title-screen-load-selected-after-Down.png` | 18:27:10 | `487d9a162f1d75ce14e60f63db7b87dc` | 可操作界面：按 `Down` 后光标移到 LOAD，证明标题菜单响应键盘输入 |

### Run 2（PID 13614，可复现验证）

| 文件 | 时间 | MD5 | 内容 |
|---|---|---|---|
| `2026-12-02_182838_run2-intro-red-frame.png` | 18:28:38（启动+19s） | `ca8e0f13a1f8b81f78dbe9dd28341bad` | 片头：黑底红纹 + 两侧白色波浪边框的动画帧（缓慢缩放/平移中） |
| `2026-12-02_182913_run2-intro-artwork-one-warrior.png` | 18:29:13（启动+54s） | `3c6626eaf0def772bab7774f1cc65b2b` | 片头画同一素材的不同取景：仅蓝发战士一人（画面在平移/缩放） |
| `2026-12-02_183041_run2-intro-medallion.png` | 18:30:41（启动+142s，Esc 后） | `86b8b8aae79cac22b8184bcb53784414` | 片头另一场景：金色圆徽/锁孔，带绿、红、蓝宝石，黑底居中 |
| `2026-12-02_183147_run2-title-screen-start-selected.png` | 18:31:47（启动约+208s） | `51c2b6490887e2b9ac75abaa72bd2c0f` | **标题画面，与 Run 1 的标题截图逐字节相同** |

Run 2 中间帧（未存入 baseline，仅存 /tmp）：18:28:58 红纹帧微变、18:29:41 红纹面具脸、18:30:24 红纹特写、18:30:35 Return 后红眼黑衣人、18:30:55 第二次 Esc 后回到红眼黑衣人场景——片头为多场景循环动画。

## 5. 可复现性

- **标题画面可复现：是。** 两次启动的标题截图 MD5 完全相同（`51c2b6490887e2b9ac75abaa72bd2c0f`，22499 字节），菜单项、选中态、排版一致。
- **片头时序不可复现（已记录波动）：** Run 1 无键 49 秒到标题；Run 2 无键 125 秒仍在片头循环，按 Return/Esc 各推进一个场景后又等 40 秒才到标题（总计约 208 秒）。片头在同一 wall-clock 偏移处画面不同（Run 1 +33s 是双人画，Run 2 +54s 是单人取景），说明片头动画按模拟时钟推进而非 wall-clock。
- 可能原因（未证实，仅记录）：`cycles=auto`（max cycles）下模拟速度随宿主负载变化；18:31 测得 load average 2.62（1.5 共享核 VM），Run 2 期间 DOSBox-X 占 CPU 约 30%（Run 1 曾达 60%）；音频设备缺失也可能影响与音乐同步的片头计时。F2 及以后做像素对比时应以标题画面等静态帧为准，勿以 wall-clock 偏移对齐片头动画。
- 两次运行的 DOSBox-X 日志均为 107 行、6489 字节，仅仿真周期计数不同（如 `Keyboard layout file auto not found` 处的周期数 2885077 vs 2778747），其余行相同。

## 6. 测试副本写了哪些文件（任务 6）

- **两次运行均未写任何文件。** 退出后 `diff -r ~/workspace/fd2 /tmp/fd2-baseline-copy` 仍完全一致；FD2.TMP、FD2.SAV 的大小、修改时间、SHA256 与复制前完全相同。
- 即：仅启动到标题、移动菜单光标、按键推进片头，不产生存档/临时文件写。FD2.TMP 的写入预计发生在进入游戏/存档等后续操作（F4/F9 时再验证）。

## 7. 原版未被改写验证（任务 6）

- FD2.EXE SHA256 仍为 `8f4fdf4a86826b9e6a45a9464d30f313c2506febc67162d4a349094d566cb96b`（与任务给定值一致）。
- FD2.SAV / FD2.TMP 的 SHA256 与修改时间（2002-02-01 / 2026-12-02 10:11:52）均未变；原版目录仍为 48 文件。
- 全程所有 DOSBox-X 运行的 mount 点均为测试副本，无任何命令以原版目录为工作目录写入。

## 8. 遇到的问题与退出码

1. **启动命令本身**：直接运行 `dosbox-x` 被 seccomp 拦（`Operation not permitted`），必须用 `/lib64/ld-linux-x86-64.so.2 /usr/bin/dosbox-x`（与 PLAN.md 一致）。
2. **exec 启动后台进程的报告**：两次用 `nohup`/`setsid` 后台启动时，exec 均报 `subprocess.output_drain_timeout`，但 DOSBox-X 进程本身正常运行（PID 13124 / 13614 经 `pgrep` 确认，窗口正常出现）。属启动器 wrapper 的管道问题，不影响运行。
3. **退出确认对话框**：`Ctrl+F9` 不直接退出，弹出 Tk 对话框 `Quit DOSBox-X warning`（“You are currently running a program or game. Are you sure to quit anyway now?”，Yes/No）。第一次点 Yes 时坐标算错（408,432，实际 Yes 按钮中心约 458,427，由对话框子窗口 `0x60000f` 83x31+417+412 推导），未点中；`Alt+Y` 也无效；最终以鼠标点击 (458,427) 退出。**后续退出请用：先 `xdotool windowfocus 0x20000b`，再 `Ctrl+F9`，等对话框出现后点 (458,427)。**
4. **焦点丢失**：Run 2 首次退出时 `Ctrl+F9` 无反应（焦点不在 DOSBox 窗口上），用 `windowfocus` 后恢复。`windowactivate` 在无 WM 的 Xvfb 下不可用，不要用。
5. **无声**：ALSA 无声卡（`cannot find card '0'`，`Unknown PCM default`）、MT32 ROM 缺失、MIDI 设备 none；本次基线未录到/听到任何音频。F8 音频验收需先解决音频后端（或明确在无声条件下验收画面部分）。
6. **日志 ERROR 行（良性，两次相同）**：`BIOS:Keyboard layout file auto not found` x2、`BIOS:INT15:Unknown call ax=BFDE` x2、`BIOS:INT15:Unknown call ax=BF01` x1——游戏正常运行，未见影响。
7. **退出码**：两次 DOSBox-X 均以后台方式启动（nohup/setsid），未通过 `wait` 捕获进程退出码；退出方式为 `Ctrl+F9` → 对话框点 Yes，退出后窗口消失、进程消失、日志末行均为 `LOG: Release`。此处记为“干净退出（退出码未捕获）”，不虚构退出码。

## 9. 证据索引

- 配置：`baseline/dosbox-fd2-test.conf`
- 截图：`baseline/2026-12-02_18*.png`（8 张，Run 1 四张 + Run 2 四张）
- 命令日志：`logs/2026-12-02-baseline.log`（每条含工作目录、命令、退出状态、输出位置）
- DOSBox-X 原始日志：`logs/dosbox-baseline-run1.log`、`logs/dosbox-baseline-run2.log`（各 107 行）
- 测试副本：`/tmp/fd2-baseline-copy/`（48 文件，与原版一致，未被写入）
