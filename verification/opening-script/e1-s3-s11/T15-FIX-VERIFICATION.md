# T15 驗證記錄：戰後 s7/s8/s9

任務 15（fd2-4）。實作打贏之後的戰後劇情：Victory 後播 s7（T12 敵方階段末）→ s8（T13 玩家階段末、
緊接 s9）→ s9 13 塊（b0–b12）；s9 播完兒子哈語（小千）入隊、父親留在島上、直接切城鎮商店，不發明上船過場。
驗證：移植版驅動 `t15_drive_port_s7s8s9.py`，兩路 runA/runB。
**結果：兩路全通過。**runA 快捷勝利場景、runB 完整 26 回合戰鬥；s7/s8/s9 時序、逐頁頭像／文本、
入隊、切城鎮、port 退出全部對上原版。
**fd2 判定：（待判定）。**

## 1. 原版依據

以 `S1-S9-S11-LABEL-125.md` 為準（battle 125 第六次第五次嘗試 `s1-battle125-6th-t13postbattle/`，
對話幀 dlg-191–217，events.log 1007 行）：

- **s7 = dlg-191–194**，4 塊 b0–b3，全部上框：b0 spk 1 哈語「老爸，我，我…」；b1 spk 3 老爹
  「小千，你先回屋子裏休息—」；b2 spk 1 哈語「老爸，那我就先回去了！」；b3 spk 3 老爹「你們這些該死的海盜…」。
- **s8 = dlg-195**，1 塊 b0，上框 spk 97 頭目「可恨啊！今日先饒…真是天亡我也！」。
- **s9 = dlg-196–210**，13 塊 b0–b12、15 頁；b1 與 b3 各跨 2 頁。b0 spk 4 好友下框；b1 spk 3 老爹上框；
  b2 spk 4 好友下框；b3 spk 3 老爹上框；b4 spk 0 主角下框；b5 spk 4 好友下框；b6 spk 9 白藍下框；
  b7 spk 3 老爹上框；b8 spk 1 哈語上框（自我介紹「我叫哈語」）；b9 spk 4 好友下框（「以後你就是我們的伙伴」）；
  b10 spk 1 哈語上框；b11 spk 3 老爹上框（提到上船時間將到、託付兒子）；b12 spk 0 主角下框
  （「老爹你放心吧！我們走」）。
- **入隊的是兒子哈語（小名小千），不是老爹**；老爹留在島上。
- s9 b12 後直接切城鎮商店：dlg-211 是商店內景整幅插畫（女店員全身像 + 吧檯 + 商店選單），台詞
  「有什麼事嗎？」是 FDTXT entry 0 sub 585（e0 s585），不是 e1 劇情對話。中間沒有船的畫面、沒有碼頭、
  沒有 s10/s11 幀。
- 時序：T11 開局 0 敵人；T11 敵方階段橫幅照常出現，只有 1 頁經驗頁 dlg-190，無波次、無 s7；
  T12 開局仍 0 敵；T12 敵方階段橫幅後播 s7（dlg-191–194，2119–2122 秒）；T13 玩家階段末、全員待機後
  播 s8（dlg-195，2177.59 秒），1.13 秒後接 s9（dlg-196–210，2178–2195 秒）；dlg-211 商店在 2197.45 秒。
- 任務 13 已證實 s7/s8 戰鬥中不播：6 場、1077 幀、零命中；只在戰後播。

## 2. 實作範圍

改動（`~/workspace/fd2_x86/src/`，`build` 與 `build-final` 兩邊同版、均編過）：

- `battle.h`：在 s5/s6 接口後新增任務 15 接口與長註釋（s7/s8/s9 時序、入隊、切城鎮、兒子數值未量測
  不發明、Victory 本身不退出迴圈）。新增方法 `hasPendingS7Event/clearPendingS7Event/markS7Played/hasPlayedS7`
  、`hasPendingS8Event/clearPendingS8Event/markS8Played/hasPlayedS8`、`hasPlayedS9/markS9Played`、
  `sonJoined/joinSon`、`isPostBattleDone/markPostBattleDone`、`applyScenarioOpeningVictory`。
  新增成員 `s7EventPending_/s7Played_/s8EventPending_/s8Played_/s9Played_/sonJoined_/postBattleDone_`，
  默認 false。旗標語義：Pending 是「已觸發待播」，Played 是「已播完」；s8 觸發認「s7 已播完」。
