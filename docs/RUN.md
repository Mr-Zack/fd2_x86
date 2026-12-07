# FD2 原生移植 — 运行说明（RUN.md）

目标平台：Linux x86_64 原生 C++17/SDL2。主程序 `build-final/fd2x86`。数据目录默认本目录 `data/`（原版数据的副本，与 `~/workspace/fd2` 逐字节一致），**只读**（程序只读数据文件，不写 `data/`；存档/临时文件一律用独立副本或工具输出到 `/tmp`）。

## 1. 快速开始

```sh
cd ~/workspace/fd2_x86
DISPLAY=:99 ./build-final/fd2x86            # 标题窗口（640x400），音乐 FDMUS 18 起
DISPLAY=:99 ./build-final/fd2x86 --map 3 --sprites --animate   # 野外地图 + 精灵待机动画
```

窗口为 640x400（320x200 帧 2x 整数缩放）+ vsync。Xvfb 用 `:99`（`DISPLAY=:99`）；无显示器时可用 `--no-window` 做无窗口冒烟测试。退出：关闭窗口，或 `--quit-after-ms N`（N 毫秒后自动退出）。

## 2. 数据目录

- `--data-dir DIR`：指定数据目录（默认本目录 `data/`，由可执行文件位置推导）。目录须包含 `FDTXT.DAT`、`FDFIELD.DAT`、`FDSHAP.DAT`、`FIGANI.DAT`、`FDMUS.DAT`、`FDOTHER.DAT`、`FDICON.B24`、`TITLE.DAT` 等原版文件。
- `--title-source fdother|title`：标题源（默认 `fdother`，即 FDOTHER.DAT entry 7 嵌套 TITLE.DAT；`title` 改用磁盘 TITLE.DAT，两者字节相同，已交叉校验）。
- 程序**运行期不读 `FD2.SAV`**：`--map 3` 的初始态（光标 (10,15)、镜头 (96,240)）是硬编码的 CONTINUE 读档状态，与原版存档一致，但不是从存档文件读入的。存档的读/写/校验用 `f9-save-test` 工具（见 §5）。

## 3. 命令行选项

```
fd2x86 [--data-dir DIR] [--menu-state N] [--menu-sequence KEYS]
       [--dump-steps DIR] [--dump-frame PATH] [--no-window]
       [--palette-cycle] [--title-source fdother|title]
       [--quit-after-ms N] [--no-audio]
fd2x86 --map N [--cursor X Y] [--camera OX OY] [--move-sequence KEYS]
       [--dump-steps DIR] [--dump-frame PATH] [--no-window]
       [--quit-after-ms N] [--sprites] [--sprite-phase P] [--animate]
fd2x86 --map 3 --sprites --battle [--battle-sequence KEYS]
       [--dump-steps DIR] [--dump-frame PATH] [--no-window]
fd2x86 --music N [--music-loop] [--quit-after-ms N]
fd2x86 --sfx N [--quit-after-ms N]
```

| 选项 | 说明 |
|---|---|
| `--menu-state N` | 标题初始选中：0=START、1=LOAD、2=CONTINUE（`--load-selected` 为 1 的别名） |
| `--menu-sequence KEYS` | 脚本化标题按键（逗号分隔），与实时输入同一处理函数；配合 `--dump-steps DIR` 每步写 `step-NN.ppm`；确认键打印 `menu action: <START\|LOAD\|CONTINUE>` 后退出 0 |
| `--dump-frame PATH` | 写当前 320x200 RGB 帧为二进制 PPM（P6） |
| `--no-window` | 无窗口冒烟测试（仍可 `--dump-frame`/`--menu-sequence`） |
| `--palette-cycle` | 开启调色板循环器（FUN_0004e31c，0xE0–0xEF；默认关；触发场景/tick 单位未经运行时证实，见 FINAL-REPORT） |
| `--map N` | 渲染 FDFIELD 地图 N（0–32）；`--map 3` 为野外地图（已验证的单位表） |
| `--cursor X Y` / `--camera OX OY` | 设定光标格 / 镜头像素偏移（地图模式） |
| `--move-sequence KEYS` | 脚本化方向键移动（每步写 PPM，配合 `--dump-steps`） |
| `--sprites` | 加载 FDICON.B24 并画 map 3 的 7 名单位精灵 |
| `--sprite-phase P` | 强制待机相位 0–3（0=A、1=B、2=A、3=C）；`--animate` 则每步/每 5 DOS 滴答推进一相位 |
| `--battle` | map 3 战斗 UI 状态机（仅 `--battle-sequence` 脚本驱动，见 §4） |
| `--music N` / `--music-loop` | 播放 FDMUS entry N（一次，或 `--music-loop` 无限循环；标题音乐为 18，地图音乐按 0x1e63 表） |
| `--sfx N` | 播放 FDOTHER entry 31 的样本 N 一次（标题导航音为样本 7） |
| `--no-audio` | 关闭全部音频（标题/地图音乐均不播） |
| `--quit-after-ms N` | N 毫秒后自动退出（自动化测试用） |

## 4. 操作键位（实时窗口）

### 标题窗口

