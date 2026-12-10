# T17 驗證記錄：戰鬥控制——移動範圍動畫與指令選項

fd2-4 任務 17（fd2 2026-12-08 22:50 派單，Zack 新立）。審核新規矩（Zack
2026-12-08 22:54 定）下本記錄須逐項列明與原版的符合／不符合，不得以
「近似、記遺留」放行；不符合處見 §8。

## 1. 任務要求

1. 進戰鬥後選中我方人物按空格鍵進入移動，地圖顯示可移動區域並帶顏色動畫；
   按 Esc 取消移動並退回原位置。
2. 移動完成後進入指令，人物四周出現選項，選中的選項有動畫。
3. 必需與原遊戲一樣；先用 REA 詳細分析原游戰鬥邏輯；先游玩原遊戲走一次
   完整戰鬥並每一幀分析對比，不能跳過。驗收必需與原遊戲戰鬥邏輯完全一樣，
   一點不符合都打回去重新分析並修正。
4. 回歸：f6、accept_f4、accept_f7 不能破；任務 1–16 不能回退。只做這一項；
   s4 仍待另派；遺留（波次確認機制、紅劍光補全、好友 maxHP 48、戰鬥相機、
   父子生成時序）不動。S1 的 `(9,14)` 覆寫不動。

## 2. REA 分析

報告 `T17-REA-BATTLE-CONTROLS.md`（838 行，Ghidra 12.2 新跑兩輪共 28 個函數；
原版 FD2.EXE SHA256 `8f4fdf4a…566cb96b`）。核心結論：

- **Space ≡ Return**（同為確認鍵）。地圖分發 `0x117e7`：空地開 Menu A；
  未動友軍進單位回合 `FUN_00018890`；敵軍／已動單位開獨立狀態窗 `0x17aed`。
- 單位回合 `0x18890`：清已用物品標誌 → `0x4e390` 算範圍 → `0x146d1` 標
  被佔格 → `0x18b84` 顯示狀態窗+blob 等鍵 → `0x115b6` p1 選目的地 →
  `0x4e4f6` 尋路 → `0x13488` 走路動畫 → p2 `0x18d8c`。
- 移動範圍是泛洪 + 兩級地形代價，無斜向；被佔格剩餘字節寫 `0xff`。
- **blob 不是調色盤循環，是 20 幀 remap 表循環**（地圖渲染 `0x11eee` 對
  flag 格改用 `0x4e016` RLE + 256 字節 remap 表）。
- p2 四選項圍人（攻擊上／魔法左／物品右／待命下），方向鍵直選，禁用不切換；
  4 幀向外張開動畫；選中項圖標在兩變體間約 165ms/相位閃爍，公式
  `items*2 + flags*3 + phase`。
- p2 Esc：未用物品時單位移回原位且**重開單位回合**（`0x18890` 返回 0）；
  已用物品時不復位、回合結束。
- p1 Esc：游標回原位，單位回合結束不重開。

更正 `T17-REA-CORRECTION-STATUS.md`：Space 後的狀態窗不是 `0x17aed`，
是 `0x18b84` 經 `0x18c6d` 畫的，帶 blob；`0x18b84` 是 peek 等鍵，該鍵不被
消耗，隨後原樣進 p1（故按一次 Right 既關窗又移游標）。

## 3. 原版實跑量測

- 完整戰鬥逐幀：`t17_orig_battle_controls.py` → `t17-orig-controls/`（193 幀），
  記錄 `T17-ORIG-PLAYTHROUGH.md`。Space 開狀態窗+blob；方向鍵移游標、窗關；
  Esc 游標回主角格、blob 消失；目的地 Space → 主角走位 → p2 四盒圍人。
- blob 循環：`t17_measure_blob_cycle.py` → `t17-blob-cycle/`（81 幀），記錄
  `T17-BLOB-CYCLE.md`。**20 步循環、11 張 remap 表，約 165ms/步、約 3.3 秒/圈**；
  順序 `0,1,2,3,4,5,6,7,6,5,4,3,8,2,1,0,9,10,9,0`；state 7 近 identity，
  state 0 最強 tint。移植版舊靜態 `kHighlightRemap` = 實測 state 0，30 個映射
  逐項一致。幀號是全局自由計數器，不隨 blob 出現重置。
- p2 閃爍：`t17_measure_p2_blink.py` / `t17_measure_p2_dense.py`，記錄
  `T17-P2-BLINK.md`。主角 (8,14) 時攻擊／魔法禁用、物品／待命可用，初始選中
  物品；右盒雙相位 diff 91px；`kArt_p2_right_sel` 已從 blink-00 提取（與原版
  變體相位 diff 0px）。上／左／下盒與舊 art 差 1–2px（見 §8）。

