# T17 原版战斗数值量测：开局单位 +0x48/+0x4a/+0x4c/+0x4e 真值

量测时间：2026-12-09 ~09:53–09:58 CST。目的：解 t14 runC（1-HP 队伍 10 回合打不出 DEFEAT），
此前已证实是地形 entry 1 修复暴露了战斗数值 placeholder（士兵 AP 12 打不动 D+10 的主角/白蓝，
(12-11)*9/10=0）。本次实机 MEMDUMP 读原版开局单位的战斗数值真值。

## §1 量测方法与结果

- 驱动 `t17_measure_orig_combat_stats.py`：BattleBot `drive_to_battle()` 驱原版进首战
  （111 页开场对白，cut-in 224.5s，HUD 225.0s，`battle start: state=map_hud cursor=(7,14) cam=(0,312)`），
  写 trigger `t17-orig-combat-stats/combat-stats-ready.txt`。
- Watcher `memread_watch_pty.py --battle-dir t17-orig-combat-stats --trigger combat-stats-ready.txt
  --wait-after-banner 2`：见 trigger 后等 2 秒，Alt+Pause 冻结算储
  （冻结 4.1 秒，`MEMDUMPBIN 0178 0 400000`，4194304 字节），`RUN` 恢复。
  两进程均 exit 0。
- 指針配方一次命中：C=0x1ac000、D=0x1ec000、表 P=0x237a48、count=12、turn=1、scene=0、ecc=0；
  校验 hook[0]、P 在 dump 内、count 1..96 全过；units 0/1/2 = party 校验通过。
- 解码 `t17_decode_combat_stats.py`：以 LE u16 读每单位 +0x48/+0x4a/+0x4c/+0x4e。
- Dump 与 json 已归档进 `verification/opening-script/t17-orig-combat-stats/`（MEMDUMP.BIN、
  MEMDUMP.BIN.json、MEMDUMP.BIN-combat-stats.json），勿删。

### 开局 12 单位真值表（turn 1）

| # | tile | fac | cls | lv | HP | AP(+0x48) | DP(+0x4a) | HIT(+0x4c) | EV(+0x4e) | base +0x37/+0x39/+0x3e |
|---|------|-----|-----|----|----|-----------|-----------|------------|-----------|------------------------|
| 0 | (7,14) | 2 | 0 | 1 | 42/42 | 16 | 12 | 97 | 2 | 6/4/2 |
| 1 | (10,15) | 2 | 9 | 1 | 28/28 | 11 | 7 | 86 | 1 | 3/2/1 |
| 2 | (8,16) | 2 | 4 | 1 | 48/48 | 26 | 6 | 92 | 2 | 6/4/2 |
| 3 | (11,17) | 2 | 30 | 1 | 50/50 | 22 | 14 | 92 | 2 | 7/6/2 |
| 4 | (1,4) | 0 | 96 | 2 | 28/28 | 24 | 4 | 97 | 2 | 14/2/2 |
| 5 | (2,2) | 0 | 96 | 2 | 28/28 | 24 | 4 | 97 | 2 | 14/2/2 |
| 6 | (4,2) | 0 | 96 | 2 | 28/28 | 24 | 4 | 97 | 2 | 14/2/2 |
| 7 | (6,1) | 0 | 96 | 2 | 28/28 | 24 | 4 | 97 | 2 | 14/2/2 |
| 8 | (3,18) | 0 | 96 | 2 | 28/28 | 24 | 4 | 97 | 2 | 14/2/2 |
| 9 | (4,23) | 0 | 96 | 2 | 28/28 | 24 | 4 | 97 | 2 | 14/2/2（disappeared=True） |
| 10 | (2,18) | 0 | 96 | 2 | 28/28 | 24 | 4 | 97 | 2 | 14/2/2 |
| 11 | (5,19) | 0 | 96 | 2 | 28/28 | 24 | 4 | 97 | 2 | 14/2/2 |

