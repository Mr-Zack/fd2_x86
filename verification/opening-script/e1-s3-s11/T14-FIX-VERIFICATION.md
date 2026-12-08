# T14 驗證記錄：波次與頭目

任務 14（fd2-4）。實作波次調度（東南 T4、北邊 T6、末波條件觸發）+ 頭目不可攻擊／靜默離場 +
勝利判定改為「無 faction-0 敵軍且波次耗盡」+ 滅隊紅劍光動畫 + 士兵數值修正（HP 25→28、lv 5→2）。
驗證：移植版驅動 `t14_drive_port_waves.py`，五路 runD/runB/runE/runA/runC。
**結果：五路全通過。**runD 東南波次、runB 北邊波次＋頭目、runE A 組存活下 Victory、runA 末波＋Victory、
runC DEFEAT＋紅劍光。
**fd2 判定：（待判定）。**

## 1. 實作範圍

改動（`~/workspace/fd2_x86/src/`，`build` 與 `build-final` 兩邊同版、均編過）：

- `battle.h`：`BattleUnit` 新增 `faction`（0=敵方 B 組計入勝利、1=敵方 A 組不計入、2=友軍，
  預設 0 使舊表行為不變）與 `targetable`（false=永遠不能當攻擊目標，開局頭目用）；
  新增波次／頭目狀態 `seWaveSpawned_/northWaveSpawned_/finalWaveSpawned_/turnStartFaction0_/bossDeparted_`；
  新增方法 `maybeSpawnWaves/livingFaction0Count/wavesExhausted/departBoss/spawnWaveUnit/spawnSEWave/
  spawnNorthWave/spawnFinalWave`，以及驗收場景 `applyScenarioOpeningT6/applyScenarioOpeningFinal/
  applyScenarioOpeningAGroup/applyScenarioOpeningDefeat`（在既有 `applyScenarioOpeningS3` 旁）。
