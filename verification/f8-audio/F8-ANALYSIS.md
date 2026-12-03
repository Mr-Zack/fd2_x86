# F8 音效与音乐 — 分析报告

> 状态：分析进行中。run2（360 s 无输入标题录音）结果待补。
> 原版：`~/workspace/fd2`（只读，测试副本 `/tmp/fd2-f8-copy`，FD2.EXE SHA256 `8f4fdf4a…cb96b`）。
> 音频库：Miles AIL 3.02（1995-01-18），见原版 `DIG.INI` / `MDI.INI`。

## 1. 音频后端（已解决）

- PulseAudio null sink `fd2sink`（module 19），monitor `fd2sink.monitor`，s16le 2ch 44100 Hz。
- `parecord --device=fd2sink.monitor` 可录到 DOSBox-X 的真实输出。
- DOSBox-X 配置：`baseline/dosbox-fd2-f8.conf`（SB16 220/7/1/5，44100 Hz，`nosound=false`）。
- 注意：`timeout 240 dosbox-x` 不会停掉 DOSBox-X（忽略 SIGTERM），须用 `timeout -k` 或 `kill -9`。
- 录音峰值在 1.0 处削波（58/136/140/142/205/208/211/212 s，run1）——DOSBox 混音偏热，比较时须归一化。
- 基线录音：`verification/f8-audio/orig-run1.wav`（575.1 s），音频 4.106–240.112 s（跨度 236.01 s），其后静默但标题屏仍在。

## 2. FDMUS.DAT — XMIDI 格式（已确认）

- 20 项：15 项 FORM（索引 1,3,4,6,8,10,11,12,13,14,15,16,17,18,19），5 项 3 字节占位 `20 0D 0A`（索引 0,2,5,7,9）。
- 每项 FORM 结构：`FORM XDIR > INFO(01 00) > CAT XMID > FORM XMID > TIMB + EVNT`，每 FORM 恰 1 个 EVNT。
- EVNT = XMIDI（Miles XMI，非标准 MIDI，无 MThd）：
  - delta = 单字节 < 0x80（0–127 ticks）；连续多个 < 0x80 字节相加（与 ModdingWiki XMI 格式页一致）。
  - 无 running status；字节 ≥ 0x80 开始一个事件。
  - note-on `0x9n` = 状态 + 音符 + 力度 + **VLQ 音符长度（ticks，标准 MIDI 拼接式 VLQ）**，长度到后自动 note-off；**无 note-off 事件**。
  - PPQ = 60 ticks/quarter（WildMIDI `xmi_divisions=60`）。
  - tempo meta FF 51 每曲都有；TIMB = u16LE 数量 + (patch, bank) 对，bank 0x7F = 打击乐。
  - **CC 116/117 循环标记在 15 曲中全部缺失**——循环不由 EVNT 内标记控制。
  - 15 个 EVNT 全部干净解析到 FF 2F 结束（10 项在 FF 2F 后有 1 字节 0x00 填充）。
- 各曲（FF51 tempo 下时长 / BPM / 音符数）：
  e1 31.88 s/170/1337；e3 35.15 s/190；e4 58.98 s/125；e6 34.52 s/200；e8 149.82 s/100；
  e10 47.99 s/120；e11 228.17 s/60/513；e12 9.00 s/160；e13 63.99 s/120；e14 46.07 s/100；
  e15 39.81 s/132；e16 2.67 s/120；e17 9.02 s/98（CC07 淡入 0..127，341 事件）；
  e18 73.54 s/112/2256（声道 1–10，programs {1:92,2:50,3:52,4:88,5:95,6:88,7:92,8:117,10:47}）；
  e19 18.69 s/111。
  默认 tempo 500000 µs 时：e1 45.17 s，e8 124.85 s，e11 114.08 s，e18 68.64 s。
- CC 使用：CC07 音量（全部）；CC01 调制（e3, e10）；CC40 延音（e11，0/127）；pitch bend（e3, e10, e11）。
- EVNT 中的 program 是原始 patch 号；TIMB 只是预加载列表（WildMIDI 跳过它）。
- 参考：WildMIDI `src/f_xmidi.c`；ModdingWiki XMI Format 页（delta 相加规则、RBRN、CC 114 bank / 120 branch point）。
- 解析脚本：`/tmp/f8_xmidi3.py`（正确解析器）、`/tmp/f8_xmidi_summary.json`（未存入 workspace，待归档）。

## 3. AIL 调用定位（已确认）

### 3.1 关键地址（obj1 VA，基址 0x10000）

