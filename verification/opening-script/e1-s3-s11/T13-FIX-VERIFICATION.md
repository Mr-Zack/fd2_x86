# T13 驗證記錄：s5 頭目現身 + s6 王國隊

任務 13（fd2-4）。實作 s5（T5 敵方階段、橫幅後）+ s6（T6 END 後、橫幅前）+ 頭目 cut-in（FDOTHER entry 100）。
驗證：移植版驅動 `t13_drive_port_s5s6.py`，正向 runA（`--battle-scenario opening-s3` 真鏈）+ 反向 runB（不攻擊）。
**結果：positive=True negative=True。**全部頭像區比對 ≥0.96，cut-in 全幀 1.000。
**fd2 判定：通過，無遺留（2026-12-08 ~12:07）。**原 §6 的「s6 b2 分頁分歧」經審核證實是
`read_dialogue.py` 誤讀（續頁首行在 x0=31，工具只在 x0=15 讀），開發已修好工具並更正本記錄 §6：
原版與移植版皆為滑動 3 行視窗，無分歧。

## 1. 實作範圍

改動（`~/workspace/fd2_x86/src/`，兩 build 目錄同版）：

- `battle.h`：s5/s6 事件接口 `hasPendingS5Event/clearPendingS5Event`、`hasPendingS6Event/clearPendingS6Event`、
  `armS6Event`、`enemyPhaseBannerShown`；成員 `s3ReinforcementSaveIdx_`（vector<int>）、`s5EventFired_/s5EventPending_`、
  `s6EventArmed_/s6EventFired_/s6EventPending_`、`mutable bool enemyPhaseBannerShown_`。
- `battle.cpp`：
  - `loadOpeningBattle()` 重置全部旗標並清空 saveIdx 列表。
  - `spawnS3Reinforcements()` 記錄 4 名新兵的 saveIdx（s5 觸發按 saveIdx 認人，移動後仍有效）。
  - `render()` 的 EnemyPhase 分支設 `enemyPhaseBannerShown_ = true`。
  - `confirmYes()` EndTurn 分支：進 EnemyPhase 時清旗標；新增 s6 觸發檢查
    （`openingStoryEvents_ && turn_ == 6 && s6EventArmed_ && !s6EventFired_` → fired+pending）。
  - `maybeAutoEnemyPhase()` 進 EnemyPhase 時清旗標。
  - `advancePhase()` 離開 EnemyPhase 時清旗標（驗證中發現的 bug，見 §7）。
  - `applyKey` EnemyPhase 分支：`s5EventPending_ && turn_ == 5` 時回傳 `"enemy-phase s5 story pending"`，
    不推進階段（主迴圈播 cut-in+對話後清旗標，下一次按鍵才推進）。
  - TargetSelect 的 Return 分支（`resolveCombat` 之前）：先抓 `tgtSave/atkSave/atkIsEnemy/tgtIsReinforcement`
    （殺死會擦除單位、反擊殺死攻擊者會移位索引）；`resolveCombat` 後檢查
    `turn_ == 4 && openingStoryEvents_ && s3EventFired_ && !s5EventFired_ && !s5EventPending_ &&
    tgtIsReinforcement && !atkIsEnemy` → fired+pending。AI 攻擊不經此鉤子，自動排除。
- `main.cpp`：
  - 新增 `playBossCutin(...)`（在 `runOpeningBattle` 之前）：`DatArchive::entryData(100)` →
    `decodeImage`（與 DATO 頭像同一解碼器）→ 全屏 `fb.blit(img, 0, 0)` → present（調色盤是戰鬥已啟用的
    FDOTHER entry 0）；Space/Return 推進；回傳 0=推進、1=數據錯誤、2=關窗。
  - 主迴圈 s3 檢查塊之後新增 s5 檢查：`hasPendingS5Event() && enemyPhaseBannerShown() && turn() == 5` 時
    先 `playBossCutin` 再 `playDialogueSub(..., 1, 5, ...)`；成功 → `armS6Event()` + 清 pending；
    rc 2 停迴圈；rc 1 清旗標不 arm s6。
  - 新增 s6 檢查：`hasPendingS6Event()` 時 `playDialogueSub(..., 1, 6, ...)`；成功清 pending。