- `battle.cpp`：
  - `kOpeningBattleUnits`：7 名開局單位補 faction/targetable（主角／好友／白藍 `2, true`；頭目 `0, false`；
    3 名士兵 `0, true`）。3 名士兵改 HP/maxHP **28**、level **2**（T11 內存表量測值；原 25／lv 5）。
    s3 增援複製士兵模板，自動繼承修正值。頭目數值未改（HP 35／cls 96／lv 3 仍 placeholder，cls 96 極可能不對）；
    好友 HP 未改（仍 35；T11 分析應為 48，待 fd2 定奪）。
  - `loadOpeningBattle()`：重置波次旗標與 `bossDeparted_=false`，`turnStartFaction0_ = livingFaction0Count()`（=4）。
  - `checkBattleEnd()`：Victory 當且僅當「無存活 faction-0 敵軍」**且** `wavesExhausted()`；Defeat 不變。
    非開局戰鬥（`openingStoryEvents_ == false`）`wavesExhausted()` 回 true，X3 行為不變。
  - `attackTargets()`：跳過 `!targetable`。`computeP2Flags()` 由 `attackTargets().empty()` 決定攻擊開關，
    故僅剩頭目在射程內時 p2 攻擊槽自動禁用，TargetSelect 游標也不落在頭目格。
  - `spawnWaveUnit(tmpl, x, y)`：佔格時按偏移表找附近空格；`acted=true`（跳過生成當回合敵方階段，與 s3 同規則）；
    saveIdx 用現有最大值 +1（不用 `units_.size()`——頭目 T6 離場使 `units_` 縮 1，末波再用 size 會撞上活著的
    北邊波次單位 saveIdx 18；此 bug 已修）。
  - `spawnSEWave()`：T4 敵方階段，4 名士兵 (13,19)/(14,18)/(16,18)/(17,18)。
  - `spawnNorthWave()`：T6 敵方階段，4 名士兵 (8,8)/(8,9)/(8,10)/(9,10)。
  - `spawnFinalWave()`：末波 = 龍 1 + 士兵 4 + A 組 4。
    龍：iconBase `97*12+1=1165`、HP 72、lv 3、cls 97、faction 0，生成格 (10,13)（龍的 T11 位置）。
    A 組：iconBase `68*12+1=817`、HP 36、lv 2、cls 68、faction 1，生成格 (8,8)/(8,9)/(9,10)/(9,11)。
    士兵 4 名：生成格 (6,10)/(6,11)/(7,11)/(8,11)（s3 區域）。
    AP/DP/MV 保留士兵模板 placeholder（12/5/4），**不套內存表 24/9/6、10/4/2**（映射未確認）。
    龍／A 組圖標 1165／817 由 `iconBase = cls*12+1` 規則推導（已驗證 cls 0/4/30/96 四組符合；頭目 icon 109 是例外），
    非直接量測。A 組數量 4 是假設（T11 表共 4 條 A 組記錄、無更早波次已知帶 A 組）。
  - `maybeSpawnWaves()`（`advanceEnemies()` 開頭呼叫，`state_ == EnemyPhase` 時）：
    T4 且未刷 → SE；T6 且未刷 → 北邊；T6 且頭目未離場 → `departBoss()`；
    末波條件 = `!finalWaveSpawned_ && seWaveSpawned_ && northWaveSpawned_ && turn_ >= 7 && turnStartFaction0_ == 0`。
    鉤子點選在 `advanceEnemies()` 開頭（不是 END 確認時）：s6 在 T6 pre-banner 播，頭目應在 s6 播完後、
    T6 敵方階段 AI 真跑時才離場，符合原版時序（55 場 s6 在 T6 橫幅前播、頭目在 T6 敵方階段內走）。
  - `departBoss()`：找第一個 `isEnemy && !targetable` 單位，靜默刪除（不重新分配其餘單位 saveIdx），
    `bossDeparted_=true`。
  - `advancePhase()` 的 PlayerPhase 分支：`++turn_` 後記錄 `turnStartFaction0_ = livingFaction0Count()`。
  - 驗收場景：`opening-t6`（T6 開局：3 友軍 + 頭目 + 4 名 s3 增援 + 4 名東南士兵，s6 armed）；
    `opening-final`（T7 開局：只有 3 友軍，0 名 faction-0，末波待刷）；
    `opening-agroup`（T7 開局：3 友軍 + 4 名 A 組，0 名 faction-0，波次已耗盡，隔離 faction-1 規則）；
    `opening-defeat`（T6 開局：3 友軍 hp/maxHp 皆 1、row 12 集群，3 名東南士兵貼身，滅隊轉場夾具）。
- `main.cpp`：
  - 新增 `playRedSword(...)`（在 `playBossCutin` 之後）：按 FDOTHER entry 0 戰鬥調色盤找最近索引
    （白霧 (186,211,239)、暗紅 (32,0,0)、亮紅 (154,0,0)、藍 (28,52,117)、橙 (182,89,48)、純紅 (255,0,0)）；
    黑底 + 左右細波浪霧邊（密集列左 x23–28、右 x279–285）+ 7 道 C 路量測的貝塞爾劍痕（縱向滾動、wrap）+
    transient 藍掃／橙痕；約 10 fps 跑約 3.5 秒或任意鍵跳過；之後全屏純紅 600 ms。
    動畫前排空 SDL 事件佇列（避免戰鬥殘留按鍵在第 0 幀跳過動畫）；**前 1500 ms 內的按鍵不算跳過**
    （觸發敵方階段的那次 Return 會晚到約 0.82 秒，不是刻意跳過——runC 實測第 9 幀被它跳過，見 §7）。
    第 10 幀的 framebuffer + 調色盤存到 `/tmp/redsword-frame10.bin`、`/tmp/redsword-palette.bin`
    （runC 驗證掛鉤：port 在動畫後約 4 秒退出，X 截圖抓不到，見 §5）。
  - `runOpeningBattle` 主迴圈勝負出口：Defeat 時先呼叫 `playRedSword(...)` 再結束；Victory 仍直接結束
    （原版 s7→s8→s9 戰後序列屬任務 15，本次只修勝利條件）。
  - 結果行加 faction-1 存活數：`battle result: VICTORY/DEFEAT (faction-1 alive: N)`（只加 log，不改行為；
    單獨的 VICTORY 行無法證明 A 組存活下判勝）。
  - 場景接線：`opening-s3/opening-t6/opening-final/opening-agroup/opening-defeat` 五分支；`usage()` 同步補說明。