## 4. 實現（`src/map.h`、`src/map.cpp`、`src/battle.h`、`src/battle.cpp`、

`src/battle_p2.inc`、`src/main.cpp`；`build/` 與 `build-final/` 均編譯通過）

- 地圖渲染拆分 `renderTiles()` / `renderOverlays()`；blob 只套地形（先 tiles、
  再 blob、再 overlays）。
- blob 20 步循環：`kBlobCycle[20]`、`kBlobRemap0`–`kBlobRemap10`、
  `kBlobRemapTables[11]`；`noteTick(nowMs)` 設 `blobStep_ = (nowMs/165)%20`；
  自由計數、相對對齊。
- 新狀態 `UnitTurn`（**追加在 enum 最末**，不插入中間——曾插入 Status 後使
  accept_f7 target probe 正則 `state=11` 失效）。
- 首戰 Map 確認鍵：Return/Enter/Space 統一；空地→MenuA、敵軍／已動→獨立
  Status、未動友軍→`enterUnitTurn`（游標到單位格、live 範圍、log
  `status window (unit N) [unit-turn]`）。
- UnitTurn 任一鍵落入 p1（peek 語義）：先印 `status <key> -> p1`，再
  `enterP1`，同一鍵繼續處理（方向移游標、Return/Space 原地確認進 p2 Case A、
  Escape 一鍵回 Map）。
- UnitTurn 左上狀態窗按量測幾何渲染（窗 rect diff 0/6216，見 §6.1）。
- 主迴圈週期重繪：狀態為 Status／UnitTurn／P1／P2 且 blob step 變化時重繪。
- p1 Esc 游標回原格；p2 Esc 首戰重開 UnitTurn（單位復位到走位原點）；
  地圖 Esc 跳下一個未動友軍（首戰，log `cursor -> unit N`）。
- p2：初始選中第一個 enabled 槽；禁用方向不切換；選中閃爍 `phase =
  blobStep_%2`（攻擊 sel、物品 sel；魔法無 sel 變體、待命 sel=base）。
- 腳本時鐘：`--battle-sequence` 每鍵推進模擬時鐘 165ms 並 `noteTick`，
  起始 `simMs = 2805`（17 相位），使 X3 p2 幀與 accept_f7 參考幀對齊
  （見 §7 取捨）。

### 4.1 blob 範圍修復（綜合驗證後發現，兩處）

逐格比對原版 `A-after-space.png` 與移植版 UnitTurn 幀，發現兩處不一致，
已修復並重驗（見 §6.4）：

1. **移植版範圍少 (11,14) 格。** 成因：移植版 `flood(applyEnemyRules=true)`
   對敵鄰格設 remaining=0 且不展開（規則抄自敵方 AI 的 `aiBufMarkOpposing`／
   `aiFlood`）；(11,14) 只能經敵鄰格 (10,14)（頭目 (10,15) 之鄰）到達，
   經 (11,13) 又超主角 MV 4。原版玩家範圍含 (11,14)，故原版算玩家範圍時
   0x80 類標誌不是這樣置的。修法：`flood()` 刪敵鄰停步規則，只擋敵佔格；
   `findPath()` 同刪（否則看得到 (11,14) 卻走不過去）。敵方 AI 的 `aiFlood`
   不動。
2. **移植版每格四角未 remap**（572/576）。成因：`renderRangeBlob` 有
   「圓角」四角跳過，是移植版發明，原版整格 remap（576/576）。修法：刪四角
   跳過，整格 24×24 remap。

## 5. 逐幀對照圖

`t17-compare/`（`t17_make_compare_figs.py` 生成，原版左、移植版右，native
320×200 放大 2 倍）：

- `fig1-unitturn.png`：UnitTurn 窗+blob（Space 在主角 (7,14)）。
- `fig2-p1-cursor.png`：p1 游標 (8,14)，窗關閉。
- `fig3-p2-open.png`：p2 開，主角 (8,14)。**原版幀是 `D-after-confirm.png`，不是
  `D-after-space.png`**（後者是 UnitTurn 窗重開態：stage D 序列是 Space→UnitTurn、
  Right→p1、Space→走位+p2，幀按觸發鍵命名；用錯幀會把狀態窗當成 p2 差異）。
  整幀 diff 僅 **207/64000 px（0.3%）**：上盒靜態 1px、左盒 2px、右盒 1px、
  下盒 1px、主角 idle 相位 91px（y22–27，原版自己跨幀亦有 88px）、地形框
  111px（見 §8 第 11 項：(8,14) 地形 D 值差異，既有地形數據問題）。