| 函数 | 地址 | 作用 |
|---|---|---|
| `FUN_00025977` | 0x25977 | `play_music(id, loop_count)`（游戏音乐函数） |
| `FUN_00025a96` | 0x25a96 | 音效播放器 1（sample handle `[0x3ee4]`） |
| `FUN_00025b45` | 0x25b45 | 音效播放器 2（sample handle `[0x3ee8]`） |
| `FUN_000111ba` | 0x111ba | DAT 项加载器（文件名，缓冲，索引） |
| `FUN_0003aa72` | 0x3aa72 | AIL_install_MDI_INI |
| `FUN_0003aca3` | 0x3aca3 | AIL_allocate_sequence_handle |
| `FUN_0003908b` | 0x3908b | AIL_install_DIG_INI |
| `FUN_000392d0` | 0x392d0 | AIL_allocate_sample_handle |
| `FUN_0003adf5` | 0x3adf5 | AIL_init_sequence |
| `FUN_0003aeee` | 0x3aeee | AIL_start_sequence |
| `FUN_0003af5b` | 0x3af5b | AIL_end_sequence（停） |
| `FUN_0003b124` | 0x3b124 | **AIL_set_sequence_volume(handle, volume, ms)**（由内含 `AIL_set_sequence_volume` 串的 push 0xd0c 确认；相邻 0x3b0f8 处为 tempo 串的函数） |
| `FUN_0003b1a6` | 0x3b1a6 | **AIL_set_sequence_loop_count(handle, count)**（内含 push 0xd31 = loop_count 串） |
| `FUN_00039521` | 0x39521 | AIL_init_sample |
| `FUN_00039694` | 0x39694 | AIL_set_sample_address(handle, start, len) |
| `FUN_00039aae` | 0x39aae | AIL_set_sample_loop_count(handle, count) |
| `FUN_00039798` | 0x39798 | AIL_start_sample |
| `FUN_00039805` | 0x39805 | 播放前先调（1 参数，疑为 AIL_end_sample）——未完全确认 |

全局：sequence handle `[0x3ed0]`，sequence 数据 `[0x3ee0]`，音乐启用标志 `[0x3ef0]`，DIG 启用标志 `[0x3ef1]`，sample handles `[0x3ee4]` / `[0x3ee8]`，当前音乐 id `[0x1a11]`。

### 3.2 play_music(id, loop_count) 逻辑（0x25977，反汇编已确认）

- 同 id 再次调用 → 无操作；`id == -1` → `AIL_set_sequence_volume(handle, 0, 4000)`（4 s 淡出）后返回。
- 否则（音乐启用时）：停上一曲（`AIL_end_sequence`）；经 `FUN_000111ba("FDMUS.DAT", buffer, id)` 加载；`AIL_init_sequence`；`AIL_start_sequence`；音量：
  - 标志 `[0x1e61]==0` → 音量 (0, 0)；
  - `id==0x10` 或 `0x11` → (0x7f, 0) 立即满音量；
  - 其他 → (0, 0) 然后 (0x7f, 2000) 2 s 淡入。
- 然后 `AIL_set_sequence_loop_count(handle, loop_count)`。
- 先调 `FUN_0003702f(0x14)`（用途未确认）。

### 3.3 loop_count 语义（已确认）

- OpenReliant MSS 文档："A loop count of 0 loops the source forever"；"any loop count other than 1 loops the stream forever"。
- LBA2 样本驱动文档："Loop count (1 = one-shot, 0 = infinite loop)"。
- **基线证实**：run2（360 s）音频全程存在，标题音乐无限循环；run1 的 240 s 停止是 `timeout` SIGTERM 假象。
- 结论：**loop_count=0 = 无限循环**。游戏所有音乐调用都传 0。

### 3.4 tempo 语义（已确认，run3 篡改实验）

- e18 的 FF51 = 535714 µs（112 BPM），标称时长 73.54 s；默认 tempo 500000 µs（120 BPM）下标称 68.64 s。
- 实测循环周期约 69.0 s（DOSBox 时间），与默认 tempo 吻合（+0.5%）。
- **run3 决定性实验**：仅改测试副本 FDMUS.DAT 中 e18 的唯一 FF51 为 267857 µs（224 BPM，时长减半），包络自相关峰值仍在 **69.01 s**（相关 0.231），36.8 s 处为 **-0.184**。**结论：本游戏配置下的 AIL 3.02 忽略 FF51 tempo 元事件，音乐按默认 tempo 500000 µs/quarter（120 BPM）播放**。onset BPM 的 113.2 测量为方法伪影。
- 移植版 XMIDI 播放器须同样忽略 FF51、使用 500000 µs/quarter（tick = 8.333 ms）。

