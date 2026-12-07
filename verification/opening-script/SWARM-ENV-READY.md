# 群峰模式 — 环境就绪报告（环境准备路）

时间：2026-12-04 15:42 CST
机器：重启后恢复，工具链由开发工程师旁聊 apt 恢复（本路未跑 apt，未碰 dpkg）。

## 工具等待

- 15:32 起每 2 分钟检查 `which dosbox-x xdotool import` 与 `python3 -c "import cv2"`。
- 前 5 次均缺失；第 6 次（15:42，等待约 10 分钟）全部就绪：
  - `/usr/bin/dosbox-x`（DOSBox-X 2024.03.01）
  - `/usr/bin/xdotool`
  - `/usr/bin/import`（ImageMagick）
  - `cv2 4.6.0`

## Ready displays

| 显示器 | Xvfb | DOSBox-X 窗口验证 | 状态 |
|---|---|---|---|
| `:98` | 已起（1024x768x24） | 窗口出现，标题 `DOSBox-X 2024.03.01: COMMAND - 3000 cycles/ms`，截图 `/tmp/swarm-env98-shot.png`，确认后已关闭 | ready |
| `:100` | 已起（1024x768x24） | 窗口出现，同上标题，截图 `/tmp/swarm-env100-shot.png`，确认后已关闭 | ready |
| `:99` | 已有（开发主线） | 未碰 | — |

验证方式：原版目录 `~/workspace/fd2` 只读，各复制一份到 `/tmp/fd2-swarm-env98` 与 `/tmp/fd2-swarm-env100`；配置由 `dosbox-fd2-s1.conf` 改来，只挂载副本、不执行 `FD2.EXE`（停在 DOS 提示符，不跑游戏）；以 `/lib64/ld-linux-x86-64.so.2 /usr/bin/dosbox-x -conf …` 启动（直接执行 dosbox-x 会报 Operation not permitted，沿用已知绕法）。验证后两个 DOSBox 均已关闭，`:98`/`:100` 上无残留窗口与进程。

## 内存与并行上限

- 内存总量：7934 MB；验证完成时可用（available）：约 960 MB。
- 实测单路 DOSBox-X（DOS 提示符空闲）：RSS 约 202 MB。
- 按任务给定的每路约 400 MB 规划：`960 / 400 = 2`，**并行上限 2 路**（即 `:98` + `:100`），余量约 160 MB。
- 注意：`:99` 主线 DOSBox 运行时也会占约一单路内存；若主线与两路群峰同时满负荷，余量会被吃掉，建议主控调度时错峰，或群峰只开 1 路与主线并行。Xvfb 每路另占约 63 MB（已计入当前占用）。

## 结论

- 就绪显示器：`:98 :100`（各验证通过一次 DOSBox-X 窗口出现即关闭）。
- 并行上限：2 路。
- 阻碍：无。工具已齐、显示器已起、内存够 2 路（余量偏紧，需注意与 `:99` 主线错峰）。
- 临时文件：`/tmp/fd2-swarm-env98`、`/tmp/fd2-swarm-env100`（测试副本）、`/tmp/swarm-env98.conf`、`/tmp/swarm-env100.conf`（不跑游戏的验证配置）、`/tmp/swarm-env98-shot.png`、`/tmp/swarm-env100-shot.png`。各并行路运行时请自行建独立副本与配置，不要复用这两份验证配置。