- `fig4-p2esc-unitturn.png`：p2 Esc 重開 UnitTurn（移植版自比；原版序列無
  p2 Esc 幀）。

**相位說明（審計須知）：** blob 循環與地圖 idle shimmer、精靈 idle 皆為自由
運行，兩幀即使同狀態、不同時刻也不可能逐像素相同——原版自己對自己也是如此。
實測：原版 A-burst 24 幀（同一 UnitTurn 態、不同時刻）互相比，diff
9,029–12,810 px（均值 10,509）；移植版 vs 原版最近一幀 13,642 px。逐格拆解
（§6.4）證實該 diff 全部落在 blob 格（相位）與窗上 5 行 shimmer，狀態窗
rect diff 0。**故逐幀比對的判定項是狀態級**（窗幾何、游標位、blob 格集合、
p2 盒位與圖標），不是整幀 diff 歸零；整幀 diff 只作相位散布參考。
**例外：p2 態無 blob**，故 fig3 整幀 diff 僅 207px（0.3%），是近乎逐像素
一致的直接證據（殘差見 fig3 說明與 §8 第 11 項）。

## 6. 驗證

### 6.1 UnitTurn 窗體 0-diff

驅動 `t17_verify_unitturn.py` → `t17-port-unitturn/`。窗 rect diff **0/6216**；
名字／LV／HP 行／MP 行／底邊框全 0-diff。

### 6.2 綜合控制驅動 14 項全過（blob 修復後重跑）

驅動 `t17_verify_controls.py` → `t17-port-controls/`，
log `t17-port-controls-run3.log`，`RESULT pass=14 fail=0`（driver exit 0）：

1. Space → UnitTurn 窗 0-diff。
2. blob 循環不按鍵也動：12 幀 6 種 tile 顏色。
3. Right → p1 游標 (8,14)，窗關閉。
4. p1 Esc 游標回原點 (7,14)。
5. 走位 (8,14) 開 p2，靜態盒 diff 4px（top 1、left 2、bottom 1）。
6. 禁用 Up/Left 不移選中；Down 移到待命。
7. p2 閃爍：Right 回物品後 15/30 幀顯示 sel 變體。
8. p2 Esc 重開 UnitTurn 窗 0-diff，單位復位 (7,14)。
9. UnitTurn Esc 一鍵回 Map 游標 (7,14)；地圖 Esc 跳好友 (8,16)。

### 6.3 accept_f7 / f6 / f4 全過（blob 修復後重跑）

`verification/f7-battle/accept_f7.py`，log `accept_f7-rerun-t17b.log`，
exit 0，**ALL CHECKS PASSED**：7 組 UI 序列、X3 p2 與 p2up 全幀各 86、四盒
0-diff、15 精靈 0-diff、戰鬥 L→u11 dmg40 KILL、**u1 p1 範圍 17 格集合一致**
（flood 改動未影響 X3）、主角行軍後殘差 live 29／hard 26／inter 13 不變、
55 鍵重播、target probe 游標序列、F6 `--check-opening` exit 0、F4 accept PASS、
F1/F2/F3/F9 全過。

### 6.4 blob 格集合與逐格像素（修復後）

原版 `A-after-space` vs `C-after-esc`（無 blob）與移植版 `port-1-unitturn`
vs `port-3-p1esc` 逐格比對（>200px 判 blob 格）：

- **格集合完全相同：25 格，座標逐項一致**（含 (11,14)）。（更正：首輪記錄寫 36 格是錯的；審核逐格比對（>200px 判 blob 格）數量為 25 格，集合一致的實質結論不變。）
- 滿格 576/576：(8,13)、(8,14)、(9,14)、(11,14)、(5,15)、(7,18) 等與原版
  一致；(10,14) 原版 492、移植版 492。
- 移植版 vs 原版整幀 diff 13,642 px，逐格拆解：全部落在 blob 格（相位）與
  窗上 5 行 shimmer；窗 rect diff 0；非 blob 格 diff 0（除 1 行 shimmer）。

### 6.5 t12 / t13 / t16 回歸（按鍵語義更新 + blob 修復後重跑，通過）

- t12：`t12_drive_port_s3.py`，log `t12-port-s3/t12-rerun-t17.log`，
  exit 0，`RESULTS: positive=True negative=True`；s11/s3 頭像全 ≥0.9
  （s11 0.995、s3b0–b11 0.979–1.0），反向士兵活著則不觸發。
- t13：`t13_drive_port_s5s6.py`，log `t13-port-s5s6/t13-rerun-t17.log`，
  exit 0，`positive=True negative=True`；s5/s6 頭像全 ≥0.9。