**移植版既有行為（影響驗證設計，未改）：** 敵方 AI `aiEnemyPhase()` 只跑 saveIdx 7–23。
頭目（3）本來就不會攻擊（與原版一致，load-bearing，別「修」AI 迴圈範圍）；原配士兵（4–6）也不動；
s3 以後波次士兵（saveIdx ≥7）正常行動。末波同理：龍（saveIdx 3）與士兵 4/5/6 不動，
只有士兵 7 與 A 組 8–11 會南下攻擊——隊伍須自己走上北邊去打靜止單位（runA 實測）。
白藍是近戰（weaponId 72、minR/maxR 1），驅動按此走位。

## 2. 波次時序與組成

驅動 `t14_drive_port_waves.py`，輸出 `t14-port-waves/{runD,runB,runE,runA,runC}/`，總 log `t14-port-waves-run.log`。
每一路都先真跑完整開場鏈（e33 s0→樓梯→s1→fade→s2–s5→e32 s0–s9→e1 s0–s2→`opening battle loaded`，約 170 秒）再進戰鬥。

### runD（東南波次，live arc）— 通過

`--battle-scenario opening-s3` → END T3（s11+s3）→ 推進到 T4 → END T4 → T5 開局截圖。
證據（`t14-port-waves/runD/port-run.log`）：

```
scenario opening-s3: turn 3, 4 units (3 original soldiers removed), camera (0,312)
s3 story event triggered (turn 3 END, 3 original soldiers dead)
s3 story event played (s11 + s3), reinforcements spawned
SE wave spawned (T4 enemy phase): 4 soldiers (13,19)/(14,18)/(16,18)/(17,18); units=12
```

T5 截圖 `port-t5-se-corner.png`（南邊相機，東南士兵在右緣可見）。與原版 55/58 場一致
（T4 敵方階段刷出、落點 (13,19)/(14,18)/(16,18)/(17,18) 兩場完全相同）。

### runB（北邊波次＋頭目，T6）— 通過

`--battle-scenario opening-t6` → 先驗頭目不可攻擊 → END T6（s6 先播）→ 推進敵方階段 → T7 開局截圖。
證據（`t14-port-waves/runB/port-run.log`）：

```
scenario opening-t6: turn 6, 12 units (boss + 4 s3 + 4 SE), s6 armed, camera (0,312)
s6 story event triggered (turn 6 END, s5 played)
s6 story event played
north wave spawned (T6 enemy phase): 4 soldiers (8,8)/(8,9)/(8,10)/(9,10); units=16
boss departs (T6 enemy phase): saveIdx=3 at (10,15), silently removed
```

- 北邊波次與原版 25/28/29 場一致（T6 敵方階段刷出、落點 (8,8)/(8,9)/(8,10)/(9,10) 三場完全相同）。
- 頭目離場：T6 敵方階段、靜默、無對話／無 cut-in。離場時機取窗口 T5–T7 的中位數 T6（誤差 ≤1 回合），
  觸發未證實（見 §8）。
- 注意：T7 截圖 `port-t7-north.png` 是南邊相機，北邊波次（rows 8–10）在畫面外、頭目離場也拍不到；
  北波落點與頭目離場以 log 行為主證據，截圖為輔。

### runA（末波＋勝利）— 通過

`--battle-scenario opening-final` → END T7 → 末波刷出 → T8 截圖 → 戰鬥迴圈（回合 8–40）→ 斷言 Victory。
證據（`t14-port-waves/runA/port-run.log`，現行重跑）：

```
scenario opening-final: turn 7, 3 units (friendlies only), final wave pending, camera (0,312)
final wave spawned: dragon + soldiers + A-group (9 units); units=12
battle result: VICTORY (faction-1 alive: 0)
```

- 末波刷出每一輪都證實（`final wave spawned... units=12`）。T8 截圖 `port-t8-final-wave.png` 是南邊相機，
  末波在北邊小屋拍不到；組成以 spawn log 行 + 戰鬥 log 為證。