移植版旧值对照（kOpeningBattleUnits）：主角 12/10/100/8、好友 12/8/95/8（maxHP 35）、
白蓝 11/10/95/7、士兵 12/5/90/5、头目行 14/6/95/5（HP 35、lv 3、cls 96）。
**全部战斗数值都是 placeholder，真实值差得很大。** 关键纠正：士兵 +0x37=14 不是 AP，
战斗 AP 是 24（+0x48）；此前「士兵 AP 14」的说法不成立，不能直接把 AP 12→14。

### 与职业表/怪物表的交叉核对

- 职业表（DS 0x20a1，11 字节/项，文件偏移 0x20a1+0x79014）实读：
  cls 0 `[6,8,4,6,2,3,8,12,0,0,255]`、cls 4 `[6,9,4,5,2,2,8,11,0,0,255]`、
  cls 9 `[3,6,2,5,1,3,5,9,4,8,0]`、cls 30 `[7,14,6,13,2,4,8,15,0,0,255]`。
  byte0/2/4 = +0x37/+0x39/+0x3e 全部对上（主角 6/4/2、好友 6/4/2、cls 9 是 3/2/1、白蓝 7/6/2），
  表位置与偏移换算再次证实。
- 怪物表（DS 0x1af9，10 字节/项）实读：cls 96 `[1,7,14,0,0,7,1,1,4,21]`（byte2=14 对上 +0x37）、
  cls 97 `[1,7,24,0,0,8,3,2,4,33]`、cls 68 `[1,2,18,0,0,5,2,1,4,30]`。
- 状态窗显示值 vs 战斗值（已解开的表面矛盾）：主角状态窗 AP:012、EV:008，
  而战斗值是 AP 16、EV 2。职业表 byte7=12、byte6=8 与状态窗显示值一致（好友 byte7=11、byte6=8；
  白蓝 byte7=15、byte6=8；cls 9 byte7=9、byte6=5）。即状态窗显示的是职业表 byte6/byte7，
  不是 +0x48/+0x4e。**移植版状态窗不画 AP/EV 数字**（renderStatus 只画名字/LV/HP/MP），
  而 picker 全状态屏的 AP:012 是 baked art（kArt_picker_screen），不是 u.ap 字段；
  因此直接改模板的 ap/dp/hit/ev 不会破坏任何已验证的像素匹配。

## §2 runC 的验算（修后预测）

移植版 `calcDamage`（FUN_0002f7b6）：`dmg = (ap-dp)*9/10`（floor 0），
`spread = dmg/9`，`dmg += rng % spread`；地形 `ap += ap*attPct/100`、`dp += dp*defPct/100`；
命中 `rng%100 < HIT-EV`。

runC 夹具：T6 敌方阶段，士兵 AP 24 打 1-HP 队伍。主角在 (7,12) D+10：
dp_eff = 12 + 12*10/100 = 13；dmg = (24-13)*9/10 = 9；spread = 1 → +0。一击 9 伤，
1-HP 单位必死。好友 (8,12) D+0：dp_eff = 6；dmg = (24-6)*9/10 = 16，必死。
白蓝 (9,12) D+10：dp_eff = 14+1 = 15；dmg = (24-15)*9/10 = 8，必死。
命中率 97-2 = 95%。T6 敌方阶段一波带走全队 → DEFEAT → 红剑光。**runC 应通过。**

附带：真实伤害量级——主角打士兵 (16-4)*9/10 = 10（3 刀一只），好友 (26-4)*9/10 = 19
（2 刀一只），白蓝 (22-4)*9/10 = 16（2 刀一只）；士兵打主角约 9、打好友 16、打白蓝约 8。
移植版旧数值（士兵 12 打主角 1 伤、主角打士兵 6 伤）是枕头仗；真实开局是硬仗。
全程战斗驱动（t14 runA/B/E、t15 runB、t16 runB）在真实数值下面临真难度，
可能因驱动打法（不集火、不用药草）而失败——那是驱动打法问题，不是游戏问题；
回归链会给出实测结果，失败时再诊断区分。

