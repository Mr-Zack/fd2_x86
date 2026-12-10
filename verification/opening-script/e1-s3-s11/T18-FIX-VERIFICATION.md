# T18 修复验证：开局 12 单位表结构重组

任务 18（fd2 2026-12-09 23:56 派，优先执行）：把 `kOpeningBattleUnits`
重构成与原版实测一致的 12 单位表；(10,15) 改友军 cls 9；去掉头目行；
s5 cut-in 仍按任务 13 触发播，不动。调查见 `T18-INVESTIGATION.md`
（原版 T1/T2/T3 MEMDUMP + (10,15) 可控性，2026-12-10 00:05–00:12）。

新 SHA（两处 build 一致）：`901db3027c67c42335761c659642409bdc3be9c1b25defacb96806a60fb41f13`

## §1 改了什么（src）

### `src/battle.h`

- `BattleUnit` 新增 `bool disappeared = false;`（`targetable` 之后、
  `saveIdx` 之前）。对应原版单位记录 byte+5 bit 0：单位在表内但不在
  地图上，不画、不行动、不可选中、不计胜利或 s3、无总览圆点。
- 删除 `departBoss()` 声明与 `bossDeparted_` 成员。
- `loadOpeningBattle()` 注释改为 12 单位。

### `src/battle.cpp`：`kOpeningBattleUnits`（12 行，原版表顺序）

| idx | 单位 | tile | HP | MP | cls | AP/DP/HIT/EV | MV | faction |
|-----|------|------|----|----|-----|--------------|----|---------|
| 0 | 主角 | (7,14) | 42 | 0 | 0 | 16/12/97/2 | 4 | 2 |
| 1 | 法师 | (10,15) | 28 | 8 | 9 | 11/7/86/1 | 4 | 2 |
| 2 | 好友 | (8,16) | 48 | 0 | 4 | 26/6/92/2 | 7 | 2 |
| 3 | 白蓝 | (11,17) | 50 | 0 | 30 | 22/14/92/2 | 4 | 2 |
| 4–7 | 北兵 ×4 | (1,4)(2,2)(4,2)(6,1) | 28 | 0 | 96 | 24/4/97/2 | 4 | 0 |
| 8 | 南兵 | (3,18) | 28 | 0 | 96 | 24/4/97/2 | 4 | 0 |
| 9 | 消失兵 | (4,23) | 28 | 0 | 96 | 24/4/97/2 | 4 | 0 |
| 10 | 南兵 | (2,18) | 28 | 0 | 96 | 24/4/97/2 | 4 | 0 |
| 11 | 南兵 | (5,19) | 28 | 0 | 96 | 24/4/97/2 | 4 | 0 |

- 法师行：icon 109、名字 {0x035,0x036}、lv 1、weapon 52（range 1）、
  critIdx 5、mvrec 5、moveIdx 5、hasSpells/hasItems true、aiByte 0xce。
  数值（HP/MP/AP/DP/HIT/EV/MV/cat）为原版实测（T18 §6）；武器/法术/
  物品/aiByte 取自移植版 X3 u1 同一角色（未在开局实操验证，见 §6）。
- 9 号行尾显式 `disappeared=true`（其余行默认 false）。
- index 4 仍作 s3/波次士兵模板（8 行统计相同，模板只复制统计）。

### `src/battle.cpp`：连带逻辑

- `rebuildSprites()`：跳过 disappeared（mapUnits_ 与 units_ 等长同序，
  `syncMapUnits()` 按 index 同步不受影响）。
- `originalSoldiersDead()`：只检查 saveIdx 8/10/11（可见南边 3 兵）。
- `unitAtCursor()` / `unitAtCursorMut()` / `attackTargets()`：跳过
  disappeared。
- `checkBattleEnd()` / `livingFaction0Count()`：胜利判定排除 disappeared。
- `aiEnemyPhase()`：save 范围 7–23 → **0–63**（两遍）。0–23 是任务 18
  初版（开局敌军 save 4–11，原 7–23 会漏北兵 4–6）；0–63 是补正：
  末波在实战中 saveIdx 24–32（12 开局 + 4 s3 + 4 SE + 4 北 = 24 单位
  在前），0–23 会使整个实战末波静止——原版末波会打（S1 125 场），
  循环本就跳过非敌军与缺失 saveIdx，0–63 对 X3（save 0–23）安全。
  敌军按 save order 行动这一既有假设未改。