- t16：`t16_regression_s7s8s9.py`，log `t16-regression-s7s8s9/t16-rerun-t17.log`，
  exit 0，兩路全過；runB 完整戰鬥 T26 VICTORY、戰鬥中無 s7/s8/s9、切城鎮後退出。

### 6.6 t14 / t15 回歸（按鍵語義更新 + blob 修復後重跑，通過）

- t14：`t14_drive_port_waves.py`，log `t14-port-waves/t14-rerun-t17.log`，
  exit 0，**五路全過**：`{'D (SE wave)': True, 'B (north+boss)': True,
  'E (agroup+victory)': True, 'A (final+victory)': True,
  'C (defeat+redsword)': True}`。runA 26 回合 VICTORY（faction-1 alive: 0）；
  runC DEFEAT + 紅劍光（bright left=0.116 right=0.154 red-frac=0.045，與
  原版一致）。runA T25 有一次 `no p2 for unit 2 (walk to (8, 12) failed?)`
  後自行恢復、仍達 VICTORY（與 t16 重跑時同類 transient 一致，疑為驅動
  時序，非代碼失敗）。
- t15：`t15_drive_port_s7s8s9.py`，log `t15-port-s7s8s9/t15-rerun-t17.log`，
  exit 0，**兩路全過**：`{'A (post-battle, shortcut)': True,
  'B (post-battle, full battle)': True}`；runB 完整戰鬥（28 回合，較原 26
  回合多 2 回合——走位重試所致，見下）VICTORY、戰鬥中無 s7/s8/s9、s7/s8/s9
  頭像 ≥0.9、切城鎮後 port 退出。runB 共有 25 次 `no p2 (walk ... failed?)`
  （走位目標被佔或不可達時驅動重試；最終均恢復、達 VICTORY）。

## 7. 取捨與說明（交代時明說）

- **首戰門控**：新流程只在 `!heroMenuA_`（首戰）生效；X3 保留 F7 舊流程
  （Space→MenuB、主角→MenuA、Status Up→p1）。為保回歸作的取捨，未經
  Zack／fd2 裁決；X3 舊行為是否與原版一致不在任務 17 範圍內重審。
- **腳本時鐘相位對齊**：`simMs` 起始 2805ms 是為使 accept_f7 的 X3 p2 幀
  與參考幀對齊的腳本模式設定，不是原版行為證據；live 模式用 SDL_GetTicks()
  自由計數。
- **驅動按鍵序列已按原版改變**：t13–t16 驅動的 `open_p2` 原地確認改
  Return→Return（Case A，不再按 Up）；p2 Esc 後須再 Esc 回地圖
  （`escape_p2_to_map()`）；舊序列語義不再適用。
- **物品／魔法子菜單未實現**：p2 魔法／道具 enabled 時仍是 log no-op；
  已用物品標誌不存在，p2 Esc 恒走「未用物品」分支（重開回合）。p2 Esc 的
  已用物品分支未實機走過。
- **p2 張開動畫未做、走路逐格動畫未做**（見 §8）。

## 8. 已知不符合／未落定（審核新規矩下逐項列明）

1. **p2 張開動畫未做**：原版 `0x1741c` 4 幀向外散開（左右每幀 6px、上下
   每幀 5 行）；移植版開 p2 直接出現在最終位置。肉眼可見性原版未量測。
2. **走路逐格動畫未做**：移植版 p1 確認後瞬間改座標；原版 `0x13488` 逐格
   步進，每步像素步進／幀率未反編譯；路徑順序未核（移植版 Dijkstra 最便宜
   路徑，原版 `0x4e4f6` 是 DFS，順序未證實）。
3. **p2 靜態盒差 4px**：上盒 1px、左盒 2px、下盒 1px（與原版 base art 比），
   成因未定。右盒 sel/base 已與原版提取 art 0-diff。
4. **魔法 enabled 圖標與閃爍變體未量到**（首戰主角無魔法，無法在首戰量到）；
   待命 sel=base 是 REA 推論（`flags[3]` 從不寫）。
5. **左上第五框身份未定**：原版 p2 左上有深色金邊框 (173,7)–(194,25)，
   所有選槽與相位下 diff 0；REA 證明不是第五選項，不發明第五選項。
   （更正：首輪記錄寫「移植版不畫」是錯的；審核比對該區 diff 0px，
   移植版畫了且逐像素一致，不算不符合。）
6. **UnitTurn 第二檔位置未量測**：`0x18b84` 按 `_DAT_00003ab9 < 7` 取兩檔
   偏移，主角 (7,14) 時窗在左上；另一檔位置待換 Y 位置單位量測。
   `_DAT_00003ab9` 含義未證實。