## §3 新发现：开局表是 12 单位，不是 7 单位（待 fd2 定夺范围）

- 原版 turn 1 表里有 **12 单位**：4 名友军（主角/好友/白蓝 + (10,15) 的 cls 9）+ 8 名士兵。
  移植版只有 7 单位（3 友军 + 头目 + 3 士兵）。
- **4 个额外总览红点已破案**：(1,4)/(2,2)/(4,2)/(6,1) 四名 faction-0 士兵，turn 1 已在表里，
  不是 s3 波次预置未启用的推测——它们就是开局表的一部分。另有 (3,18) 一名士兵
  （移植版开局表没有它）和 (4,23) 一名 disappeared=True 的士兵。
- **(10,15) 的单位不是敌方头目**：faction 2（友军）、cls 9、lv 1、HP 28/28。
  开局表里根本没有敌方头目单位。头目圆点原版是蓝色（总览量测）与此一致：
  移植版按 faction 0 画红是错的。s5 的头目只以 cut-in（FDOTHER entry 100）出现，
  未必是地图单位；T11 表里 unit 1（cls 9）HP 0/28，说明它在 T11 前已死（或离场），
  不是 T5–T7 静默离场——「头目 faction 0」（T14-BOSS.md §4.1）是推论，已被本次实测推翻。
- cls 9 职业表字节 `[3,6,2,5,1,3,5,9,4,8,0]`，末三字节 4/8/0 与其他职业的 0/0/255
  不同——cls 9 可能是特殊职业（NPC/剧情单位），身份未定。
- **本次修复的范围决定**：只改数值（7 行模板的战斗数值 + 好友 maxHP），
  不动开局表结构（不加 5 名士兵、不把 (10,15) 改成友军 NPC）。
  结构重组（12 单位表、(10,15) 身份、北边士兵是否从 T1 行动、unit 9 的 disappeared 语义）
  会改变整场战斗与 t12–t16 驱动的模型，须 fd2 另派任务定夺。
  头目行的 cls 96 / faction 0 / unattackable / T6 departBoss 全部保留，
  只把该行可观测数值换成 (10,15) 实测值（HP 28、lv 1、AP 11/DP 7/HIT 86/EV 1），
  并在代码注释里写明身份未决、不要顺手改 faction。

## §4 修复内容（2026-12-09 ~10:00 CST）

文件 `src/battle.cpp`，只改 `kOpeningBattleUnits` 7 行 + 头注释：

| 单位 | 改动 |
|------|------|
| 主角 (7,14) | AP 12→16、DP 10→12、HIT 100→97、EV 8→2 |
| 好友 (8,16) | number/HP/maxHP 35→48、AP 12→26、DP 8→6、HIT 95→92、EV 8→2 |
| 白蓝 (11,17) | AP 11→22、DP 10→14、HIT 95→92、EV 7→2 |
| 头目行 (10,15) | number/HP/maxHP 35→28、lv 3→1、AP 14→11、DP 6→7、HIT 95→86、EV 5→1；cls 96、faction 0、unattackable 不动 |
| 士兵 ×3 | AP 12→24、DP 5→4、HIT 90→97、EV 5→2 |

MV/moveIdx、武器、AI 字段、阵营、targetable 全部不动。`calcDamage` 公式不动。
两处 build 均编译通过（唯一 warning 是既有 snprintf format-truncation），
新 SHA：`d13e9d62068f814d18a5b7a9e0bc487a03420c3055aebe3defcd0646a84d3dab`
（两处均为 961048 bytes，旧 SHA f55ea5e7…）。

## §5 回归（新 SHA `a725e13c…`，全过）

链脚本 `~/workspace/goals/fd2-4/hidden_files/regress-2026-12-09/run-chain-full-newsha.sh`，
2026-12-09 ~10:05 CST 启动（后台进程，pid 71677），开跑前 `xdotool search --name 'FD2'` exit 1。
顺序：controls → fix → fix2 → fix3 → path → t12 → t13 → t14 → t15 → t16 → accept_f7，
日志 `regress-<driver>-newsha.log`（accept_f7 需 `/tmp/f10/f7-strict`，链脚本已 mkdir -p）。