- `renderOverview()`：跳过 disappeared（(4,23) 无圆点）；法师得蓝点，
  4 名北兵得红点。
- `maybeSpawnWaves()`：删除 T6 `departBoss()` 调用；东南 T4、北边 T6、
  末波排程保留。
- 删除 `departBoss()` 定义与全部 `bossDeparted_` 赋值。
- `spawnS3Reinforcements()`：saveIdx 改 max+1（不用 `units_.size()`；
  南兵死后 erase，消失兵仍占 saveIdx 9，size 会重号）。
- `loadOpeningBattle()`：`units[1].spells = {0}`；删除
  `bossDeparted_=false`。
- 场景夹具：`opening-s3` 删南兵 8/10/11（留北兵与消失兵）；
  `opening-t6` 同上，s3 增援与东南波 max+1；
  `opening-final` 仍删全部敌军（只留 4 友军）；
  `opening-defeat` 扩到 4 友军 + 4 攻击者
  （kDefeatTiles (7,12)(8,12)(9,12)(10,12)，
  kAttackerTiles (7,13)(8,13)(9,13)(10,13)，攻击者 saveIdx 14–17）；
  `opening-agroup` / `opening-victory` 由 final 派生，自动得 4 友军，
  仅日志/注释「3 friendlies」改「4 friendlies」。
- `src/main.cpp`：opening-t6 帮助文本与开局表注释改为 12-unit。
  s5 的 boss cut-in 代码未动（那是头目全身像 cut-in，不是单位表头目行）。

## §2 驱动更新（4 友军模型：主角 0、法师 1、好友 2、白蓝 3）

- `t17_verify_controls.py`：test 8 期望改法师 (10,15)（Esc 跳下一未动
  友军，旧期望好友 (8,16) 是旧 index 1）。
- `t17_verify_fix_port.py` / `t17_verify_fix2_port.py`：敌方状态窗
  测试由「头目 (10,15)」改南兵 (5,19)（units_ index 11）；新增
  `walk_cursor_to`（读 log 游标位置逐格走，防丢键）。
  fix 的 MenuA 测试改走 (9,14)。
- `t17_verify_fix3_port.py` §2：T2 改原地开 p2（case A）。原因：
  T1 主角走 (5,16) 待命后，3 名南兵在 T1 敌方阶段即围上来
  （(4,16)/(5,17)/(6,16)，主角 42→9），主角被围死、无法走到
  (5,18)；反正士兵已在邻格，攻击目标不缺。
- `t12_drive_port_s3.py` / `t13_drive_port_s5s6.py`：`end_turn` 改
  多候选格（(7,13) 起 12 格）并验证 MenuA 真开（士兵从 T1 行动，
  可能占 (7,13)；占格时开的是状态窗，须 Esc 换格）。
- `t14_drive_port_waves.py` / `t15_drive_port_s7s8s9.py` /
  `t16_regression_s7s8s9.py`：FRIENDLY_START/MV、HP、死亡/血量
  追踪（regex `[012]`→`[0-3]`、alive (0,1,2)→(0,1,2,3)）、
  combat_turn (0,1,2)→(0,1,2,3)。t14 runB 重写为纯北波测试
  （删头目不可攻击测试与 boss departs 等待；(10,15) 是友军法师，
  无头目离场）。
- t12/t13 的 s5 cut-in（FDOTHER entry 100）未动；accept_f7 无头目引用。

## §3 回归（SHA 901db30，2026-12-10）

### 快批（任务 17 战斗控制，无回退）——全部通过

| 驱动 | 结果 |
|------|------|
| t17_verify_controls | 14/0 |
| t17_verify_fix_port | 13/0 |
| t17_verify_fix2_port | 20/0 |
| t17_verify_fix3_port | 10/0 |
| t17_verify_path_port | 3/0 |

日志 `~/workspace/goals/fd2-4/hidden_files/regress-2026-12-10/regress-*-t18b.log`。
首轮快批（旧 SHA 3e041ae + 旧驱动期望）曾报 controls 13/1（test 8
旧期望）、fix 4 fail、fix2 17/3、fix3 崩溃（T2 走路），均为驱动
按旧模型所致，非游戏回退；按 §2 更新驱动后重跑全过。