### 3.4 音乐 ID → 事件对应（调用点扫描，31 处）

- 标题音乐：**FDMUS 18（0x12）**，main `FUN_00025bf4` 在 `FUN_00025ebb()` 标题菜单前调用 `play_music(0x12, 0)`。另 0x31a39 处亦调用 0x12。
- 地图音乐：main 在菜单返回后 `play_music(*(byte*)(table 0x1e63 + map_index), 0)`；表 0x1e63 内容以 0x13（19）为主，间有 0x03（3）、0x04（4）。即**地图音乐主要是 19，个别地图为 3 或 4**。
- 其他常量 id 调用点：
  - 0x0a（10）：0x263af（`FUN_00026152` 地图大函数）、0x26974；
  - 0x0b（11）：0x26931、0x2a681、0x2abd8、0x32417；
  - 0x0d（13）：0x26914；
  - 0x0f（15）：0x2695d（该处有异常的 4-push 序列 `push 0; push 0xe; push 0; push 0xf`，待澄清）；
  - 0x10（16）：0x2abbf；
  - 0x11（17）：0x2a670；
  - 0x04（4）：0x31e13；
  - -1（停）：0x1a249/0x1a2e7（`FUN_00019df7` 存档）、0x1a51d/0x1a5c7、0x22e6b、0x25e16、0x26128、0x26737、0x319f0、0x323e1、0x327bb。
  - 变量 id：0x1047b（`FUN_00010010` 初始化）、0x1a582/0x1a618、0x25e4f（地图表）、0x25f26/0x2610a/0x26144（标题菜单）、0x264e8。
- `FUN_0002670e` / `FUN_0002a43e` / `FUN_0002aa00` / `FUN_00026152` 的具体事件归属（战斗？剧情？）尚未与 F7 战斗分析交叉核对——**待确认**。

### 3.5 驱动选择逻辑（已确认）

- `DIG.INI`：Creative Labs Sound Blaster 16 or AWE32，驱动 `SB16.DIG`，IO 220h，IRQ/DMA -1（自动）。
- `MDI.INI`：Creative Labs Sound Blaster(TM) 16，驱动 `SBPRO2.MDI`，IO 220h。
- main 先 `AIL_install_MDI_INI`（失败则音乐标志 `[0x3ef0]` 不置位，音乐不播），再 `AIL_install_DIG_INI`（失败则 DIG 标志 `[0x3ef1]` 不置位，音效不播）。两个驱动独立开关。
- 音乐经 MDI 驱动 → OPL（SBPRO2.MDI 为 OPL2/3 合成）；音效经 DIG 驱动 → SB16 数字音频。
- **SAMPLE.BNK / SAMPLE.AD / SAMPLE.OPL 的作用未确认**：二进制中无 `SAMPLE.BNK` 字符串；音乐音色由 MDI 驱动内部（OPL 音色表）提供，`SAMPLE.*` 可能为 AIL 驱动的音色库或未被本游戏使用。**待确认**（检查 MDI 驱动是否在运行时读取 SAMPLE.*）。

### 3.6 音效（DIG 样本，已确认结构，细节待确认）

- 音效 = FDOTHER.DAT 内嵌套 DAT 项中的 8-bit 无符号 PCM 样本。
  - 入口：main 加载 `FDOTHER.DAT` 项 31 → 全局缓冲 `[0x3eec]`；内含 13 个样本（0–12），长度 160–6324 字节。
  - 播放器 `FUN_00025a96(base, index, loop_count)`：查表 `base + [base+6+index*4]` 得起始、`[base+6+(index+1)*4]` 得结束；`AIL_init_sample` → `AIL_set_sample_address` → `AIL_set_sample_loop_count(loop_count)` → `AIL_start_sample`；受 `[0x3ef1]`、`[0x1e62]`、静音标志 `[0x4133]` 门控；index==-1 直接返回。
  - 调用点：播放器 1 约 100 处，播放器 2（`FUN_00025b45`，handle `[0x3ee8]`）11 处。
  - 使用的样本索引（播放器 1）：0（37 次，最常用）、1（18 次）、2（7 次）、11（6 次）、-1（6 次，停）、5（4 次）、7（4 次）、3（3 次）、4（3 次）、6（3 次）、8（2 次）、13（1 次，与 base `[0x3b13]` 配对——超出项 31 的 0–12 范围，说明另有样本库）。
  - 播放器 2 索引：1（3 次）、2（2 次）、7、12。
  - loop_count 几乎全为 1（播一次）；一处为 3（样本 1）。
  - 其他 base：`[0x3b13]`、`[0x4153]`、`[0x414b]`、`[0x3b0f]` 对应的 FDOTHER 项尚未逐一映射——**待确认**。
  - 样本 13 个已提取为 WAV（`verification/f8-audio/samples/fdother31_s00..s12.wav`），**采样率假定 11025 Hz，未确认**（播放器不调 `AIL_set_sample_playback_rate`，速率来自 AIL 默认或驱动；须用 DOSBox 录音对照验证）。
  - 各样本对应的游戏事件（哪个索引是哪种音效）尚未逐一确定——**待确认**（需结合调用点所在函数 + 录音对照）。