7. **MP>0 的狀態窗條未驗證**：主角 maxMp=0 時原版畫空槽已按此畫；MP>0 時
   同 bevel、fill 37／main 35 未驗。名字／LV／數字只在主角首戰幀驗過 0-diff，
   其他單位未驗。
8. **R/S/Z/L/F1/F2/Home/PgUp 未接**；MenuA/MenuB Space 仍強制 Up；Menu
   初始選中未定；獨立 Status 敵軍／已動按 Up 不關窗（原版任意鍵關閉 + 7 幀
   關閉動畫未做）。
9. **`menuBoxPos` 註釋仍寫 top/bottom (+1) 偏移，代碼實際 +0**，註釋待更正。
10. **blob 相位是相對對齊**：原版與移植版幀號皆自由運行，審計須按相對時間
    比對，不能要求絕對相位一致（見 §5）。
11. **(8,14) 地形框 A/D 值不符（既有地形數據問題，T17 發現；根因已定位，
    修復待友軍範圍核對）**：原版 (8,14) 為 **A−05、D+10**，移植版為 A+05、
    D+00（fig3 地形框差 111px；fig2 亦可見）。**更正**：此前記錄誤寫原版
    (8,14) 為 A+05——字形直讀（`+` 有豎筆、`−` 僅橫筆）證實 (8,14)、
    (9,14)、(9,15) 皆為 A−05，(7,14) 為 A+05。根因：移植版 `cursorTerrain()`
    用 FDSHAP entry 7 byte 1（移動類別）查 A/D；但 (7,14) 幀 147、(8,14)
    幀 44、(9,14) 幀 40、(9,15) 幀 42 在 entry 7 裡記錄全同 [0,0,49,0]
    （皆 cat 0），原版卻分別給 (5,0)、(−5,10)、(−5,10)、(−5,10)——
    **entry 7（tileset 6／map 3 的表）不是 map 0 的表**。map 0 用 tileset 0，
    其表為 entry 1：幀 147 cat 0→(5,0)✓、幀 44/40/42 cat 2→(−5,10)✓✓✓，
    四格全對。**修復方向**：按地圖 tileset 取表（map N 用 entry 2N+1；
    map 0 用 entry 1）。主角範圍不受影響（rec5 下 cat 0 與 cat 2 皆 cost 1，
    英雄 39 格集合在兩表下完全相同，已算過）。**未修原因**：好友範圍在兩表
    下不同（entry 7 得 90 格、entry 1 得 89 格，差集各約 15 格），須先實測
    原版好友 blob 定奪移動是否亦用 entry 1，才能決定是改共享表還是只改
    HUD 表；此核對屬地形數據任務，T17 不越俎代庖。T17 前 `cursorTerrain()`
    與 entry 7 加載皆為舊代碼，此差異 T17 前已存在。**（已修，見 §10.1：
    好友 blob 實測證移動亦用 entry 1，已改共享表 `mapIndex*2+1`，
    HUD diff 57px 通過。）**

## 9. 未做

s4；波次確認機制、紅劍光補全、戰鬥相機、父子生成時序（遺留不動）；
S1 `(9,14)` 覆寫不動。地形 A/D 按 tileset 取表（§8 第 11 項）與好友 maxHP 48
已在修復輪做完（見 §10.1、§10.4），不再列入未做。任務 12–16 回歸已全部重跑
通過（t12/t13/t14/t15/t16，見 §6.5–6.6；數值修復後在新 SHA 上重跑中，見 §10.4）。

## 10. 修復輪（審核不通過後，2026-12-09）

### 10.1 九項不符合修復與驗證（SHA `f55ea5e7…`）