**不做的部分（按三路調查與派單）：** s7/s8 不在戰鬥中播，歸任務 15；播完移位不做（B 路證偽）；
紅劍光不做（屬滅隊過場，非 s5 引言）；頭目/兒子離場不做；s4 不在本次任務（待 fd2 另派）。
任務 12 遺留第 4 項（父子 NPC 生成時序）fd2 已說任務 13 不改，沒動。S1 的 `(9,14)` 覆寫沒動。

## 2. 觸發與時序（runA port log 實測）

```
step  5: END YES -> enemy phase (turn 3)          # s3 前奏
step 21: END YES -> enemy phase (turn 4)
s5 story event triggered (turn 4, friendly unit 0 attacked reinforcement soldier saveIdx=6)
step 22: enemy-phase -> player-phase (turn 4)     # T4 敵方階段：s5 不播（turn==5 閘門）
step 23: player-phase -> map (turn 5)
step 28: END YES -> enemy phase (turn 5)
boss cut-in: FDOTHER entry 100 (320x200)          # 橫幅後、第一個按鍵 → cut-in
dialogue entry 1 sub 5: 11 blocks                # s5 b0–b10
s5 story event played (cut-in + s5), s6 armed
step 30: enemy-phase -> player-phase (turn 5)
step 31: player-phase -> map (turn 6)
s6 story event triggered (turn 6 END, s5 played)  # END 確認當步，橫幅前
dialogue entry 1 sub 6: 6 blocks                 # s6 b0–b5
s6 story event played
step 36: END YES -> enemy phase (turn 6)          # s6 播完才進橫幅（step 行延遲印出）
```

- s5 觸發：T4 主角攻擊 (7,11) 的 s3 新兵（saveIdx=6），攻擊即觸發（該兵沒死）。
  與調查一致（任一友軍攻擊任一新兵即觸發，打死非必要；T5 的攻擊與觸發無關）。
- s5 播出：T5 敵方階段、橫幅已渲染後、第一個按鍵。T4 敵方階段不播（中間隔完整 T4 敵方階段 + T5 玩家階段），與原版主模式一致。
- s6 播出：T6 END 確認當步、橫幅前（pre-banner），與原版（T6 END 後、橫幅前）一致。
- 原版時序備註：原版 s5 b0 在橫幅後約 4 秒自主出現；移植版的階段推進是按鍵驅動的（全戰鬥皆然），
  s5 在橫幅後的第一個按鍵播出。屬移植版戰鬥模型的既有特性，非任務 13 的時序差。
- step 29 的 `"enemy-phase s5 story pending"` 是延遲印出的步行——那是觸發 s5 的那次按鍵
  （對話在同一迴圈迭代內播完才印步行），不是多餘按鍵。s3 同樣模式（任務 12 已見）。

## 3. cut-in（FDOTHER entry 100）

- 移植版全幀 vs Python 解碼（`cutin-ref.png`，同一 entry + entry 0 調色盤）：**1.000**。
- 畫面：灰甲藍邊頭目全身像、暗紅底，與 A 路量測一致（`cmp-cutin.png`）。
- 位置屬推論（見 §8）：引言 cut-in 無原版存檔幀；按審計順序（cut-in → 對話）與橫幅到 s5 b0 的間隔，
  放在 T5 橫幅後、s5 對話前。Space/Return 皆可推進（驅動用小寫 `space`；`xdotool key Space`
  大寫發不出鍵，見 §7）。

## 4. 對話逐頁比對（頭像區 vs 原版 battle 58 幀）

s5（11 塊，spk 97/0/4/0/4/0/97/0/4/0/97；b0/b6/b10 上框，其餘下框，與審計表一致）：

| 塊 | 原版幀 | 比對 |
|----|--------|------|
| b0 | dlg-147 | 0.991 |
| b1 | dlg-148 | 0.992 |
| b2 | dlg-149 | 1.000 |
| b3 | dlg-150 | 0.992 |
| b4 | dlg-151 | 1.000 |
| b5 | dlg-152 | 0.992 |
| b6 | dlg-153 | 0.991 |
| b7 | dlg-154 | 0.992 |
| b8 | dlg-155 | 0.988 |
| b9 | dlg-156 | 1.000 |
| b10 | dlg-157 | 1.000 |

s6（6 塊，spk 68/0/68/0/4/68；b0/b2/b5 上框，其餘下框，與審計表一致）：