- 完整戰鬥：驅動時間 [801.8] combat turn 26、[809.7] 主角攻擊 (6,10)、[810.7] `VICTORY (faction-1 alive: 0)`。
  7 次玩家 KILL + 2 次反擊擊殺 = 9 名敵人全死，A 組全滅（26 回合磨下來 A 組被反擊磨死）。
  **殺光 faction-0 → Victory 本身成立**；faction-1 規則改由 runE 證明（見 §4），runA 只斷言 Victory。
- 早期兩輪也曾打到 Victory（13:34 第五次嘗試、白藍 T23 打死龍；14:11 前重跑 `VICTORY (faction-1 alive: 0)`），
  但 `port-run.log` 已被後續重跑覆蓋，結果只剩本旁聊記錄；現行 log 是放寬斷言後重跑通過的那輪。

## 3. 頭目不可攻擊（runB 正向驗證）

`--battle-scenario opening-t6`：好友 (8,16) 走到 (9,16)（距頭目 (10,15) 曼哈頓 2 格，好友射程 2），
開 p2，按 Up（攻擊槽）+ Return，**全程無 `p2 attack -> target select`**（計數 = 0），與原版 battle 44/45 的禁用一致
（原版三人、距離 1 與 2、T3 與 T6 窗口，p2 全部禁用 0.748–0.979；全場掃查 918 次攻擊，0 次打中頭目）。
Escape 還原好友 (8,16) 後繼續 END T6。
頭目 HP／職業／等級仍未量測（不可攻擊故開不了狀態窗；T11 表中無可辨認記錄）；移植版 HP 35／cls 96／lv 3 全是
placeholder，cls 96 極可能不對。Return 在頭目格開狀態窗的行為未量測（暫按普通敵軍處理）。

## 4. 勝利判定（runA + runE）

### runE（A 組存活下 Victory）— 通過

`--battle-scenario opening-agroup` → END T7 → `advance_phase()` → Victory。
證據（`t14-port-waves/runE/port-run.log`）：

```
scenario opening-final: turn 7, 3 units (friendlies only), final wave pending, camera (0,312)
scenario opening-agroup: turn 7, 7 units (3 friendlies + 4 A-group, 0 faction-0), waves exhausted
battle result: VICTORY (faction-1 alive: 4)
```

意義：4 名 A 組全活著、零 faction-0、波次耗盡，Victory 照常觸發——**faction 1 不阻擋勝利已乾淨證實**，
不再依賴 runA 完整戰鬥裡 A 組是否恰好存活。`opening-agroup` 是驗證用聚焦場景（完整末波戰鬥裡 A 組會在龍死之前
被反擊磨死，30 回合戰鬥無法隔離 faction-1 規則）。

### runA（殺光不贏 → 波次耗盡才贏）— 通過

見 §2：末波刷出前（T7 開局 0 名 faction-0、但 `finalWaveSpawned_=false`）不判 Victory；
末波殺光後（`finalWaveSpawned_=true` 且無存活 faction-0）才判 Victory。
與原版一致：53 場 T9、56 場 T8 殺光可見敵人但 s9 不播（波次未耗盡，下一波已排程）；
125 場第五次嘗試 T11/T12 0 敵人仍不結束，T12 敵方階段播 s7、T13 玩家階段末播 s8、1.13 秒後接 s9、切城鎮。
**勝利後不播 s7/s8/s9、不切城鎮**（任務 15 範圍，本次只修勝利條件）。

## 5. 紅劍光（runC）— 通過

`--battle-scenario opening-defeat` → 不行動連續 END（T6 先播 s6）讓敵軍殺光隊伍 → DEFEAT → 紅劍光。
證據（`t14-port-waves/runC/port-run.log`）：

```
battle result: DEFEAT (faction-1 alive: 0)
red sword: palette indices white=171 red=39/34 blue=75 orange=46 full-red=10
red sword: animation ran 35 frames (3.56 s)
ok (opening complete, battle done)
```

驅動量測（`t14-port-waves-run.log`）：`runC: red-sword frame: bright left=0.116 right=0.154 red-frac=0.045`，
斷言通過（門檻見下）。`runC: True`。

### 像素對照（移植版第 10 幀 vs 原版 t5-10）