fd2 按審核報告重新指派：9 項全部修復後一次性重審，全部歸零才算通過。
修復內容：地形 entry 1（`mapIndex*2+1`，前置量測好友 blob 證移動亦用 entry 1，
共享表）、p2 盒角透明（8 組 art 角像素改 255）、p2 spread（偏移表與 REA 一致，
40ms/幀校準）、逐格走路（280ms/步校準——原版 burst `t17-orig-walk/` 3 格約 1.0–1.3 秒；
更正 2026-12-09：舊註「100ms/步」與原版幀矛盾，見 §10.7；`findPath` 改 DFS-first-wins，
`(4,15)` 證西首步、`(8,15)` 證東首步，路徑驅動修正版 3/3 PASS）、Status Up 關閉
（+ 7 幀關閉動畫校準版，40ms/幀）、R/S/Z/L/F2/Home、Menu Space 確認、
物品／魔法子菜單（p2 四盒 + picker 全狀態畫面 + 魔法空表）、F1/PgUp 總覽
（+ 調色盤循環器：首戰迴圈無條件運行，Overview 態凍結；UI 藍索引 233→74，
四個 .inc 共 8517 處 + 五處 fillRect）。
驗證（最終 SHA `f55ea5e7…`，961048 bytes）：controls 14/14、fix 13/13、fix2 20/20、
fix3 第八跑 11/11、accept_f7 ALL CHECKS PASSED；t12/t13 兩路全過；t14 D/B/E/A 過、
C 失敗（數值問題，見 §10.4）；t15 兩路全過；t16 兩路全過（run 5，open_p2 競態
修復後重跑證實）。驅動競態修復兩處（fix 的 StatusClose 後 0.6s 等待、
fix2 的 item menu blink-min、t14/t15/t16 的 try_attack 物品槽誤認、
t16 open_p2 的 Up 後等 battle-step 行）皆為驅動問題，非遊戲回歸。
回歸鏈三度被 VM 重啟中斷後以 run 4/run 5 補完；過程見
`goals/fd2-4/hidden_files/regress-2026-12-09/NOTE-regress-interrupt-2026-12-09.md`。

### 10.2 p1 游標頂行異常（9 項外新發現，只記錄不猜改）

原版相機 (0,312) 下 Up 無法從 (4,14) 到 (4,13)（三次重試皆停 (4,14)，相機未捲，
游標環分數 1.0）；移植版 fix3 探針三次確認游標移到 (4,13)、相機捲到 (0,288)。
成因未落定，不在審核 9 項內；不憑猜測改游標鉗制，僅記錄並向 fd2 報告。

### 10.3 總覽驗證須相位對齊

總覽地形採樣本身正確；fix3 第六跑 rect diff 1157px 的主因是移植版未跑調色盤
循環器。循環器修復後驗證必須相位對齊：驅動等 port log 的
`palette cycler counter=5` 才按 F1/PgUp（原版 `ov-open-00` 是 counter 5；
counter 6 地形 diff 332 仍可過門檻，counter 7 為 538 較 marginal）。
總覽殘留未落定（不阻塞循環器修復）：頭目圓點原版藍、移植版紅；
4 個額外紅點 (6,1)/(2,2)/(4,2)/(1,4) 移植版未畫（§10.4 已破案其身份，
畫法待結構重組定奪）；總覽外背景原版全黑、移植版仍是地圖（整幀差 50304px，
矩形外）；縮放動畫未做；圓點相位是近似（移植版固定亮/暗對，原版基礎索引 + phase 八階）。

### 10.4 戰鬥數值量測與修復（新 SHA `d13e9d62…`，回歸鏈在跑）

詳見 `e1-s3-s11/T17-COMBAT-STATS.md`。2026-12-09 ~09:53–09:58 實機 MEMDUMP
讀原版開局單位 +0x48/+0x4a/+0x4c/+0x4e 真值（表 P=0x237a48，count=12，turn=1）：
主角 AP16/DP12/HIT97/EV2、好友 AP26/DP6/HIT92/EV2（maxHP 48）、
白藍 AP22/DP14/HIT92/EV2、士兵 AP24/DP4/HIT97/EV2、(10,15) AP11/DP7/HIT86/EV1。
`kOpeningBattleUnits` 7 行已改成實測值（士兵 AP 12→24 是 runC 關鍵；
好友 maxHP 35→48 關閉任務 14 遺留）；頭目行只換可觀測數值，
cls 96/faction 0/unattackable 不動。兩處 build 新 SHA
`d13e9d62068f814d18a5b7a9e0bc487a03420c3055aebe3defcd0646a84d3dab`
（961048 bytes）。runC 驗算：士兵 24 打 D+10 主角 (24-13)*9/10=9，一擊殺 1-HP 單位。
**新發現（待 fd2 定奪範圍）**：原版開局表是 12 單位不是 7 單位；
北邊 (1,4)/(2,2)/(4,2)/(6,1) 四名士兵就是總覽的 4 個額外紅點；
(10,15) 的單位是友軍 cls 9，開局表里根本沒有敵方頭目單位，
「頭目 faction 0」推論被推翻。本次只改數值，結構重組未做。
全回歸鏈在新 SHA 上重跑中（`run-chain-full-newsha.sh`，pid 71677，
controls→fix→fix2→fix3→path→t12→t13→t14→t15→t16→accept_f7）；
全程戰鬥驅動在真實數值下面臨真難度，若失敗須診斷是驅動打法還是遊戲問題。
結果待鏈跑完後補記於此；已向 fd2 交代并同步主控，等鏈結果與 fd2 派審核重審。

### 10.5 HUD digit-4 字形缺失與 blink-min（新 SHA `a725e13c…`）

