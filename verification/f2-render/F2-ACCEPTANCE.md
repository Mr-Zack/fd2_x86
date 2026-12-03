# F2 渲染验收报告 F2-ACCEPTANCE.md

- 日期：2026-12-02（北京时间）
- 目标：goal_321d7efa3cab「FD2 原生程序移植」（Linux x86_64 C++17/SDL2）
- 结论：**F2 通过。** 标题帧 START / LOAD 选中态与原版像素逐一比较均为 64000/64000、容差 0；窗口实测 640x400、标题可见；F0/F1 回归通过。
- 原版只读：全程只读 `~/workspace/fd2`；FD2.EXE SHA256 始终为 `8f4fdf4a86826b9e6a45a9464d30f313c2506febc67162d4a349094d566cb96b`，未变。未发邮件。未开始 F3。

## 1. 实现范围

- `src/image.h` / `src/image.cpp`（新）：FUN_0004e98d token 流解码器（`f2_decode.py` 的忠实 C++ 移植，不改语义；逐项校验消耗字节 == 条目长度、每行宽度精确，任一违规即报错）、调色板加载（FDOTHER.DAT entry 8，768 字节，换算 `(v<<2)|(v>>4)`）、320x200 8bpp 线性帧缓冲（等价于原版 0xA0000）、精灵 written 掩码 blit（op 1 跳过像素与 op 3 透明跳过不覆盖背景）、PaletteCycler（FUN_0004e31c，见 §5）。
- `src/cycler_table.inc`（新）：循环器 32 色源表，机器从 FD2.EXE 文件偏移 0x79017 提取（96 字节），禁手改。
- `src/main.cpp`（重写）：默认从数据目录（默认 `$HOME/workspace/fd2`，可用 `--data-dir` 指定副本）加载调色板与标题数据；标题源默认 FDOTHER.DAT entry 7，TITLE.DAT 作交叉校验；按 START 选中态（e2/e3/e5 @ (129,164)/(129,173)/(129,182)）合成标题帧；`--load-selected` 切换 LOAD 选中态（e1/e4/e5）；`--dump-frame <path>` 写 320x200 RGB 帧为 PPM（P6）；窗口 640x400（2x 整数缩放）+ `SDL_RENDERER_PRESENTVSYNC`；`--no-window` 无窗口烟囱测试；`--palette-cycle` 开关循环器（默认关）；`--quit-after-ms` 供自动化测试退出。
- `src/dat.h` / `src/dat.cpp`（修改）：`DatArchive` 增加 `loadMemory()`（嵌套档案解析用），原 `load()` 校验逻辑抽为 `parse()`；F1 行为不变（回归见 §4）。
- `CMakeLists.txt`（修改）：新增 `fd2_render` 库，`fd2x86` 链接 `fd2_dat` + `fd2_render`。
- `verification/f2-render/compare.py`（新）：像素比较脚本，PNG/PPM 输入，RGB 逐像素比较，容差 0，输出差异图（零差异为全黑），差异时列首 10 个差异点。

### 关键修正（实现中发现并修复）

FDOTHER.DAT entry 7 本身就是一整个 TITLE.DAT 文件（"LLLLLL" 头，SHA256 `06120a46…`，与磁盘 TITLE.DAT 逐字节相同），是**嵌套档案**，不是图像条目。初版实现误将其当作图像条目直接解码而失败（解码器“尺寸不合理”卫士拦截，未产生错误帧），交叉校验也误比了 entry 7 与 TITLE.DAT entry 0。修复后：解析 FDOTHER e7 为嵌套档案，逐项（7 项）与 TITLE.DAT 档案字节比对，背景取嵌套档案 entry 0、精灵取 entry 1–6。分析报告“entry 7 与 TITLE.DAT 文件相同”本身正确，错误在实现初版对它的用法。

## 2. 构建

- 干净构建（`build-clean`，`rm -rf build-clean && mkdir build-clean && cmake .. && make`）：退出码 0。
- 默认目录重建（`rm -rf build && mkdir build && cmake .. && make`）：cmake 退出码 0，make 退出码 0。
- 工具链：g++ 13.3.0 / CMake 3.28.3 / SDL2 2.30.0。构建日志见 `logs/2026-12-02-f2-implementation.log` §3。

## 3. 像素比较（比较口径与结果）