| 指標 | 原版 t5-10 | 移植版 fb10 | 說明 |
|---|---|---|---|
| 霧邊亮度 左（x17–63） | 0.106 | 0.116 | 細波浪霧邊，密度接近 |
| 霧邊亮度 右（x255–293） | 0.145 | 0.154 | 同上 |
| 紅像素比例 | 0.035 | 0.045 | 劍痕略粗，見下 |
| 黑底比例 | 0.896 | 0.911 | 接近 |

對照圖 `t14-port-waves/runC/cmp-redsword-2x.png`（左原版、右移植版）與渲染幀 `port-redsword-fb10-2x.png`：
黑底 + 左右細波浪霧邊（淡藍 (186,211,243)）+ 7 道暗紅彎曲劍痕（帶亮紅邊點），結構與原版一致。
劍痕半徑已由 4 改 3（原版紅像素 2235、red-frac 0.035；半徑 4 時移植版 0.059，多約 70%；
半徑 3 後 0.045，仍略高於原版，屬近似）。

### 驗證方法說明（X 截圖為何不能用）

- port 在 DEFEAT 後約 4 秒（動畫 3.56 秒 + 純紅 600 ms）即退出，`import` 擷取有延遲，
  中幀／尾幀 X 截圖（`port-redsword-mid.png`、`port-redsword-tail.png`，各 265 字節）回來全黑，
  即使動畫跑滿 35 幀也一樣——這是擷取時機問題，不是 port 沒畫。
- 改用量測 port 第 10 幀的 framebuffer 存檔（`/tmp/redsword-frame10.bin` + 調色盤，
  `playRedSword` 的驗證掛鉤）：那是 port 實際畫出並 present 的像素，與原版 t5-10 同法量測。
- 驅動門檻按原版實測值定（霧邊 >0.08、紅 >0.02）；先前 >0.3 的門檻是錯的
  （那是舊實心霧帶的讀數 0.89/0.95，原版細霧邊只有 0.106/0.145）。

### 未畫的部分

金色印章（無存圖、身份未證實）、頭目全身像（FDOTHER 100，已用於 s5 cut-in）、暗場地圖、
全屏暗紅 (48,0,0) 幀、漢堂 logo（t5-08 單幀，成因未解）。動畫幀率是近似（約 10 fps；
原版真實幀數／幀率未證實，bot 每 ~5.1 秒採樣嚴重欠採樣）。藍掃／橙痕出現規律未證實，
移植版按固定間隔畫（每 5 幀第 2 幀藍掃、每 7 幀第 4 幀橙痕），屬近似。

## 6. 數值修正（任務 12 遺留第 2 項）

s3 新兵與原配士兵量測值（T11 內存表，16 名士兵全部一致）：cls 96、lv 2、maxHP **28**、
屬性 +0x37=14/+0x39=2/+0x3e=2（推翻舊估「約 35 血」）。移植版士兵模板已改 HP 25→28、等級 5→2；
s3 增援複製模板，自動繼承。**+0x37/+0x39/+0x3e 對 AP/DP/MV 的映射未確認**，
移植版現行士兵 AP 12／DP 5 皆 placeholder，不可直接把 14/2 當 AP/DP。
末波數值（T11 表）：龍 cls 97、lv 3、HP 72、屬性 24/9/6；A 組 cls 68、faction 1、lv 2、maxHP 36、屬性 10/4/2。
附帶發現：好友 lv 1 maxHP 應為 **48**（移植版寫 35），未改，待 fd2 定奪是否納入任務 14。

## 7. 驗證驅動與修掉的問題

驅動 `t14_drive_port_waves.py`（沿 t13 的 Run 結構，絕對路徑 xdotool/import）。
`--quit-after-ms` 1800000（30 分鐘；舊 900000 曾在 runA T18 中途把 port 超時殺掉）。
`end_turn()` 逐個試候選格並驗證 MenuA；`open_p2()` 等 `p1 Return -> (walk ->)?p2` 兩種寫法；
`waitfor_new`／`send_and_wait` 在按鍵前採 baseline；`combat_turn()` 攻擊成功後 sleep 1 秒再查結果行
（結果行比 combat 行晚幾毫秒）；走位按固定分工（主角→(7,11)、好友→龍 (10,13)、白藍→(6,10)），
候選先過濾 MV 內、停在目標旁 1 格，沒目標就 Escape 回原位試下一個候選並重置自追蹤位置。

