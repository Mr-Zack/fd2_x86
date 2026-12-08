# fd2-4 任務 12：s3 增援復現 — 驗證記錄

- 任務：T3 敵方階段 s3 事件復現，含 s11 前奏。原版時序（battle 11/16/45）：
  T3 END 確認後 → s11 b0 1 頁 + s3 b0–b11 12 塊 13 頁 → ENEMY PHASE 橫幅 →
  敵方行動 → T4；前置是 T2 內打死全部 3 名原配士兵；播完父子在中央小屋旁、
  北邊刷 4 名新士兵 (6,10)/(6,11)/(7,11)/(8,11)。
- 量測前置：`e1-s3-s11/T12-FATHER-SON-POS.md`——老爹 **(11,12) FDICON 36**、
  兒子哈語 **(11,13) FDICON 12**，battle 11/16 模板匹配 1.000、battle 45
  形狀 IoU 0.961，三場一致；T4 內不移動；父子是地圖 NPC 精靈，不是戰鬥單位
  （全 S1 日誌中從不行動、從未被攻擊、從未進單位表）。

## 改動

**`src/battle.h` / `src/battle.cpp`**（事件機制與生成）：
- `confirmYes()` EndTurn 分支：`turn_ == 3`、未觸發過、3 名原配士兵全死
  （units_ 裡無 saveIdx 4/5/6）時設 `s3EventPending_`，只觸發一次；由
  `loadOpeningBattle()`  armed（`openingStoryEvents_`），X3 戰鬥不受影響。
- `spawnS3Reinforcements()`：4 名新兵沿用原配士兵記錄（數值是
  kOpeningBattleUnits 的 UNVERIFIED placeholder，HP 25、icon 1153），
  位置 (6,10)/(6,11)/(7,11)/(8,11)，`acted=true`——原版 T4 開局新兵仍在
  刷出格，`aiEnemyPhase` 跳過 acted 敵軍、結束時清旗標，所以他們從 T4 起
  正常行動；父子以 `MapUnit` NPC 加入精靈鏡像（老爹 (11,12) icon 36、
  兒子 (11,13) icon 12），不進 `units_`、不參戰、不計入勝利判定。
- `rebuildSprites()`：view 安裝的精靈表改為 `mapUnits_ + npcUnits_`
  （`allSprites_`），`setUnits`/`syncMapUnits`/生成時重建重裝。
- `renderMapOnly()`：對話背景專用——只畫地圖 + 精靈，不畫 HUD/游標/橫幅
  （原版 s3 幀就是對話框後的裸地圖）。
- `applyScenarioOpeningS3()`：驗收場景——T3 末狀態（3 名原配士兵已死、
  turn 3、地圖狀態），不必打兩回合未驗證的戰鬥就能測觸發。
- 附帶更正：`kOpeningBattleUnits` 頭目圖標註釋「red-haired」是錯的，
  實為深藍髮 + 紅頭帶（編號 109 本身沒錯），已改註釋。

**`src/main.cpp`**（`runOpeningBattle`）：
- 接 `--battle-scenario opening-s3`（未知值報錯退出）；主迴圈在
  `applyKey` 後、`renderFrame` 前檢查 `hasPendingStoryEvent()`：
  播 s11 b0 再播 s3（背景 `renderMapOnly`），播完 `spawnS3Reinforcements()`
  並清 flag。橫幅在對話返回後才渲染，與原版時序一致（對話先、橫幅後）。
  對話失敗（rc 1）清 flag 不生成；關窗（rc 2）結束戰鬥迴圈。
- 順手修：`usage()` 有 7 個 `%s` 只傳了 6 個 `prog`（任務 11 留下的
  -Wformat 警告），補齊第 7 個；編譯已無警告。

## 驗證（移植版重跑，驅動 `t12_drive_port_s3.py`，輸出 `t12-port-s3/`）

兩輪都跑完整條開場鏈（標題 → 廳堂 → 樓梯 → 野外 → 森林 → 夜行 →
e1 s0–s2 → 戰鬥），最終結果 **positive=True negative=True**。

### 正向（runA，`--battle-scenario opening-s3`）

- 觸發：T3 END 確認當步 log 出 `s3 story event triggered (turn 3 END,
  3 original soldiers dead)`，隨後即播 s11/s3，ENEMY PHASE 橫幅在對話
  返回後才出現——時序與原版一致（對話在敵方階段最開頭、敵人移動之前）。
- 對話 13 頁：s11 b0（0xffef spk 1、7 字形、DATO 1 上框）+ s3 b0–b11
  （12 塊），逐塊 log 的 (header, speaker, 行數, 字形數, DATO, 上下框)
  與任務 10 審計表逐項一致：spk 序列 3/1/3/1/3/0/3/0/4/0/3/1，
  b5/b7/b8/b9/b10 下框、其餘上框（詳見 `runA/port-run.log`）。