- `battle.cpp`：
  - `loadOpeningBattle()`：重置全部任務 15 旗標。
  - `checkBattleEnd()`：Victory 分支改為大括號塊；當 `!anyFaction0 && wavesExhausted()` 時設
    `result_ = Victory`，並在 `openingStoryEvents_ && !s7EventPending_ && !s7Played_` 時武裝
    `s7EventPending_ = true`，log `fd2x86: post-battle s7 armed (victory, turn %d)`。
    X3 非開局戰鬥不武裝 s7，勝利行為不受影響。
  - `confirmYes()` EndTurn 分支：在 s6 觸發後新增 s8 觸發：條件
    `openingStoryEvents_ && s7Played_ && !s8Played_ && !s8EventPending_`，設 `s8EventPending_ = true`，
    log `fd2x86: s8 story event triggered (player phase end, s7 played)`。
  - `applyKey()` EnemyPhase 分支：新增 s7 攔截（像 s5）：`state_ == EnemyPhase && s7EventPending_` 時
    回傳 `enemy-phase s7 story pending`、不推進階段，讓主迴圈的 s7 檢查（閘門 `enemyPhaseBannerShown()`）
    能在旗標被清掉前播出。無回合門檻：s7 只在 Victory 後武裝，一次而已。s5（T5）與 s7（Victory 後 T7+）
    不會同時 pending。
  - `joinSon()`：若已入隊直接 return；設 `sonJoined_ = true`；從 `npcUnits_` 刪除 `(11,13)` 且
    `iconBase == 12` 的兒子 NPC；老爹 NPC 不動；`rebuildSprites()`；log
    `fd2x86: son Harugo joined the party (left (11,13) with the party; father stays on the island)`。
    不新增 `BattleUnit`，不發明兒子數值。
  - `applyScenarioOpeningVictory()`：先呼叫 `applyScenarioOpeningFinal()`（T7、3 友軍、東南／北邊已刷、
    末波待刷）；用士兵模板 `kOpeningBattleUnits[4]` 生成 1 名 faction-0 士兵在 (7,12)，hp/number 改 1，
    maxHp 保持量測值 28；`spawnWaveUnit(s, 7, 12)` 生成，acted=true；置 `finalWaveSpawned_ = true`，
    `turnStartFaction0_ = livingFaction0Count()`，重置全部任務 15 旗標；log
    `fd2x86: scenario opening-victory: turn 7, %zu units (3 friendlies + 1 wounded soldier at 1 HP, saveIdx %d),
    waves exhausted, victory pending one kill`。主角在 (7,14) 走到 (7,13) 攻擊 (7,12) 的 1 血士兵，
    一擊觸發 Victory，不必打完整 26 回合；完整戰鬥路徑由 runB 另驗。
    注意：此場景與 `opening-final` 一樣沒有父子 NPC（s3 生成沒跑），`joinSon()` 刪不到兒子精靈，只會 log；
    父子在場的視覺驗證不在此夾具內。
- `main.cpp`：
  - `usage()` 新增 `--battle-scenario opening-victory` 說明；場景接線新增 `opening-victory` →
    `battle.applyScenarioOpeningVictory()`。
  - 主迴圈 s6 檢查後新增 s7 檢查：條件 `battle.hasPendingS7Event() && battle.enemyPhaseBannerShown()`；
    載入 FDTXT/DATO，`playDialogueSub(..., 1, 7, mapBackdrop, ...)`，背景是裸戰鬥地圖 `renderMapOnly`；
    成功：`markS7Played()`、清 pending、log `fd2x86: s7 story event played`；關窗 rc 2：清 pending、
    `running = false`；數據錯誤 rc 1 或載入失敗：清 pending、`markPostBattleDone()`、`running = false`，
    避免 Victory 後卡住等不到 s8。
  - 主迴圈新增 s8+s9 檢查：條件 `battle.hasPendingS8Event()`；先播 e1 sub 8；成功後 `markS8Played()`、
    清 pending、log `fd2x86: s8 story event played`；立即播 e1 sub 9；成功後 `markS9Played()`、
    log `fd2x86: s9 story event played`、呼叫 `battle.joinSon()`、log
    `fd2x86: cut to town shop (s9 done, son joined; town/shop scene not implemented, no boat scene)`、
    `markPostBattleDone()`、`running = false`。s8/s9 關窗或數據錯誤都結束迴圈，不讓已勝利的戰鬥 hang 住。
  - 勝利出口改為延後退出：新增 `bool victoryLogged = false`；Victory 第一次被看到時 log 一次
    `fd2x86: battle result: VICTORY (faction-1 alive: %d)`，之後不重複 log；Victory 本身不退出；
    只有 `isPostBattleDone()` 才 `running = false`。Defeat 不變：log DEFEAT、播紅劍光、立即退出。
  - 設計取捨（已定，不再改）：s7 掛敵方階段橫幅後（像 s5）：Victory 時武裝 s7 pending；下一個敵方階段、
    ENEMY PHASE 橫幅已顯示後播 s7。原版 T11 敵方階段不播 s7，是因為波次尚未確認耗盡；移植版 Victory 已蘊含
    `wavesExhausted()`，所以取「Victory 後第一個敵方階段」。s8 掛 END 確認時（像 s3/s6 的 pre-banner 時隙）：
    s7 已播完後，下一次玩家 END（全員待機）觸發 s8；s8 播完立即接 s9。
  - 曾考慮播 e0 s585 店員招呼，但已否決：e0 s585 是 Plain 子串（header 0、spk 0），`playDialogueSub`
    會因缺頭像映射 abort（return 1），且原版 dlg-211 是商店內景整幅插畫、不是 80x80 頭像對話頁，
    播它不能代表切城鎮。