| 塊 | 原版幀 | 比對 |
|----|--------|------|
| b0 | dlg-173 | 1.000 |
| b1 | dlg-174 | 0.992 |
| b2 p1 | dlg-175 | 0.994 |
| b2 p2 | dlg-176 | 0.994 |
| b3 | dlg-177 | 0.963 |
| b4 | dlg-178 | 0.988 |
| b5 | dlg-179 | 0.994 |

- 字形計數與 C 路一致：s5 各塊行數/字形、s6 b2 5 行 [13,12,12,12,4]（53 字形）皆與 dump 相符。
- 對照圖：`cmp-s5b0.png`、`cmp-s6b0.png`（左移植版、右原版；原版幀是打字中途抓的，文字完整度不同是抓幀時機）。
- s6 b3 0.963 略低於其他頁（仍 ≥0.9），屬頭像區像素抖動量級，無內容差。

## 5. 反向控制（runB）

無 scenario、END 過 T1–T6、不攻擊：T5 END 後無 cut-in、無 s5 對話；T6 END 後無 s6。
runB port log 中 `s5 story|s6 story|boss cut-in|dialogue entry 1 sub 5|dialogue entry 1 sub 6`
命中 0 行。`RESULTS: positive=True negative=True`。

## 6. ~~已知分歧：s6 b2 分頁點差一行~~ 已更正：無分歧（2026-12-08 審核發現，工具誤讀）

**更正（2026-12-08）：本節原稱「s6 b2 分頁點差一行（移植版 3+2 行，原版 2+3 行）」是錯的。
審核證實是 `read_dialogue.py` 的誤讀，開發已親核並修好工具、改寫本節。任務 13 無遺留。**

**誤讀根因：** `read_dialogue.py` 讀頂框第 1 行固定用 x0=15（首行邊距），但滾動/續頁狀態下
第 1 行是接續行、起點在 x0=31（縮排），工具讀不到續頁首行、各行往下錯一位。
修復（`read_dialogue.py` read_frame）：第 1 行先探 x0=15，有墨用邊距、無墨改探 x0=31（有墨則用縮排，
且此時只讀 12 格）；底框同理（95→111）。修後重讀全部相關幀，結果如下。

**正確讀數（修後工具）：**

- 原版 s6 b2：暫停頁 dlg-175 = [L0]（打字中途，12/13 字形）；續頁 dlg-176 = [L1, L2, L3]
  （第 1 行 L1 [419…] 在 x0=31，第 2 行 L2，第 3 行 L3）——是滾動中途態（L3 打完前抓的），
  滾到底的最終態為 [L2, L3, L4]。
- 移植版 s6 b2：p1 = [L0, L1, L2]（暫停頁，完整）；p2 = [L2, L3, L4]（第 1 行 L2 [366…] 在 x0=31，
  第 2 行 L3，第 3 行 L4）——正是原版滾到底的最終態。**兩邊一致，無分歧。**
- 原版 s9 b1（e1 s9，戰後對話）同理：dlg-197 = [L0]（暫停頁中途）；dlg-198 = [L1, L2, L3]（滾動中途態），
  最終態 [L3, L4, L5]。**注意（審核糾正）：** dlg-197/198 的 e1 s9 b1 不是任務 2 審的 e32 s9
  （Forest B 的 s9 b1 只有 2 行、無 pause）；任務 2 記錄的「37+24」也是同一工具誤讀，
  e32 s9 b0 的第二頁實際是 L1+L2+L3 = 36 字形。原版對話是滑動 3 行視窗而非分頁，
  移植版的滑動視窗與之一致；開發先前提出的「修復假說」（pause 續頁保留前一行）移植版早已實現
  （3 行滾動視窗自然保留 L2），無需改動。

**結論：** s6 b2 與 s9 b1 的字形內容、順序、頭像、框位、滾動行為皆與原版一致；DialogPlayer 無需改動。
本節原先的「修復假說」（pause 續頁保留前一行）作廢。以後量測續頁：頂框第 1 行在 x0=31 讀；
分頁/分屏結論須按字形直讀落定幀（打完的最終態）核實，勿以中途態推斷分頁點。

## 7. 驗證中發現並修好的三個問題（皆已修、已重驗）