### t12–t16 + accept_f7

- **t12 (s3)：RESULTS positive=True negative=True，exit 0。** runA s3
  12 块头像匹配 0.992–1.000；runB 3 回合无 s3 触发。日志
  `regress-t12_drive_port_s3-t18.log`。
- **t13 (s5/s6)：RESULTS positive=True negative=True，exit 0。** runA
  s5 11 块 0.988–1.000、s6 6 块 0.963–1.000、cut-in 1.0；runB 无 s5/s6。
  日志 `regress-t13_drive_port_s5s6-t18.log`。
- **t14（波次）：VM ~02:00 重启杀链；续跑又被 VM ~02:17 重启杀在 runA
  T9。** 已闭合 runD（SE 波次，T5 到达）、runB（s6 + 北波，T7 到达）、
  runE（VICTORY，faction-1 alive: 4）。runA 在续跑中暴露驱动 bug，
  2026-12-10 ~02:30 初诊为「walk_cursor_to 不校验游标、法师与好友
  位置互换」是**误诊**。真因（~02:55 落定）：法师在 T9 玩家回合打
  龙时被龙反撃 16 击杀（法师只剩 12 HP），死后从 units_ 移除，好友
  从 index 2 下移到 index 1；但驱动的 `update_deaths`/`update_hp`
  只认敌方回合 `killed=1` 行，玩家回合反撃致死没有 killed=1 行，
  `self.dead` 始终为空，`cur_idx(2)` 仍算 2，驱动等 `status window
  (unit 2)` 永远等不到（好友的窗已是 unit 1），全队开窗连锁失败、
  空转。已修（t14/t15/t16 三文件）：`update_hp` 在反撃扣血与
  targetHp 回放时 HP<=0 即记死（反撃致死在回放中途即进 dead，
  后续 index 映射用移位后的幸存者）；`update_deaths` 先调
  `update_hp` 再补敌方回合 killed=1。另注意：法师打龙每次吃约
  16 反撃（28 HP 两击即死），法师阵亡是可预期的战斗结果，驱动
  现能正确处理（跳过死者、其余三人继续），不影响胜负判定本身。
  日志 `regress-t14_drive_port_waves-t18.log`（首跑，D/B 已闭合）、
  `regress-t14_drive_port_waves-t18-ac.log`（续跑 A/C，旧驱动空转
  版）、`regress-t14_drive_port_waves-t18-ac-dbg.log`（临时 DBG
  二进制 62f542a1 版，已 revert，二进制已回 901db30）。
- **t14（波次）：全闭合。** runD（SE 波次，T5 到达）、runB（s6 + 北波，
  T7 到达）、runE（VICTORY，faction-1 alive: 4）此前已闭合；runA
  在驱动死亡追踪修复后重跑通过：**VICTORY（T12，faction-1 alive:
  2）**；runC 通过：**DEFEAT + 红剑光**（bright left=0.116
  right=0.154 red-frac=0.045）。RESULTS (A/C only) True/True，
  exit 0。日志 `regress-t14_drive_port_waves-t18-ac.log`。
- **t15（战后 s7/s8/s9）：RESULTS {'A': True, 'B': True}，exit 0。**
  runA（shortcut）与 runB（完整战斗，T12 VICTORY）均播 s7/s8/s9，
  头像匹配 0.966–1.000，儿子入队、切城镇商店。日志
  `regress-t15_drive_port_s7s8s9-t18.log`。
- **t16（战后回归）：RESULTS {'A': True, 'B': True}，exit 0。**
  runA（shortcut）与 runB（完整战斗，T12 VICTORY）均过，战后
  头像全 >= 0.9。日志 `regress-t16_regression_s7s8s9-t18.log`。
- **accept_f7：ALL CHECKS PASSED，exit 0。** 日志
  `regress-accept_f7-t18.log`（2026-12-10 03:38 CST 新跑）。
  任务 17 战斗控制无回退。

## §4 未做（任务 18 范围外）

- p1 游标顶行异常；总览残留（外背景、缩放动画、圆点相位）；
  波次确认机制；红剑光补全；战斗相机；父子生成时序；
  S1 (9,14) 覆写不动。