驗證中修掉的問題（都已修並重跑通過，屬驅動側或動畫側；runA 前幾次失敗都是驅動走位問題，不是移植版問題）：

1. **p2 case A 漏等 + stale waitfor**：原地不走位時 port 印 `p1 Return -> p2 (case A)`，驅動只等 case C；
   且裸 `waitfor` 搜全 log 命中舊行。修法：`waitfor_new` 只認新行；`open_p2` 等兩種寫法；
   `end_turn` 逐格驗證 MenuA；`start/stop` 按 PID 殺（不用 `pkill -x`）。
2. **waitfor_new baseline 採樣 race**：按鍵後 sleep 才採 baseline，port 毫秒級寫行，baseline 採到事件之後。
   修法：`send_and_wait`（先採 count、再按鍵、再等 count 增加）；`act_friendly` 的 standby 加驗證。
3. **act_friendly standby 擋住北走**：原地開 p2 打不到就 standby，北走分支只在 p2 打不開時跑。
   修法：打不到就 Escape 再走位；standby 只在走位後仍打不到時用。
4. **小屋牆擋住北走**：走位有 `max(8,...)` 行數下限，主角在 (7,9) 三個候選全是 (7,8) 牆。
   修法：走位候選改多方向、去掉行數下限、clamp 到 0。
5. **END 確認 step 行在劇情對話之後才印**：s3/s6 觸發時主迴圈先播對話才印 `END YES -> enemy phase`。
   修法：`end_turn` 等 END YES 或 story event triggered 任一。
6. **Victory 後還操作下一名友軍**：結果行比 combat 行晚幾毫秒，驅動在窗口關閉後還操作白藍。
   修法：攻擊成功後 sleep 1 秒再查結果行。
7. **走位目標被佔／超 MV／漂移／目標已死**：走到目標格本身（被佔，p1 拒絕）；白藍 stop 距離誤設 2
   （她是近戰，weaponId 72、minR/maxR 1）；向北／向西備選把主角帶到 (3,0)、白藍帶到 (8,5)；
   相鄰格被 A 組佔滿；目標超出 MV；固定目標已死時走到其旁沒目標就 standby。
   修法依序：停在目標旁 1 格、三人全停 1 格、只試相鄰格、刪漂移備選、候選過濾 MV 內、
   固定分工 + 最近目標備選、沒目標 Escape 回原位試下一個候選並重置 self.pos。
8. **port 超時太短**：`--quit-after-ms 900000` 在 runA T18 把 port 殺掉。修法：提到 1800000。
9. **runE 沒推進敵方階段**：END 後遊戲停在 ENEMY PHASE 橫幅，Victory 檢查在 `advancePhase` 裡，要按鍵才跑。
   修法：end_turn 後加 `advance_phase()`。
10. **runC 動畫被殘留按鍵跳過**：第一次跑動畫第 0 幀就被跳過（戰鬥 END／推進殘留按鍵）；
    加排空佇列後仍在第 9 幀（0.82 秒）被觸發敵方階段的那次 Return 跳過。
    修法：動畫前排空佇列 + **前 1500 ms 內的按鍵不算跳過**；驅動截圖提早到 log 行後 0.3 秒、
    尾幀改到 3.6 秒。修後動畫跑滿 35 幀（3.56 秒），無跳過。
11. **runC 霧邊畫成實心寬帶**：初版把 x17–63／x255–293 整帶填滿，亮度 0.89/0.95，
    原版細霧邊只有 0.106/0.145。修法：改成細波浪線（中心左 x25、右 x282，振幅 14、寬 7 px），
    密度 0.116/0.154 與原版接近。劍痕半徑 4→3（紅像素 0.059→0.045，原版 0.035）。
12. **runC X 截圖全黑**：見 §5——port 動畫後約 4 秒退出，`import` 擷取延遲，截圖全黑。
    修法：驅動改量 framebuffer 存檔（第 10 幀），門檻按原版實測值修正（>0.08／>0.02）。