1. **橫幅旗標離開敵方階段不清**（`battle.cpp` advancePhase）：`enemyPhaseBannerShown_` 只在進敵方階段時清，
   T3 橫幅把它設 true 後，T4 攻擊一觸發 s5、主迴圈誤以為橫幅已顯示，當場播 cut-in+s5。
   修：離開 EnemyPhase 時也清。重跑後 T4 敵方階段不再播 s5。
2. **s5 缺 turn==5 閘門**：第一次重跑 s5 在 T4 敵方階段就播（cut-in 1.000、對話已起），
   原版中間還隔 T4 敵方階段 + T5 玩家階段。修：`applyKey` 攔截與主迴圈檢查皆加 `turn() == 5`。
   重跑後時序正確（§2）。
3. **驅動兩個坑**：(a) 進戰鬥後首個按鍵前 port log 無 step 行，`cursor_pos()` 解析不到游標——
   補 fallback (7,14)（戰鬥初始/階段重置游標）；(b) `xdotool key Space` 大寫發不出鍵
   （keysym 區分大小寫，S1 bot 用小寫 `space`），cut-in 按 Space 無反應——驅動改小寫 `space`。

驗證共跑三輪驅動：第一輪栽在 (a)，第二輪栽在問題 1+2，第三輪兩輪全過（本記錄數據皆出自第三輪）。
另：停驅動時 `pkill -f <驅動名>` 會殺到自己的 shell（pattern 命中 bash -c 命令行），以後按 PID 殺。

## 8. 未證實項與已知差異（沿用三路調查）

- **cut-in 位置屬推論**：引言 cut-in 無原版存檔幀；黑騎士幀與紅劍光幀皆在 s5 對話之後、滅隊之前，
  屬滅隊過場而非引言。移植版按審計順序放在 T5 橫幅後、s5 對話前，Return 回標題的說法未證實，
  移植版 Return 一律推進。
- **s6 觸發條件屬推論**：「s5 播了 → T6 pre-banner 播 s6」；s5 與 s6 的因果未在原版證實。
  若玩家 T4 沒攻擊增援兵，s5/s6 都不播（原版此情形未觀測）。
- **s5 播出時刻決定因素未證實**：打死 vs 生成格兩假說在現有數據無法區分（任務 13 實作採「攻擊即觸發」，
  與 7 場主模式一致；battle 16 的例外未解）。
- **對話背景鏡頭**：移植版對話時鏡頭 (0,288)/(0,312)，原版約 (120,180) 看得到小屋——
  屬既有戰鬥相機差異（任務 12 遺留第 1 項），任務 13 未動。
- **新兵數值未量測**（任務 12 遺留第 2 項，placeholder 沿用）；**殺光敵軍仍判 Victory**
  （任務 12 遺留第 3 項，屬任務 14）；父子 NPC 生成時序（任務 12 遺留第 4 項）任務 13 未改。
- s4、頭目/兒子離場、紅劍光、s7/s8（任務 15）皆未做，見 §1。

## 9. 檔案與重現

- 代碼：`src/battle.h`、`src/battle.cpp`、`src/main.cpp`（build 與 build-final 兩邊皆已編譯通過，
  唯一警告是舊戰鬥 log 的 snprintf 截斷，非新代碼）。
- 驅動：`verification/opening-script/t13_drive_port_s5s6.py`；輸出
  `verification/opening-script/t13-port-s5s6/{runA,runB}/`（port log、逐頁截圖、對照圖）、
  總 log `t13-port-s5s6-run.log`；cut-in 基準 `t13-port-s5s6/cutin-ref.png`（FDOTHER 100 Python 解碼）。
- 調查報告：`verification/opening-script/e1-s3-s11/T13-S5-TRIGGER-CUTIN.md`（A 路）、
  `T13-S5-S8-SEQUENCE.md`（B 路）、`T13-S6-S7-S8-FRAMES.md`（C 路）。
- 重現：開跑前 `DISPLAY=:99 xdotool search --name 'FD2'` 確認乾淨（exit 1）；顯式 PATH +
  uv Python 完整路徑 `~/workspace/tools/uv/python/cpython-3.12-linux-x86_64-gnu/bin/python3
  t13_drive_port_s5s6.py`。

## 10. 等誰下一步

任務 13 已通過（fd2 判定通過，無遺留，2026-12-08 ~12:07）。§6 分歧已更正為無分歧（工具誤讀），
工具已修。開發接任務 14（波次與頭目），不直接聯繫審核。
