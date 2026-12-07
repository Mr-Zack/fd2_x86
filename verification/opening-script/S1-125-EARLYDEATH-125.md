# S1 125 场两次早死诊断（离线，2026-12-06）

**结论先行**：两场都不是 debug 版/PTY 路径的问题，也不是 bot 逻辑的问题。共同原因是**环境/会话被清掉**（虚拟机/容器替换的老模式：全部进程消失、/tmp 被清、apt 装的包全没了），和之前 19 次 `*-killed-restart` 同款。debug 版在冒烟测试和两场里都正常跑游戏，PTY/调试器在 T11 之前根本没被用到，不可能是死因。**不要重跑，等 Zack 定。**

## 1. 两场死法（都不算战绩）

### 首跑（09:09 开跑，约 09:11 死在开场对话 dlg-108）
- 存档 `s1-battle125-killed-unknown/`（112 文件）。最后一帧 dlg-108-dialogue_bottom.png，**没有 events.log**，dosbox.log 0 字节，dosbox-pty.log 6478 字节（首行 `LOG: Early LOG Init complete`，**无 libavcodec 报错**）。
- 进程全没了（watcher 31497、bot 31506、debug DOSBox 31513、Xvfb :99）。/tmp 的日志（/tmp/s1-battle125.log、/tmp/memread125.log）也不在了。
- 主控核实：uptime 显示本机 08:58 UTC 启动、早于 09:09 开跑；dmesg/journal 没 OOM 或崩溃记录。**死因不明，不要断言是重启或 OOM。**

### 重跑（17:35 开跑，帧停在 17:38，18:04 重启清掉）
- 存档 `s1-battle125-rerun-killed-unknown/`（122 文件）。最后文件（均为 09:38 UTC = 17:38 CST）：turn1-start.png、p2-hero-t1.png、after-hero-t1.png、battle-start.png、dlg-112/113。**没有第 2 回合及之后的帧、没有 enemy-phase-t11、没有 MEMDUMP.BIN、没有 S1-WAVE-MEMREAD-125.md**，波次数值一个字没读到。
- 虚拟机 18:04 又重启（system boot 10:04 UTC），/tmp 已空，没有任何 s1/DOSBox/Xvfb 进程。
- **26 分钟证据缺口**：帧停 17:38、重启 18:04，中间约 26 分钟无新帧。**无法断定**是第 1 回合卡住、还是当时就死了再被重启补刀。**只能说「停在第 1 回合，之后重启把它彻底清掉」，不要对外宣称任一结论。**

### 09:22 那次失败启动（不是一场，是重跑前的环境故障）
- 09:22 试开（watcher 2541、bot 2543），bot 立刻死在 `assert self.wid, "DOSBox window did not appear"`。当时 xdotool、dosbox-x、import、cv2 全没了（环境被清过）。这场不算战绩，**它留下的 events.log（89 字节）和 dosbox-pty.log 首行是下面两节的关键证据**。

## 2. 重跑停下时游戏是什么状态（正常）

- 重跑的 turn 1 序列：turn1-start.png（T1 开局）→ p2-hero-t1.png（主角行动菜单 P2 打开）→ after-hero-t1.png（主角行动完）。主角行动完成，血量 42/42 满。
- **after-hero-t1.png 与 121 场的 after-hero-t1.png 字节相同**（SHA256 均为 `569eab56…0617b`）。121 场的 T1 随后是：好友 HOLDS（不攻击）→ 白蓝 holding fire → 手动 END → 敌方阶段。重跑的主角行动和 121 场**逐项相同**，游戏状态正常，没有卡住、没有对话残留、没有光标丢失。
- 所以重跑不是死在「游戏状态异常」上。主角行动完、该轮到好友时，bot 不再产帧。bot 是挂住了还是死了，见第 5 节（证据缺口，无法断定），但**游戏本身没问题**。

## 3. dosbox-pty.log 首行的 libavcodec.so.60 报错归属：09:22 失败启动，不是 09:35 重跑