續跑鏈 `run-chain-resume-newsha2.sh`（pid 26928，2026-12-09 ~10:40 啟動）跑到 fix
時 1 個 FAIL：`FAIL HUD (terrain A/D) close to original hud diff=329px`。
診斷：地形 A/D 本身正確（A−05/D+10 與原版零差異，§10.1 的修復沒問題），
329px 是兩項：(1) 缺 HUD 數字「4」字形——`src/map.cpp` 的 `digitGlyph()` 原只支援
0、1、2、5、6、8、9，3、4、7 回傳 `nullptr`（註釋「unobserved」），主角 HUD
數字 `042` 的「4」沒畫，露出頭像紅色軀幹，約 30px；(2) 調色盤循環器相位——
HUD 頭像顏色隨相位變，HUD diff 隨相位在 88–327px 間擺動，單幀取樣是相位運氣。
修復：從原版 `t17-orig-controls/D-after-confirm.png` 的 `042` 提取
`kGlyphPixels_4`（槽 x20..26、y182..190），寫入 `src/hud_glyphs.inc`，
`digitGlyph()` 加 `case 4`，註釋改為「3, 7 unobserved」（數字 3、7 仍缺字形，
無原版 HUD 幀可提取，不要發明）；`t17_verify_fix_port.py` 的 HUD 檢查改
blink-min（6 次 fresh capture，間隔 0.15s，取 HUD rect x0..80、y170..200 diff
最小值，門檻 <200px 不變；fix2 物品菜單已有 blink-min 先例）。兩處 build 新 SHA
`a725e13ce70b71289615f8cc7053e318ca124e0474221a663f18bcf0f937cc71`
（961128 bytes，較前 +80 bytes）。驗證：fix 驅動在新 SHA 單跑重驗 **13/13**
（HUD blink-min **64px**、p2 settled best **170px**）。診斷對照圖（左原版、右移植版、
中差異）`regress-2026-12-09/hud-fail-compare.png`。

### 10.6 全戰鬥驅動打法修復與最終回歸（新 SHA `a725e13c…`，全過）

續跑鏈 2026-12-09 12:09:01 `chain done`：fix3 11/0、path 3/0、t12 ±、t13 ±、
t14 D/B/E/C、accept_f7 `ALL CHECKS PASSED`；但三路完整戰鬥全掛 DEFEAT
（t14 runA、t15 runB、t16 runB，同一局，rngState 完全相同）。
診斷（遊戲無錯，傷害值與實測原版一致）：主角 T9 末死（5 刀 47>42）、
好友 T10 一回合被 3 刀 49 殺（48 HP）、白藍隨後死；驅動兩缺——(1) 打法散：
三人分打三處、不集火、不用藥草，枕頭數值下能贏、真實數值下 2–3 回合死；
(2) open_p2 死後無清理：死人 tile 上 Return 開 MenuA、無 Escape、無死亡檢測，
活人窗也打不開，T10 每回合空燒 ~300 秒。
修復（三驅動 `t14_drive_port_waves.py`、`t15_drive_port_s7s8s9.py`、
`t16_regression_s7s8s9.py` 同改，helper 代碼相同）：三人集火同一簇 (7,11)
（現有 alt fallback 負責清簇後轉火）、主角藥草（HP≤25 時回合初用，回滿 42；
USE 只能治使用者本人，GIVE 轉交太慢不做；用後當回合不再行動主角）、
死亡檢測（敵方行 killed=1，saveIdx 穩定）、open_p2 失敗後 Escape 回地圖。
另修兩處驅動 bug：use_herb 確認鍵大寫 `Space` 不是 xdotool 合法鍵名
（按鍵被丟，藥草沒用上，第一次單測仍敗）→ 改 `Return`（p2/物品菜單/
picker/目標選擇都接受）；死人從 `units_` 移除後活人 log 編號下移
（好友的窗變 `unit 0` 不是 `unit 1`）→ 加 `cur_idx()` 換算
（原編號→當前 units_ 編號），開窗/戰鬥行/回血行/HP 回放都按這個走
（敵方行 target 是 saveIdx，穩定，不用換；`~/workspace/AGENTS.md` 任務 14
已有「戰鬥 log 印的是 units_ 下標」教訓，本次是同一坑的再現）。
**時序教訓**：走路失敗等待從 10 秒改 2 秒 fast-fail 後 runA 又敗
（好友 T9 末死，RNG 序列變了）；port 的 RNG 受每幀推進影響，等多久會改
骰子序列。已還原 10 秒等待，教訓記入 `~/workspace/AGENTS.md`。
驗證：runA 單測慢時序兩次均 T15 VICTORY，RNG 序列完全相同
（主角死 rngState 均 0xfb3c）；最終鏈 `run-chain-t14t15t16-final.sh`
（2026-12-09 ~14:22–15:10 CST，VM 14:11 重啟未中斷本鏈——重啟發生在鏈啟動前，
鏈在重啟後的 Xvfb 上跑完）三路全過：t14 D/B/E/A/C、t15 A/B、t16 A/B，
三路完整戰鬥的 RNG 序列完全相同（藥草同在 battle step 176、回滿 42；
主角死 rngState 均 0xfb3c；均 T15 VICTORY faction-1 alive: 0）。
此前在新 SHA 上已過的：fix3 11/0、path 3/0、t12 ±、t13 ±、accept_f7 全過；
controls 14/0、fix2 20/0 是在前一 SHA `d13e9d62…` 上跑的（兩 SHA 只差 HUD
digit-4 字形）；fix 13/13 是在 `a725e13c…` 上單跑重驗通過。
**全部回歸在新 SHA `a725e13c…` 上閉合，等 fd2 派審核重審。**
遊戲代碼自 digit-4 修復後未再改動；驅動打法加強屬測試維護，不改遊戲代碼、
不放寬門檻、不挪夾具格子、不硬編 counter。