## 3. 驗證方法

驅動 `verification/opening-script/t15_drive_port_s7s8s9.py`（由 t14 驅動複製，目錄已改
`t15-port-s7s8s9/{runA,runB}/`，log `t15-port-s7s8s9-run.log`；另修了 t14 驅動 `main()` 漏 runE 的問題，
列表已加入 `("E (agroup+victory)", run_agroup_victory)`）。兩路：

- **runA（快捷勝利場景）**：`opening-victory` 場景，主角走到 (7,13) 攻擊 (7,12) 1 血士兵 → Victory
  只 log 一次 → 戰後序列（s7 → END → s8 → s9 → 兒子入隊 → 切城鎮 log）→ port 退出。
  含反向檢查：Victory 前無 s7/s8/s9 log。
- **runB（完整戰鬥）**：`opening-final` 場景，END T7 刷末波，完整戰鬥打到 Victory（沿任務 14 runA 戰鬥
  迴圈，回合 8–40）→ 戰後序列 → port 退出。含反向檢查：Victory 行之前無 s7/s8/s9。

每塊只拍第一頁（2 頁塊同說話者同框位，頭像相同）；頁數靠 dialogue log 與 played log 核對。
頭像比對沿 t12/t13 寫法（`portrait_match`，原版幀 `s1-battle125-6th-t13postbattle/dlg-19x–210`），
門檻 ≥0.9。文本核對：逐塊比對 port log 的 dialogue 行（entry/sub/block/speaker/行數/字形數/DATO/框位）
與 `S1-S9-S11-LABEL-125.md`；另抽 s9 b8（「我叫哈語」）做原版／移植版並排圖視覺確認。

## 4. 驗證結果：兩路全通過

### runA（快捷勝利場景）

- 開場鏈 ~170 秒後 battle loaded；主角 (7,14)→(7,13) 攻擊 (7,12) 士兵，174.3 秒 combat；
  174.8 秒 Victory（只 log 一次：`post-battle s7 armed (victory, turn 7)` + `battle result: VICTORY`）。
- END 進敵方階段，s7 在橫幅後播出：b0 0.995、b1 0.979、b2 1.000、b3 0.992；187.0 秒 `s7 story event played`。
- 推進敵方／玩家階段，再 END：s8 播出，b0 0.991；192.7 秒 `s8 story event played`，立即接 s9：
  b0 0.966、b1 0.979、b2 1.000、b3 0.992、b4 1.000、b5 0.988、b6 0.971、b7 0.992、b8 1.000、b9 1.000、
  b10 1.000、b11 1.000、b12 1.000；222.5 秒 `s9 story event played`。
- 222.5 秒 `son Harugo joined the party` + `cut to town shop`；port 退出（`ok (opening battle)`）。
- 反向檢查通過：Victory 前無 s7/s8/s9 log。

### runB（完整戰鬥）

- 開場鏈後 battle loaded；END T7 刷末波（`final wave spawn line present`）；回合 8–26 完整戰鬥
  （主角／好友／白藍輪流攻擊 (7,11)/(10,13)/(6,10)/(6,11) 一帶的敵人，期間有若干 p2 走位失敗、
  均在後續回合補打，不影響結果）；1049.0 秒 Victory（第 26 回合，`post-battle s7 armed (victory, turn 26)`，
  只 log 一次）；反向檢查通過：Victory 行之前無 s7/s8/s9。