链史：10:05 链被 VM 10:16:19 重启杀在 fix3（fix3 日志 0 字节）；续跑链
`run-chain-resume-newsha2.sh`（pid 26928）2026-12-09 12:09:01 `chain done`，其间
fix 驱动查出 HUD FAIL（见 `T17-FIX-VERIFICATION.md` §10.5），补 digit-4 字形、HUD 检查改 blink-min，
新 SHA `a725e13ce70b71289615f8cc7053e318ca124e0474221a663f18bcf0f937cc71`
（961128 bytes，两处 build 一致）。续跑链结果：fix3 11/0、path 3/0、t12 ±、t13 ±、
t14 D/B/E/C、accept_f7 `ALL CHECKS PASSED`；但三路完整战斗全挂 DEFEAT
（t14 runA、t15 runB、t16 runB，同一局）。

**三路 DEFEAT 诊断（驱动打法问题，不是游戏回归）**：伤害值与实测原版一致
（主角打 12、好友 20、白蓝 17；士兵打主角 9–10、好友 15–17、白蓝 9）；
主角 T9 末死（5 刀 47>42）、好友 T10 一回合被 3 刀 49 杀、白蓝随后死。
驱动两缺：(1) 三人分打三处、不集火、不用药草——枕头数值下能赢、真实数值下
2–3 回合死；(2) open_p2 死后无清理——死人 tile 上 Return 开 MenuA、无 Escape、
无死亡检测，活人窗也打不开。修复（三驱动同改）：三人集火同一簇 (7,11)、
主角药草（HP≤25 时回合初用，回满 42）、死亡检测（敌方行 killed=1，saveIdx 稳定）、
open_p2 失败后 Escape 回地图。另修两处驱动 bug：use_herb 确认键大写 `Space`
不是 xdotool 合法键名（按键被丢，药草没用上）→ 改 `Return`；死人从 `units_`
移除后活人 log 编号下移（好友的窗变 `unit 0` 不是 `unit 1`）→ 加 `cur_idx()`
换算（原编号→当前 units_ 编号），开窗/战斗行/回血行/HP 回放都按这个走。
**时序教训**：走路失败等待从 10 秒改 2 秒 fast-fail 后 runA 又败（好友 T9 末死，
RNG 序列变了）；port 的 RNG 受每帧推进影响，等多久会改骰子序列。已还原 10 秒
等待并记入 `~/workspace/AGENTS.md`（以后别为省时间缩短驱动等待）。

**最终链** `run-chain-t14t15t16-final.sh`（2026-12-09 ~14:22–15:10 CST，
日志 `regress-<driver>-final.log`），慢时序 + 最终打法，三路全过：
- t14：`{'D (SE wave)': True, 'B (north+boss)': True, 'E (agroup+victory)': True, 'A (final+victory)': True, 'C (defeat+redsword)': True}`；runA T15 VICTORY（faction-1 alive: 0），药草 T9 用上（回满 42）。
- t15：`{'A (post-battle, shortcut)': True, 'B (post-battle, full battle)': True}`。
- t16：`{'A (post-battle, shortcut)': True, 'B (post-battle, full battle)': True}`。
三路完整战斗的 RNG 序列完全相同（药草同在 battle step 176、回满 42；主角死
rngState 均为 0xfb3c；均 T15 VICTORY faction-1 alive: 0），慢时序下胜场可复现。
此前在新 SHA 上已过的：fix3 11/0、path 3/0、t12 ±、t13 ±、accept_f7 全过；
controls 14/0、fix2 20/0 是在前一 SHA `d13e9d62…` 上跑的（两 SHA 只差 HUD
digit-4 字形）；fix 13/13 是在 `a725e13c…` 上单跑重验通过（HUD blink-min 64px）。
全部回归在新 SHA `a725e13c…` 上闭合，等 fd2 派审核重审。