教訓已寫入 `~/workspace/AGENTS.md`（任務 14 新增：waitfor_new baseline、END 劇情 step 行、
p1→p2 兩種寫法、戰鬥 log 下標、勝利檢查要按鍵、結果行延遲、走位 MV／被佔格、沒目標 Escape 回原位、
白藍近戰、閒置滅不了隊）。

## 8. 沒做的部分／已知近似（須 fd2 判定）

- 波次調度是固定回合表近似（SE T4、北邊 T6、末波條件觸發），原版是地格事件排程；
  104 場剩 1 兵刷末波、58 場 T9 開局 0 兵不刷這類排程例外無法復現。
- T5 敵方階段波次（弱證據、未定量）未實作；T8–T10 遞增波次（污染場數據）未實作，末波即排程終點。
- 末波組成中 A 組數量 4 與生成格是假設；龍／A 組圖標 1165／817 是規則推導、未直接量測；
  龍／A 組 AP/DP/MV 是士兵模板 placeholder。
- 頭目離場 T6 是窗口 T5–T7 的中位數近似，觸發未證實；頭目 HP／職業／等級仍 placeholder；
  Return 在頭目格開狀態窗的行為未量測（暫按普通敵軍）。
- 波次單位 `acted=true` 跳過生成當回合：s3／東南／北邊有「下一回合開局未移動」證據；
  末波龍在生成當回合是否攻擊證據含糊（125 場第五次嘗試 T11 龍 cut-in，但 T11 開局 0 兵讀數可能是下限），
  取 acted=true 保守值，列未證實。
- 勝利後不播 s7/s8/s9、不切城鎮（任務 15）；Defeat 紅劍光未畫金印／頭目全身像／暗場／暗紅幀／logo，幀率是近似。
- 好友 maxHP 35→48 未改（附帶發現，**fd2 2026-12-08 18:06 定奪：不納入任務 14**——它是基礎數值修正，
  與 S2 placeholder 數值同一類，不是波次／頭目機制；現在改會讓剛跑完的五路驗證失效、得重跑（runA 是 26 回合完整戰鬥）。
  記為遺留，留給數值任務修，審核會確認這一項）。
- s4（T4 敵方階段開頭、橫幅後頭 2 頁）不在任務 14 派單內，未實作，待 fd2 另派；觸發條件未證實。
- 新增的 `opening-agroup`、`opening-defeat` 場景與結果行 faction-1 計數是驗證用測試夾具／log，不是遊戲邏輯改動；
  `opening-defeat` 把東南士兵移到隊伍身邊，波次落點與原版不同，僅為滅隊轉場測試。
  `/tmp/redsword-frame10.bin`、`/tmp/redsword-palette.bin` 是 runC 驗證掛鉤（第 10 幀存檔），非遊戲邏輯。
- **移植版敵方 AI 只打好友、她死後停攻主角／白藍**（runC 實測）：`aiEvalPhysical` 代碼表面沒有寫死好友，
  根因未定位——這是移植版 AI 缺口，與滅隊轉場分開記錄；runC 用 1 血貼身夾具繞過，不測戰鬥平衡或 AI 質量。
- 閒置隊伍滅不了隊（反擊 6 傷磨死來犯敵人 + 敵方階段開頭 1a30b 友軍回血 maxHP/5），屬既有戰鬥機制，
  滅隊測試須用貼身攻擊者的夾具，且 hp 與 maxHp 要一起降（回血封頂）。

## 9. 回歸

任務 14 開發側沒有回歸測試（f6／accept_f4／accept_f7 之類）的記錄。
**fd2 2026-12-08 18:06 定奪：不用開發補跑，審核複核時會重跑**（任務 12、13 都是審核重跑的）。
runA–runE 五路驅動本身覆蓋了開場鏈（e33 s0→樓梯→s1→fade→s2–s5→e32 s0–s9→e1 s0–s2）與開局戰鬥
（s3/s5/s6 事件鏈）的正常路徑；`openingStoryEvents_ == false` 時 `wavesExhausted()` 回 true，
X3 戰鬥的勝利行為不變（代碼層面）。

## 10. 等誰下一步

**fd2 2026-12-08 18:06 已派審核。**等審核報告，fd2 判定是否通過。
不自行開任務 15，不動 S1 的 `(9,14)` 覆寫。