| 键 | 作用 |
|---|---|
| Down / Up | 菜单选择下移 / 上移（3 项循环回绕：START→LOAD→CONTINUE→START） |
| Return / 小键盘 Enter / Space | 确认当前选择 |
| Left / Right / Escape / 字母键 | 无反应（与原版一致；Escape 不退出） |
| 关闭窗口 | 退出程序 |

**注意：** 确认 START 后进入新游戏流程：同一窗口先播开场行走（主角背向沿红毯大厅、FDFIELD 地图 32 上行，从地图 (192,1010) 到王座平台 (192,498)，512 像素、128 滴答约 7.03 秒，4 px/滴答，图标 6/7/8 循环；镜头 x=68，y=min(812, 主角地图 y−22)，先固定 812 再跟随上摇到 476；到顶后背向待机 [7,6,7,8]，到约 9 秒进对话；行走中 Return/Space/Esc 可跳过），再播开场全部对话（T3：FDTXT e33 41 块→楼梯行走→e33 s1→淡入淡出经黑场到野外→e33 s2–s5→e32 40 块 [s10 跳过]→夜行→e1 s0–s2 19 块，共 117 页；立绘按 DATO.DAT 解码，框线与原版逐像素一致，打字机 90 ms/字，Return/Space 翻页；大厅对话期间无光标框与 HUD），播完在战斗切入点退出 0（`fd2x86: ok (opening complete, battle trigger -- first battle is T5 scope)`），首战本身是 T5 范围。确认 LOAD 或 CONTINUE 后程序仍打印 `menu action: <LOAD|CONTINUE>` 并退出——这两个流程尚未接线。直接进地图仍可用 `--map 3 --sprites --animate`（map 3 是 CONTINUE 目的地）。行走测试钩子：`FD2X86_WALK_DUMP_DIR=DIR` 会把行走+待机每视觉变化一帧写成 `step-NNN.ppm`（见 `verification/start-flow/measure_walk.py`）。打字速度可用 `FD2X86_TYPE_MS` 覆盖（默认 90）。

### 地图窗口（`--map N`）

| 键 | 作用 |
|---|---|
| Up / Down / Left / Right | 光标移动 1 格（无地形阻挡；镜头按 F4 规则滚动） |
| Return / Escape | 无操作（实时窗口内；战斗交互见下） |
| 关闭窗口 | 退出程序 |

### 战斗 UI（`--map 3 --sprites --battle`）

战斗 UI（菜单 A/B、确认框、行軍、END 回合切换、战报屏、状态窗）**目前只支持脚本序列**：`--battle-sequence Up,Down,Left,Right,Return,Enter,Space,Escape --dump-steps DIR --no-window`，每步写一帧。实时窗口内 Return/Escape 无操作，方向键只移动光标。**攻击尚未实现**（见 FINAL-REPORT §F7）：菜单 A 的剑图标是战报屏，不是攻击；队员专属菜单 p2 的攻击在第 1 回合被禁用，敌方 1–3 回合不攻击，故无任何战斗可玩。

## 5. 工具

```sh
# DAT 档案检查（5 个 DAT 的条目数应为 34 / 99 / 66 / 408 / 20）
./build-final/dat-inspect data/FDTXT.DAT data/FDFIELD.DAT \
  data/FDSHAP.DAT data/FIGANI.DAT data/FDMUS.DAT
python3 tools/verify_dat.py --all     # 独立 Python 核对（默认 data/）

# 文本：开场 19 句解码 + 渲染自检（退出码 0 为通过）
./build-final/f6-text-test --check-opening

# 存档：只读查看原版存档（不写 data/ 文件）
./build-final/f9-save-test --save-info data/FD2.SAV
# 往返写出到副本并比对（应与原版 SHA256 相同）
./build-final/f9-save-test --save-write data/FD2.SAV /tmp/f9-roundtrip.SAV
sha256sum /tmp/f9-roundtrip.SAV data/FD2.SAV
```

## 6. 音频

- 标题音乐：FDMUS 18，无限循环，周期 68.64 s，2 s 淡入；移植版用自研 2-op FM 合成（等效，非原版 OPL 音色）。
- 地图音乐：按 0x1e63 表随地图切换（主 19）。
- 导航音：标题菜单 Down/Up 改变选择时播 FDOTHER entry 31 样本 7（11025 Hz，14.5 ms）。
- 录制对照（F8 口径）：PulseAudio null sink `fd2sink` + `parecord --device=fd2sink.monitor`，`SDL_AUDIODRIVER=pulse PULSE_SINK=fd2sink`。
- 未接线：战斗/事件音乐与音效（除导航音外）、确认音。见 FINAL-REPORT §F8。

## 7. 已知限制（运行期可见）

- 无片头动画：移植版直接进标题，标题音乐绝对起始时刻比原版晚约 4 s。
- 调色板循环器默认关闭；开启后 tick 单位为假设（SDL ticks/55），未经运行时证实。
- 地图只验证了 map 3 的单位表；其他地图 `--sprites` 不画单位（"no verified unit table"）。
- 开场对话/剧情脚本未接线（F6 只验证了解码与渲染器）；立绘 DATO.DAT 未解码。
- 存档只通过工具读写；游戏内保存/读档流程未接线。
- 战斗不可玩（F7 未通过）。详见 `verification/FINAL-REPORT.md`。