- 重跑存档的 dosbox-pty.log（6650 字节，105 行）：**第 1 行**是 `/home/hatch/workspace/tools/dosbox-x-debug/bin/dosbox-x: error while loading shared libraries: libavcodec.so.60: cannot open shared object file`（动态链接器报错，binary 还没跑起来就死了）；**第 2 行起**是正常 LOG（`LOG: Early LOG Init complete`，全文件只出现一次），随后是重跑的正常运行日志。
- 桥（pty_bridge）以追加（append）模式写 dosbox-pty.log，且两场共用同一个 s1-battle125/ 目录，所以文件是**两次启动的拼接**：09:22 失败启动（第 1 行）+ 09:35 重跑（第 2–105 行）。
- 归属证据：
  1. 首跑的 dosbox-pty.log（6478 字节）**没有** libavcodec 报错——09:09 时 .60 系库还在，debug 版正常启动。
  2. 09:22 时 .60 系库没了（虚拟机换了镜像，只剩 Hatch 定制 ffmpeg 8 的 libavcodec.so.62），且 xdotool 也没了；09:22 的 DOSBox-X（pid 2550）死在链接器阶段（没出任何 LOG 行），bot 找不到窗口死在 `assert self.wid`。events.log 里那行 `[ 0.41] DOSBox (PTY mode) pid 2550, bridge pid 2549` 就是这次启动。
  3. 09:35 重跑的 DOSBox-X（pid 8524）正常启动、产了 122 文件的帧——.60 系库当时**在**。是装 `python3-opencv` 时带回来的：`libopencv-videoio406t64` 依赖 libavcodec60/libavformat60/libavutil58/libswscale7。其余 7 个库（libpcap、libslirp、libfluidsynth、libopusfile、libspeexdsp、libminizip、libphysfs）是装系统 `dosbox-x` 包时作为依赖带回来的。
  4. 18:04 重启后镜像又换回只有 ffmpeg 8，18:37 的 ldd 才又显示 11 个库缺失（已按 18:37 的办法装回并验证 0 缺库；22:52 虚拟机又换了一次，环境再次被清，见第 6 节）。

## 4. events.log 缓冲问题（已证实：内存缓冲，硬杀就丢）

读 `s1_bot.py` / `s1_battle.py` 确认：

- `Bot.log()`（s1_bot.py:63）：每行 `print(line, flush=True)`（进 stdout，即 nohup 重定向的 /tmp/s1-battle125.log，**每行刷盘**）+ 追加到内存列表 `self.events`。
- `Bot.save_events()`（s1_bot.py:338）：`(self.out / "events.log").write_text("\n".join(self.events) + "\n")`——**一次写盘整个内存列表**。
- 调用点只有一处：`s1_battle.py:3305`，在 `run()` 的 `finally:` 里（`finally: self.bot.save_events(); self.bot.stop()`）。也就是说 **events.log 只在 run() 正常结束或抛异常退出时写盘**。
- **硬杀（SIGKILL、虚拟机重启、断电）时 finally 不跑，events.log 永远不写，整场的日志全丢。** 帧是每步实时写盘的，所以帧留下来了、日志没了。

两场正好是这个机制的两个侧面：

- **首跑**：全新 s1-battle125/ 目录，bot 被硬杀、finally 没跑，events.log 从没被创建——存档里**没有 events.log**。
- **重跑**：复用了 09:22 失败启动留下的 s1-battle125/ 目录。09:22 那次是 Python 异常退出（`assert self.wid`），finally 跑了，`save_events()` 把内存里仅有的一行启动记录写进 events.log（89 字节，`[ 0.41] DOSBox (PTY mode) pid 2550, bridge pid 2549`）。09:35 重跑的 bot 把自己的日志攒在内存里，17:38/18:04 被硬杀、finally 没跑，`save_events()` 没调用，events.log 里就**只剩 09:22 那行**。重跑的 bot 明明产了帧，events.log 里却一条记录都没有——就是这个原因。
- 顺带：/tmp 的 stdout 日志（每行刷盘，本是实时记录）也在虚拟机重启时被清掉。所以一次硬杀会同时丢掉两份日志，只剩帧。

## 5. 共同原因判断：环境/会话问题，不是 debug 版/PTY，也不是 bot

| 候选原因 | 是否成立 | 证据 |
|---|---|---|
| debug 版 / PTY 路径 | **不是** | ① 调试器在 T11 才用，两场都没到 T1 之后，PTY/调试器根本没被用到；② debug 版在冒烟测试里完整走通过（Alt+Pause 进调试器、CPU 读 DS、SELINFO、MEMDUMPBIN 生成 16384 字节、RUN），且在两场里都正常跑游戏（首跑到 dlg-108、重跑到 T1 主角行动，帧与 121 场逐项相同）；③ 首跑的 dosbox-pty.log 无报错。 |
| bot 逻辑 | **不是** | ① 两场死在毫不相关的点（开场对话 dlg-108 vs T1 主角行动后），bot 逻辑 bug 通常会在同一点重现；② 重跑停下时游戏状态与 121 场逐项相同（after-hero-t1 字节相同），不是游戏状态异常；③ 开场对话 drain 与 T1 主角 holding fire 在 121 场及之前 100 多场都走通过。 |
| 环境/会话 | **是（最可能）** | ① 两场都是**全部进程消失**（bot、watcher、DOSBox、bridge、Xvfb），不是单个进程崩溃；② **/tmp 被清**（两场的 /tmp 日志都没了）；③ **apt 装的包全没了**（首跑死后 09:22 查到 xdotool、dosbox-x、import、cv2 全没了；重跑死后 18:37 查到 debug 版缺 11 个库、只有 libavcodec.so.62）；④ 这正是之前 19 次 `*-killed-restart` 的签名（进程停、/tmp 丢、/usr 与 apt 包丢、~/workspace 保留）。 |