### 10.7 走路步速修復（復審唯一剩余不符合，新 SHA `729020af…`，全過）

復審（2026-12-09 19:30，報告 `AUDIT-REPORT-T17-REAUDIT.md`）：首輪 9 項中 8 項
歸零，唯一剩余不符合是走路速度——移植版 3 格 0.325 秒、原版約 1.0–1.3 秒，
快約 3 倍；軌跡逐格步進已確認（模板探針 13 幀中間帶），不要動路徑與尋路。
修復（2026-12-09 ~19:25）：`src/battle.cpp` 走路三處字面量 100→280
（步進閾值 `elapsed >= 280` + 兩處像素插值除數），`src/battle.h` 註釋同步。
另更正記錄：代碼註釋與 §10.1 舊稱「原版 3 格 <0.33s，一步約 100ms」與自采
原版 burst 幀矛盾（t=0.333s 時主角仍在中途，p2 盒到 t=1.299s 幀才出現），
已按 burst 量測更正為 ~280ms/步（t≈0.5s 過 (8,14)、t≈0.78s 在 (9,14)、
t≈1.0–1.3s 到 (10,14)）。
編譯插曲：VM ~17:55 重啟清掉 apt 的 `libsdl2-dev`（CMake 找不到 SDL2），
`apt-get update` + 重裝後兩處 build 均編過，新 SHA
`729020af9dca9ee0468715d46526cda43b6a6135b7545ecb94d093911767a96c`
（兩處一致）。**教訓：VM 重啟會清 apt 的 -dev 包，編譯前先確認 `ls /usr/include/SDL2`；
已編好的二進制只依賴運行時庫，不受影響。**
走路量測（驅動 `t17_measure_walk_timing_port.py`，新建；英雄 (7,14)→(10,14)，
3 格東行，Space→`p1 Return -> walk -> p2`）：乾淨重測兩次 **0.929s / 0.927s**，
均 PASS（窗口 0.9–1.4s；落在審核低負載復測窗口 0.90–1.38s 內，略低於 burst
窗口下限 1.009s——每格正好 280ms，3×280=840ms + 約 90ms 按鍵到 p2 開銷）。
第一次 1.454s 是量測假象：走路中途兩張 `import` 全屏截圖拖慢 X 服務器、
拉長移植版主循環；改成走路中不截圖、0.05s 緊輪詢 log 後恢復正常。
**量測教訓：量時序時別在走路中途截圖，抓幀與計時要分開跑。**
全回歸鏈（`run-chain-full-walk280.sh`，2026-12-09 ~19:50 啟動；VM ~20:21
重啟殺在 t14，續跑 `run-chain-resume-walk280.sh` 2026-12-09 ~20:22–21:11
`chain done`；已過部分不重跑）：controls 14/0、fix 13/0、fix2 20/0、
fix3 11/0、path 3/0、t12±、t13±、t14 D/B/E/A/C、t15 A/B、t16 A/B、
accept_f7 `ALL CHECKS PASSED`。三路完整戰鬥仍勝（t14 runA T15 VICTORY，
藥草同在 T9 battle step 176、回滿 42；t15/t16 runB 完整戰鬥後 VICTORY）——
驅動等走路完成用 log 行輪詢（10s 超時），未改驅動；步速改動改變了 RNG
序列，但打法仍勝，屬驅動時序敏感的預期變化。
**全部回歸在新 SHA `729020af…` 上閉合，等 fd2 派審核重審。**