## §5 待验证假设与遗留

- **(4,23) 永不出现是假设**（T18 §4）：T1–T3 始终 disappeared，
  更晚回合是否出现未直接量测。实现按「永不出现、胜利判定与 s3
  计数均排除」处理；若后续量测证实它在某回合出现，再补。
- **法师武器/法术/物品/aiByte 取自 X3 u1**（同一角色），未在原版
  开局实操攻击/施法/开物品菜单直接验证。
- **疑似反撃机制**（T18 §5）：移植版无反撃，是战斗机制缺口，
  须另派任务确认与实现；不在任务 18 范围。
- **末波在实战中是否行动**：原版 S1 125 场显示末波会打；移植版
  AI 范围已扩到 0–63 覆盖实战末波 saveIdx 24–32。t14 runA 用
  opening-final 场景（末波 saveIdx 4–12，本就在范围内），故该
  扩范围不影响 runA；影响实战（t15/t16）。
- 消失兵在移植版 flood 中仍被 `isEnemyTile` 视为敌军占格并阻挡
  移动（与既有「所有敌军阻挡」一致；REA `0x146d1` 标记条件另有
  细节，任务 18 未改 flood 阻挡规则）。
- 新 AI 让 8 名士兵从 T1 行动，完整战斗难度与 RNG 序列都变；
  t14/t15/t16 驱动已按新模型更新，战术（四人集火 (7,11)、主角
  药草）待实跑验证。

## §6 审核 FAIL 后修复 NC-1：法师 UnitTurn MP 条颜色（新 SHA 2a76de63）

- **审核结论**：2026-12-10 ~04:00 FAIL，1 项不符合——法师
  UnitTurn 状态窗 MP 条原版黄绿、移植版红。报告
  `goals/fd2-4/hidden_files/audit-t18/AUDIT-REPORT-T18.md`。
- **根因**：`src/battle.cpp` UnitTurn MP>0 分支把主角空 MP 槽的
  红色（fill 37 / main 35）复用作填充色，注释已承认当时未验证。
- **修复**：`drawUnitBar(39, fillLen, 37, 35, 35)` →
  `drawUnitBar(39, fillLen, 165, 157, 155)`。三索引取自原版帧
  RGB 对 FDOTHER entry 0（战斗调色板）DAC 的精确匹配（6-bit
  转 8-bit `(v<<2)|(v>>4)`）：上/亮 155=(142,182,20)、体/中
  157=(101,150,12)、下/暗 165=(52,101,12)。与 HP 条的取法一致
  （fillHi=底暗、fillMain=体、track=上亮：HP 用 199/197/195）。
  同三索引独立状态窗（F2/Home）早已在用（drawBar 157/155/165），
  故该窗无需改动；主角空 MP 槽（maxMp==0 的 else 分支，红 35/37）
  未动。
- **顺手改 log 文本**：`src/main.cpp` 2550 行
  `opening battle loaded (map 0, 7 units, ...)` → 12 units；同类
  1888 行 `(first battle, map 0, 7 units)` 也改成 12 units。
- **定点验证**（驱动
  `verification/opening-script/t18_verify_mpbar_fix.py`，新 SHA）：
  法师 UnitTurn MP 条区（x29..132, y40..44）对原版
  `t18-orig-north/cls9-after-space.png` 6 帧 blink-min 均为 0px；
  主角空 MP 槽对原版主角帧 `t17-orig-controls/A-after-space.png`
  MP 条区 0px（仍为红，未动）；法师 F2 独立状态窗 MP 条体主色
  (101,150,12) 黄绿。3/3 通过，日志
  `regress-t18-mpbar-fix2.log`。
- **全回归（新 SHA 2a76de63，build/build-final 一致）**：快批
  controls 14/0、fix 13/0、fix2 20/0、fix3 10/0、path 3/0；
  t12±、t13±；t14 D/B/E/A/C 全过（runA T12 VICTORY alive 2，
  runC DEFEAT+红剑光 0.116/0.154/0.045，与任务 18 轮一致）；
  t15 A/B、t16 A/B 全过；accept_f7 ALL CHECKS PASSED。11 个驱动
  exit 均为 0。日志 `regress-*-t18fix.log`，链
  `run-chain-t18fix.sh` / `chain-t18fix.out`。
  任务 17 战斗控制无回退。