- 口径：移植版 `--dump-frame` 产出的 320x200 RGB 帧（PPM），与原版原生帧做 RGB 逐像素比较，容差 0；原版原生帧由 DOSBox-X 标题截图裁游戏区后 2x2 取 1 像素得到（START 参考帧为调查已有；LOAD 参考帧本次按同一口径从基线截图 `baseline/2026-12-02_182710_title-screen-load-selected-after-Down.png` 制备，行对/列对全部相同，精确 2x 缩放验证通过）。
- START 选中态（背景 e0 + e2/e3/e5）：**64000/64000 像素一致（100%），0 差异**，差异图全黑。比较退出码 0。
- LOAD 选中态（背景 e0 + e1/e4/e5）：**64000/64000 像素一致（100%），0 差异**，差异图全黑。比较退出码 0。
- 交叉校验：`--title-source title`（改用磁盘 TITLE.DAT）产出的 START 帧同样 64000/64000 一致，退出码 0。
- 窗口内容核对：DISPLAY=:99 下窗口截图裁窗口区（640x400+192+184）并 2x2 降采样，与原版 START 原生帧比较同样 64000/64000 一致，退出码 0。

## 4. 回归 F0/F1

- `tools/dat-inspect`（5 个 DAT）：FDTXT 34 / FDFIELD 99 / FDSHAP 66 / FIGANI 408 / FDMUS 20，退出码 0；与 F1 验收输出 `verification/f1-dat/dat-inspect-output.txt` 的计数行 diff 一致。
- `fd2x86 --no-window` 烟囱测试：退出码 0（`build-clean` 与 `build` 两个构建目录均验证）。
- `fd2x86 --no-window --palette-cycle`：退出码 0。

## 5. 窗口实测

- DISPLAY=:99 下运行移植版（`--quit-after-ms 12000`），`xwininfo` 确认窗口 `640x400+192+184`，标题栏 "FD2 (native port) - title"；`import -window root` 截图存 `verification/f2-render/port-window-screenshot-1024x768.png`，目视确认完整标题（FLAME DRAGON 2 火焰字、LEGEND OF GOLDEN CASTLE 横幅、START/LOAD/CONTINUE 菜单，START 暖色选中态）；程序 12 秒后正常退出（"fd2x86: ok"）。

## 6. 差异与返工记录

- 仅 1 次返工：首轮 dump 失败（FDOTHER e7 嵌套档案误读，见 §1 关键修正）。定位后修复 `DatArchive::loadMemory()` + main 的嵌套解析与逐项交叉校验，改完重跑整项验收（构建、START/LOAD 比较、回归、窗口），全部通过，无跳过项。无像素差异记录（最终两态均为 0 差异）。

## 7. 未覆盖项

- **调色板循环器（FUN_0004e31c，0xE0–0xEF）——F2 静态验收不覆盖、待运行时观察。** 已实现：源表从 FD2.EXE 文件偏移 0x79017 可靠提取（深蓝平滑波形、周期 16、第 32 项 (0,0,0) 填充，与分析一致），滑动窗口 + tick 门控（tick 变化 ≥2 才推进，计数器 mod 16）按分析语义实现，以 `--palette-cycle` 开关控制，默认关闭。未覆盖的原因：标题静态帧上未见其生效（标题 DAC 224–239 仍等于 FDOTHER entry 8 的值），触发场景与 tick 单位（本实现用 SDL ticks / 55 ≈ 18.2 Hz，属假设）未经运行时证实。动态验收（F3 及以后）需连续截图观察 DAC 224–239 是否随时间滑动后接入。
- 其余分析未证实清单（CRTC 参数含义、模式设置机制、其余调色板归属、BG/TAI 语义）与 F2 实现无关，按原计划留给 F3–F5。

## 8. 证据路径

| 内容 | 路径 |
|---|---|
| 本报告 | `~/workspace/fd2_x86/verification/f2-render/F2-ACCEPTANCE.md` |
| 实施日志（全部命令/退出码/输出位置） | `~/workspace/fd2_x86/logs/2026-12-02-f2-implementation.log` |
| 比较脚本 | `~/workspace/fd2_x86/verification/f2-render/compare.py` |
| 移植 START 帧 | `~/workspace/fd2_x86/verification/f2-render/port-title-start-320x200.ppm` |
| 移植 LOAD 帧 | `~/workspace/fd2_x86/verification/f2-render/port-title-load-320x200.ppm` |
| 差异图（全黑 = 0 差异） | `~/workspace/fd2_x86/verification/f2-render/port-title-start-vs-screenshot-diff.png`、`port-title-load-vs-screenshot-diff.png` |
| LOAD 参考帧（本次制备） | `~/workspace/fd2_x86/verification/f2-render/title-screenshot-load-native-320x200.png` |
| 窗口截图 / 窗口原生帧 | `~/workspace/fd2_x86/verification/f2-render/port-window-screenshot-1024x768.png`、`port-window-native-320x200.png` |
| 回归输出 | `~/workspace/fd2_x86/verification/f1-dat/dat-inspect-output-f2.txt` |
| 实现 | `~/workspace/fd2_x86/src/image.h`、`src/image.cpp`、`src/cycler_table.inc`、`src/main.cpp`、`src/dat.h`、`src/dat.cpp`、`CMakeLists.txt` |
| 计划 | `~/workspace/fd2_x86/docs/PLAN.md`（F2 状态已改为通过） |