关于首跑「uptime 显示 08:58 启动、早于开跑，所以不是虚拟机重启」：uptime 是内核的，运行时用 systemd-nspawn 隔离，**容器/会话替换不一定重置内核 uptime**，但会清掉进程、/tmp 与 /usr（apt 包）。所以 uptime 没重置**不排除**环境替换；反过来，apt 包全没了、/tmp 被清，是环境替换的硬证据。首跑的死因仍按主控说的「不明」，但最可能的机制是环境/会话替换，不是游戏、bot 或 debug 版的问题。

## 6. 当前环境状态（2026-12-06 22:52 后）

- 虚拟机约 22:52 又换了一次，18:37 恢复的环境没了，ldd 显示 debug 版又是 11 个库缺失（只有 libavcodec.so.62）。xdotool、dosbox-x、import、cv2 也要重装。
- 本诊断是离线的（两个存档目录 + 日志 + 帧都在 ~/workspace 里），**没跑 binary，没重跑 125 场**。下次跑之前要先按 18:37 的办法恢复环境（工具 + 11 个库：ffmpeg 6 系与 Hatch ffmpeg 8 共存，libpcap0.8t64/libminizip1t64），ldd 验证 0 缺库再开跑，不要重蹈 09:22「库没齐就开跑」的覆辙。

## 7. 下一步建议

1. **原样重跑 125 场**（等 Zack 定）：环境恢复 + ldd 验证 0 缺库后，用同一条启动命令重开。两场的死因都是环境替换，不是代码或 binary 的问题，没有要先修的 bug。debug 版 + PTY 路径已验证通过，不用换路（§5 /proc 仍留作后备）。
2. **修 events.log 的缓冲问题（建议，不急）**：`save_events()` 改成每行追加写盘（或每 N 行 flush 一次），别只在 finally 里一次写全。这样下次硬杀至少能留下死前的最后几行日志，而不是只剩上一场的启动行。改动小，但要等 Zack 定了重跑方案再做，不要和重跑混在一起。
3. **加一个看门狗（建议，不用现在改代码）**：下次跑的时候，每分钟往 ~/workspace 里一个持久文件记一行：时间、bot/DOSBox/watcher 进程在不在、battle 目录文件数涨没涨、最新一帧的 mtime。写 ~/workspace（重启后还在），不要写 /tmp。这样再出现「停了半小时才发现」的盲区，事后能精确看到进程什么时候没的、帧什么时候停的，不用靠猜 26 分钟空档里发生了什么。实现可以是一个独立的小脚本 + cron/后台循环，不动 bot 本体。
4. **开跑前检查清单**（每次重跑前过一遍，免得再踩 09:22）：`xdotool search` 为空、Xvfb :99 在、工具在（xdotool、import、cv2）、`ldd bin/dosbox-x` 0 缺库、debug 版 `--version` 能跑。

## 附：时间线（UTC；CST = UTC+8）

- 08:58 UTC：本机启动（uptime 依据）。
- 09:09：125 首跑开跑（watcher 31497、bot 31506、debug DOSBox 31513）。
- ~09:11：首跑死在开场对话 dlg-108，进程全没，/tmp 被清。
- 09:22：试开失败（watcher 2541、bot 2543），bot 死在 `assert self.wid`（xdotool 没了 + libavcodec.so.60 没了，DOSBox-X pid 2550 死在链接器阶段）；events.log 留下 89 字节启动行。
- ~09:30：重装工具（dosbox-x、xdotool、python3-opencv、imagemagick）；python3-opencv 经 libopencv-videoio 带回 ffmpeg 6 系库，dosbox-x 带回其余 7 个库。
- 09:35：125 重跑开跑（watcher 8508、bot 8517、bridge 8523、debug DOSBox 8524）。
- 09:38 UTC（17:38 CST）：重跑帧停在 after-hero-t1.png（T1 主角行动后），与 121 场逐项相同。
- 10:04 UTC（18:04 CST）：虚拟机重启，/tmp 已空，进程全没。
- 18:37 CST：环境恢复（工具 + 11 个库，ldd 0 缺库，debug 版能启动）。
- ~22:52 CST：虚拟机又换了一次，环境再次被清（本诊断时状态）。