## §7 审核重审 FAIL 后修复 NC-2：小蓝字形「8」缺 1 像素（新 SHA 89358412）

- **审核结论**：2026-12-10 ~10:02 FAIL，新发现 1 项不符合——法师
  UnitTurn 状态窗全窗对原版差 2px，HP「028」与 MP「008」的个位
  「8」各 1 像素（x152 y33、x152 y42），原版调色板 74
  `(40,69,138)`，移植版调色板 73 背景色透出。NC-1 已归零（MP 条
  8 帧 blink-min 0px，三索引 155/157/165 经审核独立验证为 DAC
  全表唯一匹配）。报告
  `goals/fd2-4/hidden_files/audit-t18-fix/AUDIT-REPORT-T18-REAUDIT.md`。
- **根因**：`src/battle_font.inc` 的 `kBattle_b8`（6×8 小蓝字形
  「8」）第 3 行第 5 列为 233（透明），原版该像素为 74。
- **战报核实（先核实再改，按 fd2 要求）**：该字形与战报数字
  「100000083」的「8」共用，提取源为原版战报帧
  `verification/f7-battle/f7E-menu-space-ret.png`（native 裁剪
  root[201:601, 192:832][::2,::2]）。核实结果：战报原版帧里
  「8」的第 3 行第 5 列像素（181,179）确为 `(40,69,138)` =
  调色板 74；战报数字盒背景（盒顶行 y175）亦为 74——提取时该
  74 墨色像素被误读为背景/透明。状态窗原版帧证明它是墨色：
  状态窗背景是 73，法师原版帧在 x152 y33/y42 仍显示 74，
  只能是字形墨色。结论：直接改共用字形，且对战报无影响——
  74 墨色盖在 74 盒底上，与透明露出 74 盒底渲染完全相同。
  附带核对：entry 0 调色板 173=(166,195,239)、169=(211,227,251)、
  177=(121,162,227)、75=(28,52,117)，与战报原版帧「8」各像素
  一致（先前按 173/169 为黄色核对是误读，实际为浅蓝）。
- **修复**：`kBattle_b8[3*6+5]`（第 23 个元素）由 233 改为 74，
  注释已说明误读原因与战报无影响的理由。只改 1 个字节。
- **定点验证**（驱动
  `verification/opening-script/t18_verify_digit8_fix.py`，新 SHA）：
  1. 法师 UnitTurn 状态窗全窗（x9..156、y9..50）对原版
     `cls9-after-space.png` 6 帧 blink-min 均为 0px（NC-2 归零）；
  2. MP 条区仍 0px（NC-1 未回退）；
  3. 主角 UnitTurn 全窗对原版主角帧 4 帧 blink-min 0px；
  4. 战报（script 模式战报序列）对原版战报帧差 178px，等于
     accept_f7 既有阈值；差值分析：数字盒内 0px、「8」字形内
     0px、(181,179) 两边同为 (40,69,138)，178px 全在盒外框边
     既有残留。4/4 通过，日志 `regress-t18-digit8-fix.log`。
- **全回归（新 SHA 89358412，build/build-final 一致）**：快批
  controls 14/0、fix 13/0、fix2 20/0、fix3 10/0、path 3/0；
  t12±、t13±；t14 D/B/E/A/C 全过（runA T12 VICTORY alive 2，
  runE VICTORY alive 4，runC DEFEAT+红剑光 0.116/0.154/0.045）；
  t15 A/B、t16 A/B 全过；accept_f7 ALL CHECKS PASSED。11 个驱动
  exit 均为 0。链中途被 VM 重启打断一次（t14 runE 进行时，
  Xvfb 消失），按 `swarm-resume.sh` 恢复后从 t14 续跑
  （`run-chain-t18fix2-resume.sh`），t12/t13 已通过不重跑。
  日志 `regress-*-t18fix2.log`，链 `run-chain-t18fix2.sh` /
  `chain-t18fix2.out` 与 `run-chain-t18fix2-resume.sh` /
  `chain-t18fix2-resume.out`。任务 17 战斗控制无回退。