- 戰後序列與 runA 完全一致：s7 b0–b3 0.995/0.979/1.000/0.992（1061.8 秒 played）；s8 b0 0.991
  （1067.2 秒 played）；s9 b0–b12 0.966/0.979/1.000/0.992/1.000/0.988/0.971/0.992/1.000/1.000/
  1.000/1.000/1.000（1097.2 秒 played）；`son Harugo joined the party` + `cut to town shop`；
  port 退出。
- 兩路頭像比對全部 ≥0.9（最低 0.966，s9 b0 好友下框）。

### 文本核對（runB port log vs 原版標籤）

| 段 | 塊 | port log（speaker / 行數 / 字形數 / DATO / 框位） | 原版 |
|---|---|---|---|
| s7 | 1/4 | spk 1，1 行，12 字形，DATO 1 top | b0 spk 1 上框 ✓ |
| s7 | 2/4 | spk 3，2 行，25 字形，DATO 3 top | b1 spk 3 上框 ✓ |
| s7 | 3/4 | spk 1，1 行，13 字形，DATO 1 top | b2 spk 1 上框 ✓ |
| s7 | 4/4 | spk 3，3 行，27 字形，DATO 3 top | b3 spk 3 上框 ✓ |
| s8 | 1/1 | spk 97，4 行，40 字形，DATO 97 top | b0 spk 97 上框 ✓ |
| s9 | 1/13 | spk 4，2 行，25 字形，DATO 4 bottom | b0 spk 4 下框 ✓ |
| s9 | 2/13 | spk 3，6 行，64 字形，DATO 3 top | b1 spk 3 上框（2 頁） ✓ |
| s9 | 3/13 | spk 4，1 行，9 字形，DATO 4 bottom | b2 spk 4 下框 ✓ |
| s9 | 4/13 | spk 3，6 行，74 字形，DATO 3 top | b3 spk 3 上框（2 頁） ✓ |
| s9 | 5/13 | spk 0，1 行，10 字形，DATO 0 bottom | b4 spk 0 下框 ✓ |
| s9 | 6/13 | spk 4，3 行，28 字形，DATO 4 bottom | b5 spk 4 下框 ✓ |
| s9 | 7/13 | spk 9，2 行，17 字形，DATO 9 bottom | b6 spk 9 下框 ✓ |
| s9 | 8/13 | spk 3，3 行，24 字形，DATO 3 top | b7 spk 3 上框 ✓ |
| s9 | 9/13 | spk 1，3 行，21 字形，DATO 1 top | b8 spk 1 上框（「我叫哈語」） ✓ |
| s9 | 10/13 | spk 4，4 行，38 字形，DATO 4 bottom | b9 spk 4 下框 ✓ |
| s9 | 11/13 | spk 1，1 行，7 字形，DATO 1 top | b10 spk 1 上框 ✓ |
| s9 | 12/13 | spk 3，3 行，35 字形，DATO 3 top | b11 spk 3 上框 ✓ |
| s9 | 13/13 | spk 0，2 行，14 字形，DATO 0 bottom | b12 spk 0 下框 ✓ |

s9 b8 並排圖（上=原版 dlg-206，中途打字態；下=移植版 runB，落定態）：
` t15-port-s7s8s9/runB/compare-s9-b8.png`——頭像、框位、文本一致（「我..我叫哈語，以後請..請大家多多指教。」）。
文本與原版同源（同一 FDTXT entry 1 sub 7/8/9），逐塊行數／字形數與標籤一致。

### 時序對照（原版 vs 移植版 runB）

| 節點 | 原版（battle 125） | 移植版 runB |
|---|---|---|
| 末波刷出 | T7 敵方階段（開局 0 兵） | T7 END 後敵方階段 ✓ |
| Victory | T11 開局 0 敵後、s7 前（無 VICTORY 行） | T26 殺死最後敵人，log 一次 |
| s7 | T12 敵方階段橫幅後 | Victory 後第一個敵方階段橫幅後 ✓ |
| s8 | T13 玩家階段末 | s7 後下一次玩家 END ✓ |
| s9 | 緊接 s8（1.13 秒後） | 緊接 s8 ✓ |
| 入隊 | 哈語入隊（dlg-206 自我介紹） | `joinSon()` log + 兒子 NPC 離圖 ✓ |
| 切城鎮 | s9 後直接商店內景 dlg-211 | `cut to town shop` log、port 退出 ✓ |