- 頭像區與原版 battle 11 幀逐項比對（同一區域逐像素）：

  | 頁 | 原版幀 | 比對 |
  |----|--------|------|
  | s11 b0 | dlg-126 | **0.995** |
  | s3 b0 | dlg-127 | **1.000** |
  | s3 b1 | dlg-128 | **0.995** |
  | s3 b2 | dlg-129 | **0.979** |
  | s3 b3 | dlg-131 | **1.000** |
  | s3 b4 | dlg-132 | **0.996** |
  | s3 b5 | dlg-133 | **0.992** |
  | s3 b6 | dlg-134 | **0.992** |
  | s3 b7 | dlg-135 | **0.992** |
  | s3 b8 | dlg-136 | **1.000** |
  | s3 b9 | dlg-137 | **1.000** |
  | s3 b10 | dlg-138 | **0.992** |
  | s3 b11 | dlg-139 | **1.000** |

  全部 ≥ 0.9；s3 b2 的 0.979 是 13 頁中最低，仍在任務 2/6/8 同類比對的
  波動範圍內（該頁 5 行 41 字形，下框文字區不計入頭像比對，差異來自
  調色盤循環）。對照圖 `t12-port-s3/cmp-s3b0.png`（左移植版、右原版
  dlg-127）與 `cmp-s11b0.png`（左移植版、右原版 dlg-126）：同一張老爹/
  哈語頭像，台詞一致。
- 生成：`s3 reinforcements spawned`，單位表 8 人；dump 逐項核對：
  友軍主角 (7,14) HP 42、好友 (8,16) HP 35、白藍 (11,17) HP 50、
  頭目 (10,15) HP 35；4 名新兵 saveIdx 4–7 在 (6,10)/(6,11)/(7,11)/
  (8,11)，HP 25、icon 1153、`acted=1`——與原版 T4 開局 events.log 的
  位置逐項一致。
- T4：對話後按鍵推進敵方階段 → `player-phase -> map (turn 4)`；
  游標移到 (6,10)/(11,12)/(11,13) 截圖（`port-t4-tile-*.png`）：
  新兵在北邊四格、老爹（灰髮）與兒子（紅髮）在小屋南側——新兵在 T3
  敵方階段沒有移動（acted=1 跳過行動，與原版 T4 開局位置一致）。

### 反向（runB，無場景，士兵活著）

- 實打 END 過 T1、T2、T3（每回合 MenuA → Down → Return → YES），
  三回合全程無 `s3 story event triggered`、無 `s3 reinforcements
  spawned`，戰鬥正常進入 T4。觸發的前置條件（3 名原配士兵死光）
  與回合條件（T3）都得到了反向驗證。

### 驅動問題（已修，都是驅動側、不是移植版代碼）

- 首次兩輪卡在開場鏈 e33 s2→s3 過渡：驅動按 Return 間隔 0.35 秒，
  末塊打字未完就按了收尾鍵，對話停住。改為 1.0 秒間隔 + 每段過渡
  按 Return 直到下一段出現。
- 第二輪 runA 卡在 s11→s3 交接：s11 播完沒按 Return 收尾，對話停在
  s11。已補收尾迴圈。
- 期間虛擬機重啟多次（/tmp 與 Xvfb 被清；SDL2 曾掉過——apt replay 的
  `apt-get update` 卡在死的 cogentco 鏡像上 23 分鐘無進展，已殺掉、
  把源換成 archive.ubuntu.com 後重裝回來）。

## 已知差異（不在任務 12 判定範圍，如實列出）

- 對話背景的地圖鏡頭：移植版播 s3 時相機在 (0,312) 附近，原版 s3 幀
  的鏡頭更靠北（看得到中央小屋）；頭像與台詞已逐項對上，地圖背景的
  鏡頭位置是戰鬥相機既有差異（T4 開局原版相機 (72,216)，移植版進 T4
  重置回 (0,312)），不在任務 12 範圍。
- 新兵數值是原配士兵的 UNVERIFIED placeholder（與開場單位表一致），
  原版新兵數值未量測。
- 殺光可見敵軍後移植版仍會判 Victory（`checkBattleEnd` 純計數），原版
  會繼續刷波次——波次與勝利判定是任務 14 的範圍。
- T4 截圖中父子 NPC 的像素比對未跑（原版與移植版 T4 相機不同，
  不能直接全幀比對）；位置以生成 dump（精確格位）+ 截圖目視確認。

## 未做的部分

- T6 末 s3 完整重播一次：不在任務 12 的 5 項範圍內，未實現；重複觸發
  條件未證實（任務 10 未證實清單第 8 項）。
- 父子 T5 離場：兒子離場屬 s7（任務 13 範圍）；老爹的離場觸發未證實，
  任務 12 沒有在 T5 自行移除他——NPC 目前播完後一直留在地圖上。
- s5–s8 連播、波次與頭目、戰後 s7/s8/s9、s10/上船：任務 13–16 的範圍。
- f6/accept_f4/accept_f7 未在這裡重跑（照慣例由審核重跑）。

## 文件索引

- 改動：`src/battle.h`（s3 事件接口 + `npcUnits_`/`allSprites_`）、
  `src/battle.cpp`（觸發、生成、`renderMapOnly`、`rebuildSprites`、
  `applyScenarioOpeningS3`、頭目標註更正）、`src/main.cpp`
  （`runOpeningBattle` 事件分支 + 場景旗標 + usage `%s` 補齊）。
- 量測：`e1-s3-s11/T12-FATHER-SON-POS.md`。
- 驅動/數據：`verification/opening-script/t12_drive_port_s3.py`、
  `t12-port-s3/runA/port-run.log`、`port-s11-b0.png`、
  `port-s3-b{0..11}.png`、`port-t4-tile-{6-10,11-12,11-13}.png`、
  `t12-port-s3/cmp-s3b0.png`、`cmp-s11b0.png`、
  `t12-port-s3/t12-port-s3-run.log`（兩輪比對分數與結果）、
  `t12-port-s3/runB/port-run.log`。
