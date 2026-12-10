# T17 p2 指令選單閃爍量測

fd2-4 任務 17。原版首戰，主角移到 (8,14) 後開 p2，量測四槽圖標的兩相位
（REA T17-REA-BATTLE-CONTROLS.md §3.7：選中項圖標在兩變體間閃爍，
相位約 165 ms；圖標公式 `items*2 + flags*3 + phase`）。

## 驅動

- `t17_measure_p2_blink.py` → `t17-p2-blink/`：驅原版到首戰，Space、Right、
  Space 把主角移到 (8,14) 確認開 p2；抓 `p2-open.png`；open-burst 12 幀；
  再依序選 Up=attack、Left=magic、Right=item、Down=standby，每槽抓 a 幀、
  sleep 0.20 抓 b 幀、sleep 0.20 抓 c 幀。
- `t17_measure_p2_dense.py` → `t17-p2-dense/`：Space、Right、Space 開 p2，
  立即 fast burst 1.0 秒抓 spread，再以約 55 ms 間隔抓 blink 3.3 秒。
  實際抓圖耗時使 spread 只有 5 幀、blink 只有 11 幀。收尾 `bb.stop()` 拋
  `AttributeError`（BattleBot 無 stop 方法），驅動 exit 1，但幀文件已寫完；
  殘留 DOSBox（窗口 2097163、PID 39338）已 `kill -9`，之後 xdotool 乾淨。

## 結論

- 主角在 (8,14) 時攻擊禁用（無近戰目標）、魔法禁用（無魔法）、物品可用、
  待命可用；初始選中應為物品。dense 序列未按方向鍵，右盒（物品）自行閃爍，
  印證初始選中物品。
- 精確盒區 diff：左盒、下盒、左上第五框在所有選槽 a/b/c 間 diff 0；上盒
  y8–21（排除主角精靈覆蓋的 y22–27）diff 0；上盒全高 88 px diff 全在
  y22–27，是主角 idle 精靈，不是攻擊圖標閃爍。
- 右盒（物品）雙相位 diff 91 px，diff bbox x[223,238]、y[32,47]。dense
  blink-00 與 blink-01 即兩相位；11 幀中 blink-00/02/03/05/07/09 為變體相位，
  blink-01/04/06/08/10 為 base 相位（相對 blink-00 的右盒 diff 分別 0 或 91）。
- 移植版舊 `kArt_p2_right` 與原版 base 相位（blink-01）只差 1 px，與變體相位
  （blink-00）差 92 px；魔法選槽時右盒未選中，與 base 相位 diff 0、與變體
  diff 91。ASCII 對照顯示變體相位物品圖標更完整（多出 197/77 筆畫），
  base 相位圖標較淡。
- 已從 blink-00 提取變體相位為 `kArt_p2_right_sel` 寫入 `src/battle_p2.inc`。
  過程中曾誤把 blink-01（base）寫入，後已用腳本替換為 blink-00 並驗證：
  與 blink-00 diff 0 px、checksum 91031、與舊 `kArt_p2_right` diff 92 px。
  `/tmp/p2_right_sel.inc` 是 blink-00 版本，但正式來源以 `src/battle_p2.inc` 為準。
- 其他盒與移植版舊 art 對照：上盒 rows0–13 與 `kArt_p2_top_disabled` 差 1 px
  （全高 92 px 差含精靈覆蓋行）；左盒與 `kArt_p2_left` 差 2 px；下盒與
  `kArt_p2_bottom`／`kArt_p2_bottom_sel` 各差 1 px。1–2 px 差成因未定，
  不要宣稱逐像素完全一致。
- 張開動畫：open-burst 12 幀與 dense spread 5 幀中，金色像素 bbox 恒為
  x[172,243]、y[8,71]，計數 550–570 的變化來自閃爍／精靈；所有抓到的幀都已
  落定，張開 4 幀可見性仍未落定（REA 0x1741c 循環內無顯式延時）。
- 魔法 enabled 圖標與閃爍變體未量到（首戰主角無魔法）；左上第五框身份未定
  （不畫、不發明第五選項）。

## 移植版實作對照

- `renderP2` 以 `phase = blobStep_ % 2`（blobStep_ 每 165 ms 進一位）切換選中項
  變體：攻擊選中時 phase 1 用 `kArtGlyph_p2_top_enabled_sel`，物品選中時
  phase 1 用 `kArtGlyph_p2_right_sel`；魔法無 sel 變體、待命 sel=base，故不閃。
- 綜合驗證 `t17_verify_controls.py` 第 5／10 項以快速連拍（20／30 幀、約 0.05 s
  間隔）對右盒逐幀分類（近 sel art 者判 sel）：Down 前 11/20 幀為 sel、Down 後
  0/20；Right 回物品後 15/30 幀為 sel。單幀比對是相位敏感的，不可用單幀論
  閃爍有無。