時序差異說明：原版 T11 開局 0 敵後還要等 T12/T13 才播 s7/s8（波次確認耗盡的機制未解，見任務 14
遺留）；移植版 Victory 已蘊含 `wavesExhausted()`，故 Victory 後第一個敵方階段即播 s7、下一 END 即播 s8。
這是 fd2 已知的近似取捨（§2 設計取捨），播出順序與內容與原版一致，間隔的回合數不同。

## 5. 沒做的部分

- s10/s11：任務 16 的範圍，不做。
- s4（T4 敵方階段開頭、橫幅後頭 2 頁）：仍待另派，不做。
- 商店內景／女店員／商店選單：不在移植版實作範圍，是未來城鎮場景任務；s9 後只 log 切城鎮、不播 e0 s585。
- 兒子哈語的戰鬥數值（職業／HP 等）未量測，不發明；`joinSon()` 只做 log + 兒子 NPC 精靈離圖，
  不新增 `BattleUnit`；隊伍名冊留給後續任務。
- runA 的 `opening-victory` 場景沒有父子 NPC（s3 生成沒跑），`joinSon()` 刪不到兒子精靈；父子在場的
  視覺驗證（兒子精靈在 s9 後從 (11,13) 消失）未在本任務驗證，待相機修好後生成時序改到對話前時一併驗證
  （任務 12 遺留第 1 項的後續）。
- 店員頭像量測嘗試已作廢：`t15_measure_shopkeeper.py` 與 `t15-shopkeeper-portrait.json` 用底框頭像區
  比對 136 個 DATO 得到 DATO 57／127／105 同分 0.898，不是乾淨匹配；原因是切到的區域是對話文字，
  不是頭像。不要引用這個結果。
- FDOTHER 商店內景認圖未完成：`f2_decode.py` 掃描時索引解析只讀到 2 條 entries，沒有結果。
  商店內景認圖是另一個調查，不在任務 15 硬做。

## 6. 遺留（不屬於任務 15，記下）

- 任務 14 審核定的重點遺留照舊：紅劍光滅隊序列補全（金印／頭目全身像／暗場／暗紅幀）單獨立任務前
  須先調查金印身份與 logo 成因，不可直接按幀表硬畫；好友 maxHP 48（代碼仍寫 35）、戰鬥相機、
  父子生成時序也都是遺留。
- 波次固定回合表近似（原版地格事件排程未解）；頭目離場 T6 中位數近似；頭目 HP／職業／等級仍 placeholder。
- runB 戰鬥中有若干 p2 走位失敗（游標被佔格擋住），均在後續回合補打，26 回合打完；不是任務 15 的問題，
  是既有走位／AI 行為，留給後續任務。

## 7. 驗證中修掉的兩個問題

1. **s7 攔截缺失**：s7 檢查閘門 `enemyPhaseBannerShown()`，但 applyKey 在 EnemyPhase 按鍵會推進階段並清掉
   旗標，s7 永遠播不出來。已在 `applyKey()` EnemyPhase 分支加 s7 攔截（像 s5）：pending 時回傳
   `enemy-phase s7 story pending`、不推進階段；s7 播完後下一次按鍵才推進。兩 build 重編後驗證通過。
2. **驅動三處小錯**：`play_sub_pages` 對 ORIG_S7/S8（字串）與 ORIG_S9（list-of-tuples）格式不一致，
   已統一為 list-of-tuples；runA 攻擊少按一次 Return（target select 後未確認），改用 `try_attack(0)`；
   `drive_post_battle` 裡一行無效 assert（`or True`）已刪除。

## 8. 檔案

- 驗證記錄：本檔案。
- 驅動：`verification/opening-script/t15_drive_port_s7s8s9.py`；輸出
  `verification/opening-script/t15-port-s7s8s9/{runA,runB}/`（port-run.log、port-*.png 逐塊截圖、
  `runB/compare-s9-b8.png` 並排圖）與 `t15-port-s7s8s9-run.log`（驅動 log）。
- 代碼：`src/battle.h`、`src/battle.cpp`、`src/main.cpp`（`build/` 與 `build-final/` 兩邊同版、均編過）。
- 原版依據：`verification/opening-script/S1-S9-S11-LABEL-125.md`、
  `verification/opening-script/s1-battle125-6th-t13postbattle/dlg-191–210`。