## 4. 基线录音分析（run1，未定论）

- 录音 `orig-run1.wav`：音频 4.106–240.112 s，标题约 30–60 s 到达（shot 1 约 30 s 仍为片头，shot 2 约 60 s 已是标题）。
- 曲目识别尝试均未定论：
  - chroma 相关：e18 最佳（0.745 @82.25 s），但 e1 亦高（0.646），e18 在所有偏移处 0.59–0.74——各曲共享调式/和弦词汇，chroma 不可区分。
  - 波形自相似：30 s 参考与后 30 s 匹配 0.81–0.87（4–72 s），5 s 参考 0.6–0.92——现认为是长持续 OPL pad 音符所致（e18 音符长可达 2062 ticks ≈ 18.4 s；e11 达 603 ticks ≈ 10 s），非循环。
  - onset 时间匹配：饱和（3208 个 onset / 242 s ≈ 13/s，±60 ms 容差下全部匹配）。
  - 音高匹配（每 11.6 ms 帧取 top-6 谱峰，onset 帧精确匹配）：最佳 e16 0.52（仅 50 音符），e18 0.397（默认 tempo）/ 0.338（FF51 tempo），e8 0.356——无决定性赢家；方法噪声大（泛音、OPL 起音瞬态、精确帧过严）。
  - 各曲内部 30 s 窗口音符集 Jaccard ≤ 0.09——无曲内 30 s 重复。
- **run2（360 s，2026-12-03 06:04–06:10 CST）已确认**：音频 4–360 s 全程存在（360 s 为 `timeout -k 5 360` 杀死点），**run1 的 240 s 停止是 timeout/SIGTERM 假象**，非游戏行为。loop_count=0=无限循环与基线一致。
- 标题音乐循环周期 **约 69.0 s（DOSBox 时间）**：包络自相关峰值 69.0 s（相关 0.20，4–300 s；标题段 69.0 s=0.164 vs 73.54 s=0.072）；chroma 自相似标题段 lag 69 s=0.9452（峰值，68 s=0.877、70 s=0.869、73 s=0.796，对照均值 0.813）。波形 NCC 在循环 lag 处 ~0.03——OPL 自由运行相位所致，属预期，包络/chroma 才是可靠度量。
- 周期 69.0 s 对应：默认 tempo 500000 µs 时标称 68.64 s（+0.5%，DOSBox 时基漂移可解释）；FF51 tempo 535714 µs 时标称 73.54 s（-6.2%，无法用漂移解释）。
- 片头（10–30 s）与 +69 s 的 chroma 相似度 0.9042（对照 0.8678）——**片头即播 e18（约 4.1 s 起）**，main 的 `play_music(0x12,0)` 因同 id 为 no-op。
- **tempo 未完全定论**：onset BPM 在 run1 为 120–121、run2 标题段为 113.2/111.1（方法不稳定）；onset-train 相关基本打平（0.48 vs 0.50；0.32 vs 0.43）。决定性实验进行中：run3 将测试副本 FDMUS.DAT 中 e18 的唯一 FF51 由 535714 改为 267857（224 BPM），若 AIL 遵循 FF51 则周期应变为约 36.8 s，若忽略则保持约 69 s（见 §7）。
- 236 s 结构未解：无单曲为 236 s；e11（FF51 tempo 228.17 s + 4.1 s 起始 ≈ 232 s）最接近，但标题音乐按代码应为 e18。
- onset 自相关 top BPM：120–121（另有 100、~200）；包络自相关周期约 69 s（相关 0.31）；每 20 s 窗口 tempogram 噪声大（0–40 s 与 220–240 s 约 200 BPM，疑为 2×100 的倍频伪影；其余多为 100–112 BPM）。
- **待 run2**：标题单曲是否循环、周期是否匹配 FF51 tempo（73.54 s）或默认 tempo（68.64 s）、240 s 停止是否可复现。

## 5. 未确认 / 阻塞项

1. ~~loop_count=0 的无限循环语义与 run1 240 s 停止的矛盾（等 run2）。~~ **已解决**：run1 停止是 timeout 假象；run2 证实无限循环。
2. ~~AIL 是否遵循 FF51 tempo。~~ **已解决（run3）**：AIL 忽略 FF51，按默认 tempo 500000 µs/quarter 播放。
3. `FUN_0003702f(0x14)` 在 play_music 开头的用途。
4. 0x2695d 处 4-push 异常序列。
5. `FUN_0002670e` / `FUN_0002a43e` / `FUN_0002aa00` / `FUN_00026152` / 0x31xxx 调用点的事件归属（需与 F7 交叉）。
6. SAMPLE.BNK / SAMPLE.AD / SAMPLE.OPL 的作用。
7. 音效各 base（`[0x3b13]` / `[0x4153]` / `[0x414b]` / `[0x3b0f]`）对应的 FDOTHER 项；各样本索引对应的游戏事件；样本采样率（假定 11025 Hz）。
8. `FUN_00039805` 的确切身份（疑为 AIL_end_sample）。
9. 曲目识别方法：chroma/onset/音高匹配均未定论；标题单曲识别依赖循环周期测量（已确认 e18，周期约 69 s）与 FF51 实验（§7）。

## 7. FF51 篡改实验（run3，进行中）

- 方法：仅改测试副本 `/tmp/fd2-f8-copy/FDMUS.DAT` 中 e18 的唯一 FF51（EVNT+84）由 535714 µs 改为 267857 µs（224 BPM，时长减半），原版未动（`diff -r` 仅该文件不同，长度不变）。
- 预测：若 AIL 遵循 FF51，循环周期约 36.8 s（标称；DOSBox 时基漂移另计）；若忽略 FF51，周期保持约 69 s。
- 录音：`verification/f8-audio/orig-run3-patched-tempo.wav`（200 s，无输入），2026-12-03 06:15–06:19 CST。
- **结果（已确认）**：包络自相关峰值仍在 **69.01 s**（相关 0.231），36.8 s 处为 **-0.184**。AIL 忽略 FF51，按默认 tempo 500000 µs/quarter（120 BPM）播放；循环周期标称 68.64 s，DOSBox 时间约 69.0 s（+0.5% 时基漂移）。测试副本 FDMUS.DAT 已从原版恢复（`diff -r` 干净）。

## 6. 实现要点（已实施，见 `src/audio.{h,cpp}`）

- C++ XMIDI 播放器（SDL2 音频，44.1 kHz）：按 EVNT 事件流（delta + 音符长度、tempo、program/CC/pitch bend/modulation/sustain、声道音量、play_music 的淡入/淡出逻辑、loop_count 循环）。
- 音色：自研 2-op FM 合成（OPL 风格等效），非原版 OPL 芯片、非 SAMPLE.BNK（作用未确认；音乐走 MDI/OPL 驱动）。程序→FM 参数按 GM 家族映射（实际用到的 21 个 patch）。
- 触发与原版一致：标题自动播放 e18、地图按表 0x1e63、战斗/事件按调用点、音效按播放器调用点。
- 关键实现细节（实测修正）：
  - 鼓声持续时间取自 XMIDI 音符长度（否则 15 hits/s 的鼓点以固定 0.18 s 衰减重叠成连续噪声，抹平动态——port-run1a 实测）。
  - 音频池 48→96（e18 真实同时发声峰值仅 25，但 release 尾音 ~150–400 ms + 密集段 ~55 notes/s 使活动音色峰值达 48，48 池会偷音色丢音符）。
  - 主音量 0.08 + tanh 软限幅（防硬削波；port-run1 冒烟测试曾 RMS 0.72、峰值削波）。
  - 触发事件表、验收口径见 `F8-ACCEPTANCE.md`（待写）。
- 已知差异（见验收文档）：移植版动态比原版平（开场 0.14 vs 原版 0.08，中段 0.133 vs 原版 0.16–0.19）——原因待定（疑为 OPL 各 patch 输出电平不同，SBPRO2.MDI 的 patch bank 尚未提取）；移植版渲染完整 XMIDI 复音（峰值 25 发声 + release 尾音），原版 OPL2 仅 9 个 melodic 通道（驱动内部分配/偷音符，细节未确认）。
