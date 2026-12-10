#include "battle.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <functional>
#include <queue>
#include <set>

#include "battle_art.inc"
#include "battle_banner.inc"
#include "battle_confirm.inc"
#include "battle_font.inc"
#include "battle_frame.inc"
#include "battle_war.inc"

namespace {

// --- helpers -------------------------------------------------------

void fillRect(Framebuffer& fb, int x0, int y0, int x1, int y1,
              std::uint8_t index) {
    for (int y = y0; y <= y1; ++y) {
        if (y < 0 || y >= Framebuffer::kHeight) continue;
        for (int x = x0; x <= x1; ++x) {
            if (x < 0 || x >= Framebuffer::kWidth) continue;
            fb.data()[static_cast<std::size_t>(y) * Framebuffer::kWidth + x] =
                index;
        }
    }
}

void blitArt(Framebuffer& fb, const BattleArt& art, int x0, int y0,
             std::uint8_t skip) {
    for (int y = 0; y < art.h; ++y) {
        int dy = y0 + y;
        if (dy < 0 || dy >= Framebuffer::kHeight) continue;
        for (int x = 0; x < art.w; ++x) {
            int dx = x0 + x;
            if (dx < 0 || dx >= Framebuffer::kWidth) continue;
            std::uint8_t v =
                art.pixels[static_cast<std::size_t>(y) * art.w + x];
            if (v == skip) continue;
            fb.data()[static_cast<std::size_t>(dy) * Framebuffer::kWidth +
                      dx] = v;
        }
    }
}

// Blits a 16x16 font glyph (F6) with the dialog shadow (+1,-1) and
// (+1,0) in the shadow colour. Verified pixel-exact in F6.
void blitGlyph16(Framebuffer& fb, const FontTable& font, std::uint16_t idx,
                 int x0, int y0, std::uint8_t text, std::uint8_t shadow) {
    std::uint8_t bits[256];
    font.glyphBitmap(idx, bits);
    for (int y = 0; y < 16; ++y) {
        for (int x = 0; x < 16; ++x) {
            if (!bits[static_cast<std::size_t>(y) * 16 + x]) continue;
            int dx = x0 + x, dy = y0 + y;
            if (dx < 0 || dx >= Framebuffer::kWidth || dy < 0 ||
                dy >= Framebuffer::kHeight)
                continue;
            // shadow first (so the main ink overwrites it).
            // Matches text.cpp: the shadow is the glyph blitted at
            // (-1,+1) and (0,+1) (down-left and straight down).
            if (dx - 1 >= 0 && dy + 1 < Framebuffer::kHeight)
                fb.data()[static_cast<std::size_t>(dy + 1) *
                              Framebuffer::kWidth +
                          dx - 1] = shadow;
            if (dy + 1 < Framebuffer::kHeight)
                fb.data()[static_cast<std::size_t>(dy + 1) *
                              Framebuffer::kWidth +
                          dx] = shadow;
            fb.data()[static_cast<std::size_t>(dy) * Framebuffer::kWidth +
                      dx] = text;
        }
    }
}

// Blits one small-font glyph (battle_font.inc). Background 233 is
// skipped (the glyph's own shadow is part of the stored pixels).
void blitSmall(Framebuffer& fb, const BattleGlyph& g, int x0, int y0) {
    for (int y = 0; y < g.h; ++y) {
        int dy = y0 + y;
        if (dy < 0 || dy >= Framebuffer::kHeight) continue;
        for (int x = 0; x < g.w; ++x) {
            int dx = x0 + x;
            if (dx < 0 || dx >= Framebuffer::kWidth) continue;
            std::uint8_t v =
                g.pixels[static_cast<std::size_t>(y) * g.w + x];
            if (v == 233) continue;
            fb.data()[static_cast<std::size_t>(dy) * Framebuffer::kWidth +
                      dx] = v;
        }
    }
}

// Like blitSmall, but remaps the stored shadow (76, as extracted
// from the war report) to the given shadow colour. The status
// window uses shadow 75, not 76; glyphs extracted from the status
// window itself already carry 75 and are unaffected.
void blitSmallShadow(Framebuffer& fb, const BattleGlyph& g, int x0,
                     int y0, std::uint8_t shadow) {
    for (int y = 0; y < g.h; ++y) {
        int dy = y0 + y;
        if (dy < 0 || dy >= Framebuffer::kHeight) continue;
        for (int x = 0; x < g.w; ++x) {
            int dx = x0 + x;
            if (dx < 0 || dx >= Framebuffer::kWidth) continue;
            std::uint8_t v =
                g.pixels[static_cast<std::size_t>(y) * g.w + x];
            if (v == 233) continue;
            if (v == 76) v = shadow;
            fb.data()[static_cast<std::size_t>(dy) * Framebuffer::kWidth +
                      dx] = v;
        }
    }
}

// Gold small-font digits (war-report title / bottom counts).
// Gold 3/5/6/8/9 are UNOBSERVED in the war report and return
// nullptr (the caller renders a blank for them).
const BattleGlyph* smallGoldDigit(int d) {
    switch (d) {
        case 0: return &kBattleGlyph_d0;
        case 1: return &kBattleGlyph_d1;
        case 2: return &kBattleGlyph_d2;
        case 4: return &kBattleGlyph_d4;
        case 7: return &kBattleGlyph_d7;
        default: return nullptr;
    }
}

// Blue small-font digits (the "100000083" number). Blue 2/5/6/9
// are the HUD font (hud_glyphs.inc) -- NOT used here; only the
// war-report blue digits extracted from the original are present.
const BattleGlyph* smallBlueDigit(int d) {
    switch (d) {
        case 0: return &kBattleGlyph_b0;
        case 1: return &kBattleGlyph_b1;
        case 2: return &kBattleGlyph_b2;
        case 3: return &kBattleGlyph_b3;
        case 4: return &kBattleGlyph_b4;
        case 5: return &kBattleGlyph_b5;
        case 8: return &kBattleGlyph_b8;
        default: return nullptr;
    }
}

// Status-window blue digits: same as smallBlueDigit, except "1"
// uses the narrower status-window "1" (kBattleGlyph_b1s).
const BattleGlyph* smallBlueDigitStatus(int d) {
    if (d == 1) return &kBattleGlyph_b1s;
    return smallBlueDigit(d);
}

// --- verified data -------------------------------------------------

// Initial map-3 units (CONTINUE load state, S coordinates).
// Save-decrypted, F7-IMPLEMENT-PLAN §2 / F7-UNBLOCK-2-STATIC §1:
// 24 live records in SAVE ORDER (7 friendlies + 17 enemies).
// HP/MP/level are the save values (status-window values agree for
// u0/u1). Enemy HUD numbers are taken as HP (X3 p1 probes: soldiers
// 070, mages 030 -- equal to HP; whether the HUD number is HP or a
// separate field is UNVERIFIED, see F7-IMPLEMENT-2026-12-03.md §5).
// Combat fields (F7, 2026-12-03): AP/DP/HIT/EV/MV + weapon id are
// save-decrypted and cross-checked 24/24 against the FD2.EXE
// weapon table at file offset 0x792c1 (23 bytes/record; minR =
// byte 0xb, maxR = byte 0xc, type = byte 0x09, param = byte 0x0a).
// critIdx = save byte 0x20 (crit-table index + 1). moveIdx: 3 for
// u2 (L, spear), 5 (standard) for everyone else. hasSpells: u1
// (friendly mage) and the two mage classes; hasItems: friendlies
// only (assumed -- only L's item icon was verified blue in p2).
// iconBase = cls*12+1.
// Fields: x, y, iconBase, number, hp, mp, level, enemy, acted,
//   name, maxHp, maxMp, cls, ap, dp, hit, ev, mv, moveIdx,
//   weaponId, minR, maxR, type, param, critIdx, spells, items
const BattleUnit kInitialUnits[] = {
    // --- south friendlies (save order u0-u6) ---
    {10, 16, 1, 29, 79, 0, 5, false, false, {0x024, 0x025}, 79, 0, 0, 52, 38, 105, 10, 4, 5, 1, 1, 1, 0, 0, 1, false, true},    // u0 hero 索爾, cls 0, 鋼劍
    {10, 17, 109, 51, 51, 24, 4, false, false, {0x035, 0x036}, 51, 24, 9, 23, 23, 90, 5, 4, 5, 52, 1, 1, 0, 0, 5, true, true},   // u1 mage, cls 9, weapon 0x34
    {9, 17, 49, 86, 86, -1, 5, false, false, {0, 0}, 86, -1, 4, 56, 30, 100, 10, 7, 3, 20, 1, 2, 0, 0, 3, false, true},         // u2 L 盜賊, cls 4, 刺矛 0x14
    {9, 18, 361, -1, 69, -1, 3, false, false, {0, 0}, 69, -1, 30, 40, 27, 97, 7, 4, 5, 72, 1, 1, 0, 0, 25, false, true},        // u3, cls 30, weapon 0x48
    {11, 17, 13, 52, 57, -1, 3, false, false, {0, 0}, 57, -1, 1, 59, 13, 94, 4, 4, 5, 33, 1, 2, 0, 0, 2, false, true},          // u4, cls 1, weapon 0x21
    {11, 18, 97, -1, 44, -1, 3, false, false, {0, 0}, 44, -1, 8, 55, 16, 96, 6, 4, 5, 45, 2, 4, 2, 4, 4, false, true},          // u5, cls 8, weapon 0x2d (type 2, param 4)
    {10, 18, 25, -1, 61, -1, 4, false, false, {0, 0}, 61, -1, 2, 44, 31, 103, 8, 4, 5, 1, 1, 1, 0, 0, 1, false, true},          // u6, cls 2, 鋼劍
    // --- north enemies (save order u7-u23) ---
    {12, 2, 1153, 70, 70, 0, 5, true, false, {0, 0}, 70, 0, 96, 55, 13, 100, 5, 4, 5, 1, 1, 1, 0, 0, 7, false, false},  // u7 soldier, cls 96
    {9, 1, 1153, 70, 70, 0, 5, true, false, {0, 0}, 70, 0, 96, 55, 13, 100, 5, 4, 5, 1, 1, 1, 0, 0, 7, false, false},   // u8 soldier
    {10, 2, 1153, 70, 70, 0, 5, true, false, {0, 0}, 70, 0, 96, 55, 13, 100, 5, 4, 5, 1, 1, 1, 0, 0, 7, false, false},  // u9 soldier
    {5, 2, 1153, 70, 70, 0, 5, true, false, {0, 0}, 70, 0, 96, 55, 13, 100, 5, 4, 5, 1, 1, 1, 0, 0, 7, false, false},   // u10 soldier
    {8, 4, 1153, 70, 70, 0, 5, true, false, {0, 0}, 70, 0, 96, 55, 13, 100, 5, 4, 5, 1, 1, 1, 0, 0, 7, false, false},   // u11 soldier
    {14, 2, 1153, 70, 70, 0, 5, true, false, {0, 0}, 70, 0, 96, 55, 13, 100, 5, 4, 5, 1, 1, 1, 0, 0, 7, false, false},  // u12 soldier
    {12, 4, 1153, 70, 70, 0, 5, true, false, {0, 0}, 70, 0, 96, 55, 13, 100, 5, 4, 5, 1, 1, 1, 0, 0, 7, false, false},  // u13 soldier
    {6, 4, 1153, 70, 70, 0, 5, true, false, {0, 0}, 70, 0, 96, 55, 13, 100, 5, 4, 5, 1, 1, 1, 0, 0, 7, false, false},   // u14 soldier
    {7, 3, 1153, 70, 70, 0, 5, true, false, {0, 0}, 70, 0, 96, 55, 13, 100, 5, 4, 5, 1, 1, 1, 0, 0, 7, false, false},   // u15 soldier
    {11, 3, 1153, 70, 70, 0, 5, true, false, {0, 0}, 70, 0, 96, 55, 13, 100, 5, 4, 5, 1, 1, 1, 0, 0, 7, false, false},  // u16 soldier
    {13, 3, 1153, 70, 70, 0, 5, true, false, {0, 0}, 70, 0, 96, 55, 13, 100, 5, 4, 5, 1, 1, 1, 0, 0, 7, false, false},  // u17 soldier
    {8, 2, 1153, 70, 70, 0, 5, true, false, {0, 0}, 70, 0, 96, 55, 13, 100, 5, 4, 5, 1, 1, 1, 0, 0, 7, false, false},   // u18 soldier
    {9, 3, 1165, 144, 144, 0, 6, true, false, {0, 0}, 144, 0, 97, 68, 33, 107, 12, 4, 5, 1, 1, 1, 0, 0, 7, false, false}, // u19 captain, cls 97
    {10, 4, 1117, 36, 36, 12, 3, true, false, {0, 0}, 36, 12, 93, 40, 18, 83, 3, 3, 5, 53, 1, 1, 0, 0, 6, true, false},   // u20 mage A, cls 93, weapon 0x35
    {13, 5, 1117, 36, 36, 12, 3, true, false, {0, 0}, 36, 12, 93, 40, 18, 83, 3, 3, 5, 53, 1, 1, 0, 0, 6, true, false},   // u21 mage A
    {9, 5, 1081, 30, 30, 15, 3, true, false, {0, 0}, 30, 15, 90, 31, 15, 86, 6, 3, 5, 53, 1, 1, 0, 0, 5, true, false},    // u22 mage B, cls 90, weapon 0x35
    {7, 5, 1081, 30, 30, 15, 3, true, false, {0, 0}, 30, 15, 90, 31, 15, 86, 6, 3, 5, 53, 1, 1, 0, 0, 5, true, false},    // u23 mage B
};

// --- T5: opening-battle units (first battle, e1 s2 b11 trigger) -------
// Positions + icons: template-matched against FDICON on the original
// battle frame (run2 step-138, map 00 viewport (0,312)), all PERFECT
// scores (see verification/opening-script/t5_match_units.py):
//   hero      icon 1    (7,14)  454/454
//   friend    icon 49   (8,16)  459/459
//   mage      icon 109  (10,15) 398/398 (sprite match only -- the
//   unit at (10,15) is the friendly mage, cls 9, task 18; see
//   the T17 combat-stats note at the end of this header).
// Factions: hero/friend/whiteblue friendly (whiteblue = the
// reinforcement, cls-30 sprite = a friendly class in the X3 save);
// the 3 soldiers are the bandits. The white-blue identity
// (reinforcement vs child) is UNLOCATED (T1 item 7); friendly is
// the best-supported reading (cls-30 sprite, positioned with the
// party, distinct from the red-hat bandits).
// Stats: COMBAT stats (ap/dp/hit/ev) are MEASURED from the
// original's turn-1 memory dump (2026-12-09, MEMDUMP.BIN,
// table P=0x237a48, 12 units; decoded by
// t17_decode_combat_stats.py; record
// verification/opening-script/e1-s3-s11/T17-COMBAT-STATS.md).
// The dump reads +0x48/+0x4a/+0x4c/+0x4e (AP/DP/HIT/EV) directly:
//   hero (7,14)      AP 16 DP 12 HIT 97 EV 2 (was 12/10/100/8)
//   friend (8,16)    AP 26 DP  6 HIT 92 EV 2 (was 12/8/95/8),
//                    maxHP 48 (was 35; the T14 "leave for a later
//                    numeric task" is now superseded by this
//                    measurement -- same fix, same re-verification)
//   whiteblue (11,17) AP 22 DP 14 HIT 92 EV 2 (was 11/10/95/7)
//   soldier cls 96   AP 24 DP  4 HIT 97 EV 2 (was 12/5/90/5)
// The hero's status-window AP:012 is baked art on the item-picker
// full-status screen (kArt_picker_screen), NOT this ap field: the
// status windows this code draws show no AP/EV numbers, so the
// combat values and the displayed 012 do not conflict.
// fd2-4 task 18: the opening table is TWELVE units, in the
// original's table order (T18-INVESTIGATION.md: turn-1/2/3 MEMDUMP,
// P=0x237a48; T17-COMBAT-STATS.md §1 for the combat values).
//   0 hero (7,14), 1 mage (10,15), 2 friend (8,16), 3 whiteblue
//   (11,17), 4-7 the 4 NORTH soldiers (1,4)/(2,2)/(4,2)/(6,1),
//   8/10/11 the 3 visible SOUTHERN soldiers (3,18)/(2,18)/(5,19),
//   9 the DISAPPEARED soldier (4,23) -- in the table, flags bit 0
//   set, still disappeared at T3, HP 28/28, unmoved (see §4 of the
//   investigation record for the never-appears assumption).
// There is NO enemy boss unit in the opening table (the old 7-unit
// enemy-boss model is gone: the (10,15) row is the friendly mage,
// the T6 departBoss is removed; s5's cut-in still plays per task 13).
// The north soldiers ACT from T1 (T1->T2->T3 they move Manhattan 4
// = MV 4 per enemy phase, south/southeast toward the party), so the
// enemy AI must run them (aiEnemyPhase save range 0-23, skipping
// disappeared); the old 7-23 range (which left the opening soldiers
// standing still) was a divergence from the original.
// The (10,15) mage is PLAYER-CONTROLLABLE (Space opens the unit
// turn: status window + move-range blob, T18 §3): faction 2, cls 9,
// name 0x035/0x036 (0-diff template match on its status window),
// MP 8/8 (record +0x44/+0x46), MV 4 (+0x3b), cat 5 (+0x20),
// weapon 0x34 (52, range 1) and spells {0} from the X3 u1 row
// (same character: cls 9, icon 109, name 0x35/0x36, critIdx 5).
// Fields: x, y, iconBase, number, hp, mp, level, enemy, acted,
//   name, maxHp, maxMp, cls, ap, dp, hit, ev, mv, moveIdx,
//   weaponId, minR, maxR, type, param, critIdx, spells, items,
//   aiByte, b1f, b25, b26, b27, mvrec, faction, targetable
//   (+ disappeared, default false; only the (4,23) row sets it).
// (aiByte/b1f/mvrec are the X3 save values of the same class, needed
// by the enemy AI; the ch1 values are unverified placeholders.)
// faction/targetable: fd2-4 task 14 (original byte+6 faction and the
// p2-target rules; T14-BOSS.md §4/§5): friendlies 2, soldiers 0.
// Soldier HP 28 / lv 2 are MEASURED (T11 memory table, 16 soldiers
// identical; T14-WAVE-SCHEDULE.md §2.3, T14-REDSWORD-VALUES.md §2.1)
// -- the old 25 / lv 5 were placeholders. Combat AP/DP/HIT/EV are
// now MEASURED too (see above); the old "no confirmed AP/DP
// mapping" caveat is closed by the direct +0x48/+0x4a/+0x4c/+0x4e
// read (T17-COMBAT-STATS.md §1).
const BattleUnit kOpeningBattleUnits[] = {
    // --- friendlies (array order = hero first: Battle treats
    // index 0 as the hero for the MenuA/status rule) ---
    {7, 14, 1, 42, 42, 0, 1, false, false, {0x024, 0x025}, 42, 0, 0, 16, 12, 97, 2, 4, 5, 0, 1, 1, 0, 0, 1, false, true, 0xce, 1, 0, 0, 0, 1, 2, true},    // hero 索爾, icon 1, HUD 042
    //   Combat AP/DP/HIT/EV MEASURED (turn-1 dump +0x48/+0x4a/+0x4c/
    //   +0x4e = 16/12/97/2; T17-COMBAT-STATS.md). The status-window
    //   AP:012 is baked picker-screen art, not this field.
    //   Mage (10,15), icon 109, cls 9, name 0x035/0x036 -- the
    //   friendly mage (X3 u1, same character). MEASURED: HP 28/28,
    //   MP 8/8, lv 1, AP 11 DP 7 HIT 86 EV 1, MV 4, cat 5
    //   (T18-INVESTIGATION.md §2/§3/§6). Weapon 52 (0x34, range 1),
    //   spells {0} (set in loadOpeningBattle), critIdx/mvrec 5.
    {10, 15, 109, 28, 28, 8, 1, false, false, {0x035, 0x036}, 28, 8, 9, 11, 7, 86, 1, 4, 5, 52, 1, 1, 0, 0, 5, true, true, 0xce, 1, 0, 0, 0, 5, 2, true},  // mage, icon 109 (dark-blue hair + red headband; NOT red-haired -- T12 measurement note)
    {8, 16, 49, 48, 48, 0, 1, false, false, {0, 0}, 48, 0, 4, 26, 6, 92, 2, 7, 3, 20, 1, 2, 0, 0, 3, false, true, 0xee, 1, 0, 0, 0, 3, 2, true},         // friend, icon 49 (cls 4, ~ u2 L)
    //   Combat AP/DP/HIT/EV + maxHP MEASURED (turn-1 dump: HP 48/48,
    //   +0x48/+0x4a/+0x4c/+0x4e = 26/6/92/2; T17-COMBAT-STATS.md).
    //   The old maxHP 35 was the T14 placeholder fd2 deferred to a
    //   later numeric task; this measurement closes it.
    {11, 17, 361, 50, 50, 0, 1, false, false, {0, 0}, 50, 0, 30, 22, 14, 92, 2, 4, 5, 72, 1, 1, 0, 0, 25, false, true, 0x10, 6, 0, 0, 0, 25, 2, true},        // white-blue reinforcement, icon 361 (cls 30, ~ u3)
    //   HP 50 VERIFIED (original status window, t5 probe: LV 01 HP 050);
    //   combat AP/DP/HIT/EV MEASURED (turn-1 dump: 22/14/92/2).
    // --- enemies (8 soldiers, all identical stats) ---
    //   Soldier combat AP/DP/HIT/EV MEASURED (turn-1 dump: 24/4/97/2;
    //   T17-COMBAT-STATS.md). The old 12/5/90/5 were placeholders
    //   built on the +0x37=14 base -- the real combat AP is 24, which
    //   is why the runC DEFEAT fixture (1-HP party) now works: a
    //   soldier one-shots a 1-HP unit instead of dealing 0 damage.
    //   The 4 NORTH soldiers act from T1 (T18 §2); the (4,23) row
    //   is disappeared (not drawn/acting/targetable/counted).
    //   Index 4 is the soldier template for the s3/wave spawns
    //   (all 8 rows share the stats; the template only copies them).
    {1, 4, 1153, 28, 28, 0, 2, true, false, {0, 0}, 28, 0, 96, 24, 4, 97, 2, 4, 5, 1, 1, 1, 0, 0, 7, false, false, 0, 1, 0, 0, 0, 7, 0, true},  // north soldier, icon 1153 (X3 cls-96 soldier sprite)
    {2, 2, 1153, 28, 28, 0, 2, true, false, {0, 0}, 28, 0, 96, 24, 4, 97, 2, 4, 5, 1, 1, 1, 0, 0, 7, false, false, 0, 1, 0, 0, 0, 7, 0, true},  // north soldier
    {4, 2, 1153, 28, 28, 0, 2, true, false, {0, 0}, 28, 0, 96, 24, 4, 97, 2, 4, 5, 1, 1, 1, 0, 0, 7, false, false, 0, 1, 0, 0, 0, 7, 0, true},  // north soldier
    {6, 1, 1153, 28, 28, 0, 2, true, false, {0, 0}, 28, 0, 96, 24, 4, 97, 2, 4, 5, 1, 1, 1, 0, 0, 7, false, false, 0, 1, 0, 0, 0, 7, 0, true},  // north soldier
    {3, 18, 1153, 28, 28, 0, 2, true, false, {0, 0}, 28, 0, 96, 24, 4, 97, 2, 4, 5, 1, 1, 1, 0, 0, 7, false, false, 0, 1, 0, 0, 0, 7, 0, true},  // south soldier (s3 trigger: saveIdx 8)
    {4, 23, 1153, 28, 28, 0, 2, true, false, {0, 0}, 28, 0, 96, 24, 4, 97, 2, 4, 5, 1, 1, 1, 0, 0, 7, false, false, 0, 1, 0, 0, 0, 7, 0, true, true},  // DISAPPEARED soldier (saveIdx 9): in the table, not on the map
    {2, 18, 1153, 28, 28, 0, 2, true, false, {0, 0}, 28, 0, 96, 24, 4, 97, 2, 4, 5, 1, 1, 1, 0, 0, 7, false, false, 0, 1, 0, 0, 0, 7, 0, true},  // south soldier (s3 trigger: saveIdx 10)
    {5, 19, 1153, 28, 28, 0, 2, true, false, {0, 0}, 28, 0, 96, 24, 4, 97, 2, 4, 5, 1, 1, 1, 0, 0, 7, false, false, 0, 1, 0, 0, 0, 7, 0, true},  // south soldier (s3 trigger: saveIdx 11)
};

// Opening-battle march formation (T5): VERIFIED against the original.
// t5_probe_march3.py drove the original through MenuA -> Left -> Return
// (confirm) -> Return (YES) and captured the frame 0.6 s after the
// confirming Return (t5-probe4/m3-post-01.png): all 7 VISIBLE units
// are on their deployment tiles -- hero (7,14) icon 1, friend
// (8,16) icon 49, mage (10,15) icon 109, white-blue (11,17)
// icon 361, soldiers (2,18)/(3,18)/(5,19) icon 1152, all
// template-matched at full score. (The 4 north soldiers are
// off-screen at the march and the (4,23) soldier is disappeared;
// the table is 12 units, task 18.)
// So the opening march redeploys the friendlies onto the tiles they
// already occupy (a no-op for positions); the camera stays (0,312).
// (Later frames, >=0.9 s, show the hero/leader leaving those tiles --
// the enemy phase starting -- which is the F7 turn flow, not the
// march itself. (The "leader" in the original T5 note is the mage.)
const int kOpeningMarchPos[][2] = {
    {7, 14},   // hero
    {8, 16},   // friend
    {11, 17},  // white-blue
};

// March redeployment (verified fixed formation, S coordinates -- the old
// table was F coordinates, i.e. one row too high; see F7-IMPLEMENT-PLAN
// §1/§2.3). Only the 7 southern friendlies redeploy (indices 0-6 of
// kInitialUnits, SAVE ORDER); the northern enemies stay in place
// (unverified whether a march moves them -- doMarch() only touches
// indices 0-6).
// S rows: row 14: u1 (10,14), u5 (11,14); row 15: u0 hero (10,15),
// u2 (9,15), u4 (11,15); row 16: u3 (10,16), u6 (9,16).
const int kMarchPos[][2] = {
    {10, 15},  // u0 hero
    {10, 14},  // u1
    {9, 15},   // u2
    {10, 16},  // u3
    {11, 15},  // u4
    {11, 14},  // u5
    {9, 16},   // u6
};

// Verified move-range sets (highlighted tiles). Pairs are (y, x),
// S coordinates. Hero post-march set: the old table was F-numbered
// (F7-ANALYSIS §7.2, hero (10,14) F); converted to S (+1 row) to match
// the hero's post-march S tile (10,15). Enemy set (u1) was re-measured
// in S coordinates (F7-IMPLEMENT-PLAN §5.1, 17 tiles, rows 13-17) and
// is unchanged.
// Hero post-march, at (10,15) S, camera (96,216):
const std::pair<int, int> kHeroMarchRange[] = {
    {13, 9}, {13, 10}, {13, 11},
    {14, 8}, {14, 9}, {14, 10}, {14, 11}, {14, 12},
    {15, 7}, {15, 8}, {15, 9}, {15, 12},
    {16, 4}, {16, 5}, {16, 6}, {16, 7}, {16, 8}, {16, 10}, {16, 12},
    {16, 13},
    {17, 4}, {17, 5}, {17, 6}, {17, 7}, {17, 8}, {17, 11},
};
// u1 (friendly mage, cls 9) at (10,17) S, camera (96,264):
// The tiles (10,16) (hero u0), (9,17) (u2) and (11,17) (u4) show
// UN-highlighted grass in the original (measured 0 remapped pixels
// in their visible grass), so they are NOT in the range, even though
// an earlier tile-by-tile comparison (confounded by the sprites)
// listed them. The other occupied tiles DO show remapped grass and
// stay (see F7-IMPLEMENT-PLAN §5.1: 17 tiles, rows 13-17 S).
const std::pair<int, int> kEnemyCRange[] = {
    {13, 10},
    {14, 9}, {14, 10}, {14, 11},
    {15, 8}, {15, 9}, {15, 10}, {15, 11}, {15, 12},
    {16, 7}, {16, 8}, {16, 9}, {16, 11},
    {17, 6}, {17, 7}, {17, 8}, {17, 10},
};

// Move-range highlight remap cycle (T17, measured from the original:
// t17-blob-cycle, 81 frames, 15.1 s; see
// verification/opening-script/e1-s3-s11/T17-BLOB-CYCLE.md).
// The original does NOT palette-cycle the blob: the map renderer
// (0x11eee) draws flag tiles with a 256-byte remap table (0x4e016),
// and the frame counter _DAT_00003c1f (0-19, +1 every 3 DOS ticks,
// ~165 ms/step) selects one of 11 remap tables through a 20-step
// cycle. State 0 is the old static kHighlightRemap, exact.
// Indices absent from kBlobCycleIndices map to themselves.
// Table 7 is near-identity (the blob nearly "switches off").
// The cycle order (20 steps): 0,1,2,3,4,5,6,7,6,5,4,3,8,2,1,0,9,10,9,0
static const int kBlobCycle[20] = {0,1,2,3,4,5,6,7,6,5,4,3,8,2,1,0,9,10,9,0};
// 78 palette indices with measured mappings (others map to themselves).
static const int kBlobCycleIndices[] = {34,35,36,37,48,51,52,53,54,55,56,58,60,62,63,68,69,70,71,72,73,75,76,77,80,82,84,85,86,88,89,90,91,92,93,94,96,99,100,101,102,107,108,109,111,112,113,114,115,116,117,118,119,136,137,138,139,140,141,142,143,160,161,162,163,164,165,166,167,185,187,189,190,196,197,198,233,248};
static const int kBlobRemap0[] = {34,35,36,37,249,49,122,50,51,51,51,112,113,62,54,123,124,160,126,72,73,75,76,77,197,198,44,44,44,97,97,98,98,88,88,88,190,24,97,25,26,24,24,25,27,49,50,51,51,52,52,53,108,124,124,106,107,107,107,108,108,121,122,123,124,125,107,19,20,185,186,188,189,195,195,196,233,248};
static const int kBlobRemap1[] = {34,35,36,37,120,49,123,50,51,52,112,113,114,62,55,123,160,161,126,72,73,75,76,77,197,198,44,44,45,97,98,98,88,88,88,89,190,24,97,98,99,24,25,26,108,49,50,51,51,52,53,53,109,124,125,125,107,127,108,108,108,122,122,123,124,125,107,136,20,185,186,188,189,195,196,196,233,248};
static const int kBlobRemap2[] = {34,35,36,37,120,122,50,51,51,52,112,113,114,62,55,160,161,162,127,72,73,75,76,77,198,199,44,45,45,97,98,88,88,88,89,89,190,97,98,98,99,105,25,26,108,50,51,51,52,53,53,54,54,161,125,126,127,108,108,109,109,122,123,124,160,162,136,136,137,185,187,188,189,195,196,197,233,248};
static const int kBlobRemap3[] = {34,35,36,37,120,123,51,51,52,53,46,56,115,62,117,67,162,162,136,72,73,75,76,77,198,80,83,45,46,98,88,88,89,89,90,91,191,25,98,99,100,106,26,27,29,50,51,52,53,114,54,55,110,162,162,136,136,137,109,109,110,123,123,160,162,162,136,137,165,185,187,188,189,195,196,197,233,248};
static const int kBlobRemap4[] = {34,35,36,37,120,50,51,52,53,53,46,56,58,62,117,67,162,162,137,72,73,75,76,77,199,80,83,84,46,98,88,88,89,90,91,91,191,98,99,99,100,106,107,108,29,51,112,52,53,54,55,55,110,162,162,136,137,137,139,110,110,123,124,161,162,136,137,138,165,185,187,189,189,195,196,197,233,248};
static const int kBlobRemap5[] = {34,35,36,37,48,50,51,52,53,54,47,57,59,62,118,67,162,163,137,72,73,75,76,77,199,82,83,84,85,98,88,89,90,90,91,92,191,98,99,100,101,106,107,108,30,51,52,113,114,54,55,116,117,162,136,137,137,138,139,140,141,123,160,161,162,136,164,165,166,185,187,189,190,196,197,198,233,248};
static const int kBlobRemap6[] = {34,35,36,37,48,51,112,52,53,54,56,57,59,62,62,68,69,163,138,72,73,75,76,77,80,82,84,84,85,88,88,89,90,91,92,93,96,98,99,100,101,106,27,108,110,51,52,53,114,55,116,117,118,136,136,137,138,139,140,141,141,124,160,161,162,137,138,165,166,185,187,189,190,196,197,198,233,248};
static const int kBlobRemap7[] = {34,35,36,37,48,51,52,53,54,55,56,58,60,62,63,68,69,70,71,72,73,75,76,77,80,82,84,85,86,88,89,90,91,91,93,93,96,99,100,101,102,107,108,109,111,112,113,114,115,116,117,118,119,136,137,138,139,140,141,142,142,124,161,162,163,164,165,166,167,185,187,189,190,196,197,198,233,248};
static const int kBlobRemap8[] = {34,35,36,62,120,122,50,51,52,53,46,113,115,62,55,160,161,162,136,72,73,75,76,254,198,80,45,45,46,97,98,88,88,89,89,90,191,25,98,99,99,105,106,107,28,50,51,112,52,53,54,54,55,161,162,162,127,108,109,109,109,122,123,124,161,162,136,137,138,185,187,188,189,195,196,197,233,248};
static const int kBlobRemap9[] = {34,35,36,37,249,121,49,123,51,51,50,112,113,62,108,122,124,124,125,72,73,75,76,77,197,43,44,44,44,96,97,97,98,98,88,88,250,96,24,25,98,104,24,25,107,49,122,50,51,51,52,52,108,123,124,124,106,107,107,107,107,121,122,122,123,124,106,107,19,185,186,188,249,194,195,196,233,248};
static const int kBlobRemap10[] = {34,35,36,37,249,48,49,122,50,25,50,112,112,62,53,122,123,124,125,72,73,75,76,77,197,43,43,44,44,96,97,97,98,98,98,99,189,96,24,97,25,104,24,24,26,49,49,50,50,51,51,52,107,123,123,124,106,106,107,107,107,121,121,122,123,124,106,19,19,185,186,187,188,194,195,196,233,248};
static const int* kBlobRemapTables[11] = {kBlobRemap0, kBlobRemap1,
    kBlobRemap2, kBlobRemap3, kBlobRemap4, kBlobRemap5, kBlobRemap6,
    kBlobRemap7, kBlobRemap8, kBlobRemap9, kBlobRemap10};

int highlightRemap(int src, int table) {
    if (table < 0 || table > 10) table = 0;
    for (std::size_t i = 0;
         i < sizeof(kBlobCycleIndices) / sizeof(kBlobCycleIndices[0]);
         ++i)
        if (kBlobCycleIndices[i] == src)
            return kBlobRemapTables[table][i];
    return src;  // unchanged
}

// Confirm-dialog texts (FDTXT glyph indices, verified character-
// identical against the original frames, distance 0).
const std::uint16_t kTextMarch[] = {0x167, 0x168, 0x14e, 0x117,
                                    0x169, 0x152, 0x0b4};  // 決定要行軍嗎？
const std::uint16_t kTextEnd[] = {0x14e, 0x16d, 0x092, 0x16e, 0x136,
                                  0x126, 0x16f, 0x117, 0x170, 0x152,
                                  0x0b4};  // 要結束本回合的行動嗎？
const std::uint16_t kTextWar[] = {0x14e, 0x15c, 0x15d, 0x069,
                                  0x151, 0x152, 0x0b4};  // 要看該戰況嗎？
const std::uint16_t kTextLeave[] = {0x14e, 0x161, 0x162, 0x069,
                                    0x163, 0x152, 0x0b4};  // 要離開戰場嗎？
const std::uint16_t kTextRecord[] = {0x14e, 0x150, 0x151, 0x152,
                                     0x0b4};  // 要記錄戰況嗎？ (see note)

// War-report main-box values (FDTXT 16x16 glyph indices, verified
// 0-diff against the original frame):
//   敵全滅: 敵 0x185, 全 0x16a, 滅 0x222 (y 61, x 80/96/112)
//   索爾死亡: 索 0x024, 爾 0x025, 死 0x204, 亡 0x205
//     (y 116, x 80/96/112/128)
// The headers "·勝利條件·" / "·失敗條件·" are static art
// (battle_war.inc) because their 3-shade blue gradient does not
// align to the 16x16 font table by direct cell matching.

// --- F7 combat data (2026-12-03) ----------------------------------

// FUN_0002f7b6 crit table: crit chance (%) = table[byte0x20 - 1].
// FD2.EXE obj2+0x24a8, file offset 0x774bc (24 entries; see
// F7-UNBLOCK-2-STATIC.md §3 / decompile-menu4-2026-12-03.txt).
// E.g. L (byte0x20=3) -> 3%, hero (1) -> 5%, soldiers (7) -> 0%.
const int kCritTable[24] = {5, 3, 3, 5, 3, 3, 0, 18, 5, 3, 3, 12,
                            3, 3, 12, 10, 6, 3, 3, 7, 3, 3, 30, 18};

// Move-record cost tables (FD2.EXE file offset 0x7a65a,
// 20 bytes/record, indexed by movement category; see
// F7-STATIC-2-2026-12-03.md §2.2). Only the first 6 categories
// exist in the terrain table, so only 6 entries are verified;
// the rest are 1 (unused). idx 0 is the all-1 table used by the
// 14818 attack-range flood AND (UNVERIFIED, fitted to the X3
// vanguard observation) by enemy-phase movement -- see
// F7-IMPLEMENT-2026-12-03.md §6.
const int kMoveRec0[6] = {1, 1, 1, 1, 1, 1};
const int kMoveRec3[6] = {1, 20, 2, 3, 3, 20};  // u2 (L); also idx 11
const int kMoveRec5[6] = {1, 20, 1, 2, 2, 20};  // standard
const int kMoveRec15[6] = {1, 1, 1, 1, 1, 20};  // idx 15 and 19

// Spell records (FD2.EXE obj3:0x19fd, file offset 0x7aa11,
// 7 bytes/record: +0 u16 power, +2 hit%, +3 flood budget,
// +4 range, +5 MP, +6 faction). Read out of the EXE
// 2026-12-03 (all 40 records; 0 and 13 asserted by
// analysis/enemyai-sim-2026-12-03.py). Faction 0 = attack
// spells (targets fac != 0), 1 = heal spells (fac == 0).
struct SpellRec {
    int power, hit, budget, range, mp, faction;
};
const SpellRec kSpellRecs[40] = {
    {50, 90, 5, 0, 2, 0},    // 0
    {120, 90, 5, 0, 6, 0},   // 1
    {250, 90, 5, 1, 20, 0},  // 2
    {500, 85, 5, 1, 42, 0},  // 3
    {40, 85, 4, 1, 4, 0},    // 4
    {100, 80, 4, 1, 15, 0},  // 5
    {220, 80, 4, 2, 30, 0},  // 6
    {450, 80, 4, 2, 60, 0},  // 7
    {440, 100, 8, 0, 24, 0}, // 8
    {999, 50, 3, 0, 30, 0},  // 9
    {80, 95, 0, 5, 18, 0},   // 10
    {160, 90, 0, 7, 45, 0},  // 11
    {340, 90, 0, 9, 80, 0},  // 12
    {70, 0, 4, 0, 3, 1},     // 13 (mage A heal)
    {140, 0, 4, 1, 10, 1},   // 14
    {260, 0, 5, 2, 20, 1},   // 15
    {500, 0, 5, 3, 40, 1},   // 16
    {0, 0, 4, 2, 5, 1},      // 17
    {0, 0, 4, 2, 5, 1},      // 18
    {0, 0, 4, 2, 8, 1},      // 19
    {0, 0, 4, 2, 5, 1},      // 20
    {0, 0, 4, 2, 5, 1},      // 21
    {0, 0, 4, 2, 8, 0},      // 22
    {0, 0, 3, 0, 20, 3},     // 23
    {0, 0, 5, 1, 22, 0},     // 24
    {0, 0, 3, 1, 24, 1},     // 25
    {10, 50, 4, 2, 8, 0},    // 26
    {10, 50, 4, 2, 10, 0},   // 27
    {0, 0, 1, 0, 22, 0},     // 28
    {0, 0, 0, 2, 26, 0},     // 29
    {0, 0, 20, 0, 24, 0},    // 30
    {0, 0, 0, 2, 26, 0},     // 31
    {800, 90, 5, 3, 76, 0},  // 32
    {0, 0, 5, 3, 52, 1},     // 33
    {0, 0, 5, 3, 28, 1},     // 34
    {0, 0, 4, 2, 36, 0},     // 35
    {513, 18, 0, 0, 5, 2},   // 36
    {1025, 30, 1, 3, 20, 0}, // 37
    {2048, 2, 1, 7, 30, 1},  // 38
    {4098, 0, 0, 5, 2, 1},   // 39
};

// Spell-damage factor table (FD2.EXE obj2:0x1f96, file offset
// 0x76faa, 28 i32; 1c75e indexes it by the TARGET's moveRec,
// off by one: factor = table[moveRec-1]. L moveRec 3 ->
// table[2] = 10, so spell 0 nominal = (50*10)/10 = 50.
const int kSpellFactor[28] = {10, 10, 10, 10, 7, 7, 10, 10, 10, 10,
                              9,  10, 5,  5,  8, 10, 6, 8,  10, 9,
                              5,  5,  10, 8,  8, 4,  10, 7};

}  // namespace

#include "battle_p2.inc"

#include "battle_item.inc"

#include "battle_picker.inc"

// Item name glyphs (16x16 font table indices, 0-diff template
// matched against the original picker frame itemsub-use.png):
//   short sword {0x0b6, 0x0b0}, leather armour {0x11b, 0x06b},
//   herb {0x134, 0x135}. Name glyphs are drawn at x=42/58,
//   y=rowTop+2, main 172 when the row is selected, 205 when not,
//   shadow 76.
static const std::uint16_t kItemNameGlyphs[3][2] = {
    {0x0b6, 0x0b0}, {0x11b, 0x06b}, {0x134, 0x135},
};

// p2 icon boxes (battle_p2.inc): kArtGlyph_p2_top_enabled,
// kArtGlyph_p2_top_enabled_sel, kArtGlyph_p2_top_disabled,
// kArtGlyph_p2_left, kArtGlyph_p2_right, kArtGlyph_p2_bottom.
// (bottom_sel == bottom: 0 px diff -- see the .inc header.)

// CombatRng::next and calcDamage are declared in battle.h
// (global scope); their definitions live at global scope too.
std::uint16_t CombatRng::next() {
    // FUN_0004ebe3: state = ROL16(state - 0x6fec, 3); return state.
    std::uint16_t v = static_cast<std::uint16_t>(state_ - 0x6fec);
    v = static_cast<std::uint16_t>((v << 3) | (v >> 13));
    state_ = v;
    return v;
}

DamageResult calcDamage(const BattleUnit& attacker,
                        const BattleUnit& defender, int attTerrainCat,
                        int defTerrainCat, CombatRng& rng) {
    // FUN_0002f7b6 (decompiled; UNVERIFIED -- no measured damage
    // value exists yet). Terrain adjustment applies only when
    // FUN_0001f183(unit) == 0, which is true for all live units
    // (see decompile-menu4-2026-12-03.txt).
    DamageResult r;
    int attPct = (attTerrainCat >= 0 && attTerrainCat < 6)
                     ? kTerrainAttPct[attTerrainCat]
                     : 0;
    int defPct = (defTerrainCat >= 0 && defTerrainCat < 6)
                     ? kTerrainDefPct[defTerrainCat]
                     : 0;
    int ap = attacker.ap + attacker.ap * attPct / 100;
    int dp = defender.dp + defender.dp * defPct / 100;
    r.adjAp = ap;
    r.adjDp = dp;
    // Crit chance: table[byte0x20 - 1]; weapon type 4 adds its
    // param. (Weapon type is the equipped weapon's byte 0x09.)
    int critChance = 0;
    if (attacker.critIdx >= 1 && attacker.critIdx <= 24)
        critChance = kCritTable[attacker.critIdx - 1];
    if (attacker.weaponType == 4) critChance += attacker.weaponParam;
    r.critChance = critChance;
    // Weapon type 2 (status): rolled BEFORE the hit roll.
    if (attacker.weaponType == 2 &&
        rng.next() % 100 < static_cast<unsigned>(attacker.weaponParam)) {
        (void)(rng.next() % 4 + 2);  // target byte 0x25 (status turns)
        r.statusEffect = true;
    }
    // Weapon type 3 (special): only sets the flag.
    if (attacker.weaponType == 3) r.special = true;
    // Hit: rng()%100 < HIT - EV.
    if (rng.next() % 100 >=
        static_cast<unsigned>(attacker.hit - defender.ev))
        return r;  // miss: damage 0
    r.hit = true;
    // Crit: rng()%100 < critChance halves the defender's DP.
    if (rng.next() % 100 < static_cast<unsigned>(critChance)) {
        r.crit = true;
        dp /= 2;
        r.adjDp = dp;
    }
    int dmg = (ap - dp) * 9 / 10;
    if (dmg < 0) dmg = 0;
    int spread = dmg / 9;
    if (spread != 0) dmg += rng.next() % spread;
    r.damage = dmg;
    r.targetHpAfter = defender.hp - dmg;
    if (r.targetHpAfter < 0) r.targetHpAfter = 0;
    return r;
}

namespace {

// Move-range highlight blob: for each highlighted tile, remap the
// tile's pixels over the FULL 24x24 tile (rows 0-23); the 4 corner
// pixels are unchanged. (Corrected: an earlier version remapped
// only rows 4-23, following a 476-pixel single-tile measurement,
// but the enemy-C frame shows rows 0-3 remapped too -- e.g. tile
// (10,13) rows 0-3 carry the remapped values 123/107/124, not the
// pure-map 68/140/137. The 476 figure must have come from a tile
// whose top rows were sprite-covered or already remapped.)
// The blob is drawn UNDER the sprites/HUD, so it is applied to
// the already-rendered frame (which contains the sprites); sprite
// pixels on highlighted tiles are therefore also remapped,
// matching the original's under-sprite blob only where no sprite
// covers the tile. (Occupied tiles are excluded from the
// verified sets.)
void renderRangeBlob(Framebuffer& fb, const MapView& view,
                     const std::vector<std::pair<int, int>>& tiles,
                     int table) {
    int camX = view.cameraX(), camY = view.cameraY();
    for (const auto& t : tiles) {
        int tx = t.second, ty = t.first;
        int sx0 = MapView::kOriginX + (tx - camX / 24) * 24;
        int sy0 = MapView::kOriginY + (ty - camY / 24) * 24;
        for (int dy = 0; dy < 24; ++dy) {
            for (int dx = 0; dx < 24; ++dx) {
                // T17: the original remaps the FULL 24x24 tile
                // (576/576 px differ per blob tile vs the no-blob
                // frame); the old 4-corner skip left 572/576 and
                // was a port invention, not the original's
                // rounded-corner shape.
                int sx = sx0 + dx, sy = sy0 + dy;
                if (sx < 0 || sx >= Framebuffer::kWidth || sy < 0 ||
                    sy >= Framebuffer::kHeight)
                    continue;
                std::uint8_t& px =
                    fb.data()[static_cast<std::size_t>(sy) *
                                  Framebuffer::kWidth +
                              sx];
                px = static_cast<std::uint8_t>(highlightRemap(px, table));
            }
        }
    }
}

}  // namespace

// T17: current blob remap table id from the free-running step.
int Battle::blobTable() const {
    if (blobStep_ < 0 || blobStep_ >= 20) return 0;
    return kBlobCycle[blobStep_];
}

Battle::Battle(MapView& view, const FontTable& font, const IconSet* icons)
    : view_(view), font_(font), icons_(icons) {
    for (const auto& u : kInitialUnits) units_.push_back(u);
    // Save-decrypted per-unit AI fields (FD2.SAV unit records,
    // 0x50 bytes at file 0x12a3 + idx*0x50; verified 2026-12-03
    // via analysis/enemyai-sim-2026-12-03.py load_units()).
    // saveIdx is the stable save-order identity (units_ shifts
    // when combat erases a dead unit). mvrec is save byte 0x20
    // (the move-record index; the movement-cost tables for
    // idx 2/4/5/6/7 agree on categories 0..5, so moveIdx in
    // kInitialUnits stays 5 for those units, while mvrec keeps
    // the true byte for the spell-factor index and 1f183).
    // aiByte is save byte 0x34; b1f is save byte 0x1f; b25/b26/
    // b27 are 0 for all 24 live units in chapter 3.
    for (std::size_t i = 0; i < units_.size(); ++i) {
        units_[i].saveIdx = static_cast<int>(i);
        units_[i].mvrec = units_[i].moveIdx;
    }
    units_[0].aiByte = 0xce; units_[0].mvrec = 1;
    units_[1].aiByte = 0xce; units_[1].spells = {0};
    units_[2].aiByte = 0xee; units_[2].mvrec = 3;
    units_[3].aiByte = 0x10; units_[3].b1f = 6; units_[3].mvrec = 25;
    units_[4].mvrec = 2;
    units_[5].mvrec = 4;
    units_[6].aiByte = 0xf3; units_[6].mvrec = 1;
    for (int i = 7; i <= 19; ++i) units_[static_cast<std::size_t>(i)].mvrec = 7;
    units_[20].mvrec = 6; units_[20].spells = {13};
    units_[21].mvrec = 6; units_[21].spells = {13};
    units_[22].mvrec = 5; units_[22].spells = {0};
    units_[23].mvrec = 5; units_[23].spells = {0};
    for (const auto& u : units_)
        mapUnits_.push_back(
            MapUnit{u.x, u.y, u.iconBase, u.number, u.acted});
    rebuildSprites();
}

// fd2-4 task 12: the sprite list the view draws is the unit mirror
// plus the story NPCs. Re-install it after every change to either
// list (the view only stores the pointer + count).
// fd2-4 task 18: disappeared units (the (4,23) soldier) are in
// units_/mapUnits_ (indices must stay aligned for syncMapUnits)
// but are NOT drawn: skip them here, mirroring the original
// (its overview/map filters drop unit[5]&1 units).
void Battle::rebuildSprites() {
    allSprites_.clear();
    for (std::size_t i = 0; i < mapUnits_.size(); ++i) {
        if (i < units_.size() && units_[i].disappeared) continue;
        allSprites_.push_back(mapUnits_[i]);
    }
    for (const auto& n : npcUnits_) allSprites_.push_back(n);
    if (icons_)
        view_.setSprites(icons_, allSprites_.data(), allSprites_.size());
}

// fd2-4 task 12 (revised task 18): the 3 original SOUTHERN
// soldiers are saveIdx 8/10/11 in the 12-unit opening table
// ((3,18)/(2,18)/(5,19); setUnits assigns saveIdx in array order;
// dead units are erased, survivors keep theirs). The 4 north
// soldiers (saveIdx 4-7) are out of reach by T3 and the (4,23)
// soldier (saveIdx 9) is disappeared, so neither counts toward
// the s3 trigger -- the original fires s3 at T3 on the 3 southern
// soldiers' deaths (T18-INVESTIGATION.md §4).
bool Battle::originalSoldiersDead() const {
    for (const auto& u : units_)
        if (u.saveIdx == 8 || u.saveIdx == 10 || u.saveIdx == 11)
            return false;
    return true;
}

const BattleUnit* Battle::selectedUnit() const {
    if (selectedUnit_ < 0 ||
        selectedUnit_ >= static_cast<int>(units_.size()))
        return nullptr;
    return &units_[static_cast<std::size_t>(selectedUnit_)];
}

// T5: replace the unit table (opening battle). The constructor loads
// the X3 map-3 table; this swaps in the caller's records and resets
// the battle state. saveIdx is reassigned in array order (the stable
// identity the enemy AI uses); mvrec keeps the record's own value
// (the constructor's per-unit overrides apply only to the X3 table).
void Battle::setUnits(const std::vector<BattleUnit>& units) {
    units_ = units;
    for (std::size_t i = 0; i < units_.size(); ++i)
        units_[i].saveIdx = static_cast<int>(i);
    mapUnits_.clear();
    for (const auto& u : units_)
        mapUnits_.push_back(
            MapUnit{u.x, u.y, u.iconBase, u.number, u.acted});
    rebuildSprites();
    state_ = BattleState::Map;
    turn_ = 1;
    selectedUnit_ = -1;
    statusUnit_ = -1;
    statusRange_.clear();
    p1Unit_ = -1;
    p2Unit_ = -1;
    hasLastCombat_ = false;
    result_ = BattleResult::InProgress;
    checkBattleEnd();
}

// T5: load the opening battle (first battle, map 00). Applies the
// 12-unit table, the (0,312) cut-in camera, the hero tile (7,14),
// the placeholder march formation (deployment tiles, post-march
// camera (0,312)), and the hero status route. The HUD starts hidden
// (setHudVisible(false)); the caller shows it after the ~2 s
// cut-in delay.
void Battle::loadOpeningBattle() {
    std::vector<BattleUnit> units(
        kOpeningBattleUnits,
        kOpeningBattleUnits +
            sizeof(kOpeningBattleUnits) / sizeof(kOpeningBattleUnits[0]));
    // T17-fix (audit NC 5): the hero's carried items (verified from
    // the original's full status screen, itemsub-use.png): short
    // sword (weapon, +AP 010, equipped), leather armour (+DP 008,
    // equipped), herb (id 192, +HP 040, usable). Item ids for the
    // sword/armour are not in the item-class table (they are
    // equipment, not consumables); use placeholder ids 0/1 here and
    // match by the equipped flag + bonus, not by id.
    units[0].items = {{0, true}, {1, true}, {192, false}};
    // fd2-4 task 18: the (10,15) mage's spell (same character as
    // the X3 u1 friendly mage: spells {0}); its hasSpells is set
    // in the table row.
    units[1].spells = {0};
    setUnits(units);
    std::vector<std::pair<int, int>> march;
    for (std::size_t i = 0;
         i < sizeof(kOpeningMarchPos) / sizeof(kOpeningMarchPos[0]); ++i)
        march.emplace_back(kOpeningMarchPos[i][0], kOpeningMarchPos[i][1]);
    setMarchFormation(march, 0, 312);
    setInitialCamera(0, 312);
    setHeroTile(7, 14);
    setHeroOpensMenuA(false);
    setHudVisible(false);
    // R2: after a march the original auto-enters the enemy phase
    // ~5.4 s later (ENEMY PHASE banner; audit precise re-measurement
    // 5.4 s, superseding the T5 first-round coarse 10 s upper bound).
    // The main loop drives the timer via noteTick/maybeAutoEnemyPhase;
    // X3 leaves it disabled.
    setMarchAutoPhaseDelayMs(5400);
    view_.setCamera(0, 312);
    view_.setCursor(7, 14);
    // fd2-4 task 12: arm the s3 story event (T3 END trigger).
    openingStoryEvents_ = true;
    s3EventFired_ = false;
    s3EventPending_ = false;
    // fd2-4 task 14: reset the wave schedule.
    seWaveSpawned_ = false;
    northWaveSpawned_ = false;
    finalWaveSpawned_ = false;
    turnStartFaction0_ = livingFaction0Count();
    // fd2-4 task 13: arm the s5/s6 story events (T4 attack trigger
    // for s5, s5-played trigger for s6).
    s3ReinforcementSaveIdx_.clear();
    s5EventFired_ = false;
    s5EventPending_ = false;
    s6EventArmed_ = false;
    s6EventFired_ = false;
    s6EventPending_ = false;
    // fd2-4 task 20: reset the s4 story event (T4, fixed schedule).
    s4EventFired_ = false;
    s4EventPending_ = false;
    enemyPhaseBannerShown_ = false;
    // fd2-4 task 15: reset the post-battle s7/s8/s9 state (armed
    // only by checkBattleEnd on Victory; s8 only after s7 plays).
    s7EventPending_ = false;
    s7Played_ = false;
    s8EventPending_ = false;
    s8Played_ = false;
    s9Played_ = false;
    sonJoined_ = false;
    postBattleDone_ = false;
}

// --- fd2-4 task 12: s3 reinforcement event --------------------------
// Spawns the T3 reinforcements after the s11+s3 dialogue: 4 new
// soldiers at the T4-start tiles the original shows
// ((6,10)/(6,11)/(7,11)/(8,11), battle 11/16/45 events.log) and the
// father/son as map NPC sprites ((11,12) FDICON 36 / (11,13) FDICON
// 12, T12-FATHER-SON-POS.md). New soldiers copy the original-soldier
// record (stats UNVERIFIED placeholders, as in kOpeningBattleUnits);
// acted=true so they skip the T3 enemy phase -- the original shows
// them unmoved at T4 start -- and aiEnemyPhase clears the flag, so
// they act from T4. NPCs are not battle units (no saveIdx, no combat,
// no victory counting); they render through the sprite mirror.
void Battle::spawnS3Reinforcements() {
    static const int kNewSoldierTiles[][2] = {{6, 10}, {6, 11}, {7, 11}, {8, 11}};
    // fd2-4 task 13: record the new soldiers' saveIdx values so the
    // s5 trigger can recognise an attack on any of them, wherever
    // they have moved to by T4.
    // fd2-4 task 18: saveIdx is max+1, not units_.size() -- the
    // (4,23) disappeared soldier keeps saveIdx 9 while dead units
    // are erased, so units_.size() would reuse a live unit's
    // saveIdx (same bug spawnWaveUnit already fixed for max+1).
    int nextSave = -1;
    for (const auto& u : units_) nextSave = std::max(nextSave, u.saveIdx);
    s3ReinforcementSaveIdx_.clear();
    for (const auto& t : kNewSoldierTiles) {
        BattleUnit s = kOpeningBattleUnits[4];
        s.x = t[0];
        s.y = t[1];
        s.acted = true;
        s.saveIdx = ++nextSave;
        s3ReinforcementSaveIdx_.push_back(s.saveIdx);
        units_.push_back(s);
        mapUnits_.push_back(
            MapUnit{s.x, s.y, s.iconBase, s.number, s.acted});
    }
    npcUnits_.push_back(MapUnit{11, 12, 36, -1, false});  // father
    npcUnits_.push_back(MapUnit{11, 13, 12, -1, false});  // son Haru
    rebuildSprites();
    std::printf("fd2x86: s3 reinforcements spawned: 4 soldiers "
                "(6,10)/(6,11)/(7,11)/(8,11) + NPC father (11,12) "
                "son (11,13); units=%zu\n",
                units_.size());
    // Unit dump for the acceptance check (positions must match the
    // original's T4-start events.log exactly).
    for (const auto& u : units_)
        std::printf("fd2x86: s3 spawn unit: saveIdx=%d enemy=%d "
                    "(%d,%d) hp=%d icon=%d acted=%d\n",
                    u.saveIdx, u.isEnemy ? 1 : 0, u.x, u.y, u.hp,
                    u.iconBase, u.acted ? 1 : 0);
}

// --- fd2-4 task 14: waves --------------------------------------------
// Spawns one wave unit at (x, y), skipping to a nearby free tile
// when the target is occupied (a wave must never stack on a live
// unit). Returns the new unit's saveIdx, or -1 when no free tile
// was found nearby. The acted flag comes from the template: the
// wave templates (kOpeningBattleUnits[4], acted=false) spawn
// un-acted, so they render in colour and act in their spawn enemy
// phase -- the original's SE wave spawns at (15,21)/(16,20)/
// (20,18)/(19,19) in T4 and is already at (13,19)/(14,18)/
// (16,18)/(17,18) by the T5 start (T20-INVESTIGATION.md §3),
// and it renders in colour in the s4 frame. Forcing acted=true
// here used to both skip the spawn-turn move and grey the sprite
// out (blitClippedGrey in MapView::renderOverlays), which is how
// the SE soldiers came out grey in the s4 frame (t20 map-region
// diagnosis). A caller that needs an acted spawn (the victory
// scenario's 1-HP soldier) sets acted=true on its template, and
// that is preserved. The unit joins the sprite mirror via
// rebuildSprites().
int Battle::spawnWaveUnit(const BattleUnit& tmpl, int x, int y) {
    static const int kOffsets[][2] = {{0, 0}, {1, 0}, {-1, 0}, {0, 1},
                                      {0, -1}, {1, 1}, {-1, -1}, {1, -1},
                                      {-1, 1}, {2, 0}, {-2, 0}, {0, 2},
                                      {0, -2}, {2, 1}, {-2, -1}};
    // saveIdx must stay unique among LIVING units: units_.size()
    // is wrong here -- dead units are erased (and the (4,23)
    // disappeared soldier keeps saveIdx 9), so a later spawn
    // would reuse a live unit's saveIdx and aiUnitIndexBySaveIdx
    // would find the wrong unit. Take max+1 instead.
    int nextSave = -1;
    for (const auto& u : units_) nextSave = std::max(nextSave, u.saveIdx);
    ++nextSave;
    for (const auto& o : kOffsets) {
        int tx = x + o[0], ty = y + o[1];
        if (tx < 0 || ty < 0) continue;
        bool occupied = false;
        for (const auto& u : units_)
            if (u.x == tx && u.y == ty) {
                occupied = true;
                break;
            }
        if (occupied) continue;
        BattleUnit s = tmpl;
        s.x = tx;
        s.y = ty;
        // acted comes from the template (see above): wave templates
        // are un-acted; the victory scenario passes acted=true.
        s.saveIdx = nextSave;
        units_.push_back(s);
        mapUnits_.push_back(
            MapUnit{s.x, s.y, s.iconBase, s.number, s.acted});
        return s.saveIdx;
    }
    std::printf("fd2x86: wave spawn: no free tile near (%d,%d), unit "
                "skipped\\n",
                x, y);
    return -1;
}

void Battle::spawnSEWave() {
    // Southeast wave, T4 enemy phase: 4 soldiers at the fixed tiles
    // the original shows at the T4 s4-dialogue freeze (T20-INVESTI-
    // GATION.md §3): (15,21)/(16,20)/(20,18)/(19,19). The task-14
    // tiles (13,19)/(14,18)/(16,18)/(17,18) were read at the T5
    // start -- after the T4 enemy phase moved them -- and are wrong
    // as spawn tiles. Same template as the original soldiers (HP 28
    // / lv 2, measured). Spawn order matches the original's unit
    // table order (i=14..17).
    static const int kTiles[][2] = {{15, 21}, {16, 20}, {20, 18}, {19, 19}};
    BattleUnit tmpl = kOpeningBattleUnits[4];
    int n = 0;
    for (const auto& t : kTiles)
        if (spawnWaveUnit(tmpl, t[0], t[1]) >= 0) ++n;
    seWaveSpawned_ = true;
    rebuildSprites();
    std::printf("fd2x86: SE wave spawned (T4 enemy phase): %d soldiers "
                "(15,21)/(16,20)/(20,18)/(19,19); units=%zu\\n",
                n, units_.size());
}

void Battle::moveCameraForS4() {
    // fd2-4 task 20: ev1 0x135dd(11,16) -- the camera moves to tile
    // (11,16) (pixels 264,384: the map's bottom-right corner) and
    // the cursor to (16,20) (T4 MEMDUMP, T20-INVESTIGATION.md §2/§5).
    // The dialogue backdrop hides the cursor ring (renderMapOnly
    // sets it invisible), so no ring shows in the s4 frames.
    view_.setCamera(11 * 24, 16 * 24);
    view_.setCursor(16, 20);
}

void Battle::spawnNorthWave() {
    // North wave, T6 enemy phase (T7 start): 4 soldiers at the
    // fixed tiles the original shows in battle 25/28/29 (identical
    // in all three; T14-WAVE-SCHEDULE.md §1.4).
    static const int kTiles[][2] = {{8, 8}, {8, 9}, {8, 10}, {9, 10}};
    BattleUnit tmpl = kOpeningBattleUnits[4];
    int n = 0;
    for (const auto& t : kTiles)
        if (spawnWaveUnit(tmpl, t[0], t[1]) >= 0) ++n;
    northWaveSpawned_ = true;
    rebuildSprites();
    std::printf("fd2x86: north wave spawned (T6 enemy phase): %d "
                "soldiers (8,8)/(8,9)/(8,10)/(9,10); units=%zu\\n",
                n, units_.size());
}

void Battle::spawnFinalWave() {
    // Final wave: the last wave of the schedule. Spawns in the enemy
    // phase of the first turn >= 7 that started with 0 living
    // faction-0 enemies (see maybeSpawnWaves). Composition follows
    // the T11 memory table (T14-WAVE-SCHEDULE.md §2.3): the dragon
    // (cls 97, lv 3, HP 72, faction 0 -- the only surviving enemy
    // in the original's T11 table) + 4 soldiers (cls 96) + the
    // A-group (cls 68, faction 1, does not count toward victory).
    // The A-group's exact count / spawn turn is UNPROVEN (A-lane
    // §5.4); 4 is used because the T11 table holds 4 A-group
    // records in total and no earlier wave is known to carry them.
    // Spawn tiles are the north-hut area (the original's final-wave
    // map frames); the dragon spawns at (10,13), his T11 position.
    // Icons follow the iconBase = cls*12+1 rule (battle.cpp:173,
    // verified for cls 0/4/30/96): A-group cls 68 -> 817, dragon
    // cls 97 -> 1165. Neither icon is directly measured; marked.
    BattleUnit dragon = kOpeningBattleUnits[4];
    dragon.iconBase = 97 * 12 + 1;  // 1165 (rule-derived, unmeasured)
    dragon.number = 72;
    dragon.hp = 72;
    dragon.maxHp = 72;
    dragon.level = 3;
    dragon.cls = 97;
    dragon.faction = 0;
    // AP/DP/MV stay the soldier template's placeholders (12/5/4):
    // the memory table's +0x37/+0x39/+0x3e words for the dragon are
    // 24/9/6, but their AP/DP/MV mapping is UNCONFIRMED (C-lane
    // §2.1) and must not be copied in as AP/DP. Recorded here for
    // the mapping work: dragon words 24/9/6, A-group words 10/4/2.
    BattleUnit aGroup = kOpeningBattleUnits[4];
    aGroup.iconBase = 68 * 12 + 1;  // 817 (rule-derived, unmeasured)
    aGroup.number = 36;
    aGroup.hp = 36;
    aGroup.maxHp = 36;
    aGroup.level = 2;
    aGroup.cls = 68;
    aGroup.faction = 1;
    BattleUnit soldier = kOpeningBattleUnits[4];
    int n = 0;
    if (spawnWaveUnit(dragon, 10, 13) >= 0) ++n;
    static const int kSoldierTiles[][2] = {{6, 10}, {6, 11}, {7, 11}, {8, 11}};
    for (const auto& t : kSoldierTiles)
        if (spawnWaveUnit(soldier, t[0], t[1]) >= 0) ++n;
    static const int kAGroupTiles[][2] = {{8, 8}, {8, 9}, {9, 10}, {9, 11}};
    for (const auto& t : kAGroupTiles)
        if (spawnWaveUnit(aGroup, t[0], t[1]) >= 0) ++n;
    finalWaveSpawned_ = true;
    rebuildSprites();
    std::printf("fd2x86: final wave spawned: dragon + soldiers + "
                "A-group (%d units); units=%zu\\n",
                n, units_.size());
}

void Battle::maybeSpawnWaves() {
    if (!openingStoryEvents_) return;
    if (state_ != BattleState::EnemyPhase) return;
    // Fixed waves (schedule-driven, A-lane §1.2/§1.4).
    if (turn_ == 4 && !seWaveSpawned_) spawnSEWave();
    if (turn_ == 6 && !northWaveSpawned_) spawnNorthWave();
    // fd2-4 task 18: there is no boss unit in the 12-unit opening
    // table (the old enemy-boss row was the (10,15) mage), so there
    // is no T6 boss departure. s5's cut-in still plays per task 13.
    // Final wave: the first turn >= 7 that started with 0 living
    // faction-0 enemies, once the fixed waves have spawned. The
    // >= 7 guard keeps it from coinciding with the north wave at
    // T6 (the original's final wave comes after the fixed waves,
    // T10/T11 in the observed runs).
    if (!finalWaveSpawned_ && seWaveSpawned_ && northWaveSpawned_ &&
        turn_ >= 7 && turnStartFaction0_ == 0)
        spawnFinalWave();
}

// --- fd2-4 task 14: acceptance harnesses ---------------------------
// applyScenarioOpeningT6(): the T6-start state -- the 3 original
// SOUTHERN soldiers dead (saveIdx 8/10/11), the s3 reinforcements
// + the SE wave on the map (their spawn tiles), the 4 north
// soldiers still on their opening tiles, no boss (there is none
// in the 12-unit table), s5 played and s6 armed (so the s6 dialogue
// plays at the T6 END, as in battle 55/58) -- so the north-wave
// spawn can be tested without playing five turns of combat. New
// units take max+1 saveIdx (the disappeared soldier keeps 9).
void Battle::applyScenarioOpeningT6() {
    units_.erase(
        std::remove_if(units_.begin(), units_.end(),
                       [](const BattleUnit& u) {
                           return u.saveIdx == 8 || u.saveIdx == 10 ||
                                  u.saveIdx == 11;
                       }),
        units_.end());
    s3ReinforcementSaveIdx_.clear();
    int nextSave = -1;
    for (const auto& u : units_) nextSave = std::max(nextSave, u.saveIdx);
    static const int kS3Tiles[][2] = {{6, 10}, {6, 11}, {7, 11}, {8, 11}};
    for (const auto& t : kS3Tiles) {
        BattleUnit s = kOpeningBattleUnits[4];
        s.x = t[0];
        s.y = t[1];
        s.acted = false;
        s.saveIdx = ++nextSave;
        s3ReinforcementSaveIdx_.push_back(s.saveIdx);
        units_.push_back(s);
    }
    static const int kSETiles[][2] = {{15, 21}, {16, 20}, {20, 18}, {19, 19}};
    for (const auto& t : kSETiles) {
        BattleUnit s = kOpeningBattleUnits[4];
        s.x = t[0];
        s.y = t[1];
        s.acted = false;
        s.saveIdx = ++nextSave;
        units_.push_back(s);
    }
    mapUnits_.clear();
    for (const auto& u : units_)
        mapUnits_.push_back(
            MapUnit{u.x, u.y, u.iconBase, u.number, u.acted});
    for (auto& u : units_)
        if (!u.isEnemy) u.acted = false;
    rebuildSprites();
    s3EventFired_ = true;
    // fd2-4 task 20: T6 is past T4, so s4 has already played.
    s4EventFired_ = true;
    s4EventPending_ = false;
    s5EventFired_ = true;
    s6EventArmed_ = true;
    s6EventFired_ = false;
    seWaveSpawned_ = true;
    northWaveSpawned_ = false;
    finalWaveSpawned_ = false;
    turnStartFaction0_ = livingFaction0Count();
    turn_ = 6;
    state_ = BattleState::Map;
    selectedUnit_ = -1;
    statusUnit_ = -1;
    result_ = BattleResult::InProgress;
    view_.setCamera(initCamX_, initCamY_);
    view_.setCursor(heroX_, heroY_);
    std::printf("fd2x86: scenario opening-t6: turn 6, %zu units "
                "(4 north + 4 s3 + 4 SE), s6 armed, camera (%d,%d)\n",
                units_.size(), initCamX_, initCamY_);
}

// applyScenarioOpeningFinal(): the T7-start state with the board
// clear of faction-0 enemies -- the 4 friendlies only, the SE +
// north waves already spawned -- so the
// final-wave spawn (first turn >= 7 starting at 0 faction-0) and
// the waves-exhausted victory can be tested directly. The A-group
// (faction 1) is part of the final wave; the victory check must
// fire while A-group units are still alive.
void Battle::applyScenarioOpeningFinal() {
    units_.erase(
        std::remove_if(units_.begin(), units_.end(),
                       [](const BattleUnit& u) { return u.isEnemy; }),
        units_.end());
    mapUnits_.clear();
    for (const auto& u : units_)
        mapUnits_.push_back(
            MapUnit{u.x, u.y, u.iconBase, u.number, u.acted});
    for (auto& u : units_)
        if (!u.isEnemy) u.acted = false;
    rebuildSprites();
    s3EventFired_ = true;
    // fd2-4 task 20: T7 is past T4, so s4 has already played.
    s4EventFired_ = true;
    s4EventPending_ = false;
    s5EventFired_ = true;
    s6EventArmed_ = true;
    s6EventFired_ = true;
    seWaveSpawned_ = true;
    northWaveSpawned_ = true;
    finalWaveSpawned_ = false;
    turnStartFaction0_ = 0;
    turn_ = 7;
    state_ = BattleState::Map;
    selectedUnit_ = -1;
    statusUnit_ = -1;
    result_ = BattleResult::InProgress;
    view_.setCamera(initCamX_, initCamY_);
    view_.setCursor(heroX_, heroY_);
    std::printf("fd2x86: scenario opening-final: turn 7, %zu units "
                "(friendlies only), final wave pending, camera "
                "(%d,%d)\n",
                units_.size(), initCamX_, initCamY_);
}

// applyScenarioOpeningAGroup(): the faction-1 victory test. The
// board holds the 4 friendlies + ONLY the A-group (4 units, cls
// 68, faction 1) -- no faction-0 enemy at all -- and every wave
// flag is set (waves exhausted). The victory rule (checkBattleEnd:
// no living faction-0 AND waves exhausted) must fire Victory on
// the next END even though 4 A-group units are alive, proving
// faction 1 never blocks victory. This is the focused form of the
// runA claim: the full final-wave combat grinds the A-group to
// death on counters before the dragon dies, so a 30-turn combat
// cannot isolate the faction-1 rule. The A-group template is the
// same as spawnFinalWave's (HP 36, lv 2, cls 68, faction 1).
void Battle::applyScenarioOpeningAGroup() {
    applyScenarioOpeningFinal();
    BattleUnit aGroup = kOpeningBattleUnits[4];
    aGroup.iconBase = 68 * 12 + 1;  // 817 (rule-derived, unmeasured)
    aGroup.number = 36;
    aGroup.hp = 36;
    aGroup.maxHp = 36;
    aGroup.level = 2;
    aGroup.cls = 68;
    aGroup.faction = 1;
    static const int kAGroupTiles[][2] = {{8, 8}, {8, 9}, {9, 10}, {9, 11}};
    int n = 0;
    for (const auto& t : kAGroupTiles)
        if (spawnWaveUnit(aGroup, t[0], t[1]) >= 0) ++n;
    finalWaveSpawned_ = true;
    turnStartFaction0_ = 0;
    rebuildSprites();
    std::printf("fd2x86: scenario opening-agroup: turn 7, %zu units "
                "(4 friendlies + %d A-group, 0 faction-0), waves "
                "exhausted\n",
                units_.size(), n);
}

// applyScenarioOpeningDefeat(): the defeat-transition test. The
// T6-start state (4 north + 4 s3 + 4 SE soldiers) with every
// friendly at 1 HP / 1 maxHP, clustered on row 12, and four
// mobile SE soldiers repositioned adjacent to them (one per
// friendly). An idle party cannot wipe by idling: the mobile
// enemies deal ~3/hit and die to the party's 6-damage counters
// after ~6 attacks each, ~86 damage total against 127 HP (runC
// first try: 10 idle turns, 27 combats, nobody died). HP alone
// does not work either: the enemy phase opens with the original
// 1a30b friendly regen (HP += maxHP/5), which heals 7-10/turn
// (runC second try). Clustering alone does not work either: the
// enemy AI only ever engages the friend (8,16), and after she
// dies it stops attacking the hero/whiteblue entirely (runC
// third/fourth tries: 3-4 combats, 1 kill, then silence for
// 7 turns -- an AI gap, recorded separately, not the defeat
// transition). So the fixture puts an attacker adjacent to each
// friendly at 1 HP: the T6 enemy phase kills all four in one
// phase, DEFEAT fires, and the red-sword animation plays. The
// defeat test is about the DEFEAT -> red-sword transition, not
// combat balance or AI quality.
void Battle::applyScenarioOpeningDefeat() {
    applyScenarioOpeningT6();
    for (auto& u : units_) {
        if (!u.isEnemy) {
            u.hp = 1;
            u.maxHp = 1;
            u.number = 1;
        }
    }
    // Cluster the party on the enemy's approach path (row 12), not
    // on the spread-out deployment tiles: at deployment only the
    // friend (8,16) is ever reached. Four friendlies now (the
    // (10,15) mage joins the cluster).
    static const int kDefeatTiles[][2] = {{7, 12}, {8, 12}, {9, 12}, {10, 12}};
    int fi = 0;
    for (auto& u : units_) {
        if (!u.isEnemy) {
            u.x = kDefeatTiles[fi][0];
            u.y = kDefeatTiles[fi][1];
            ++fi;
        }
    }
    // The T6 scenario left the cursor on the old hero tile (7,14);
    // move it to the hero's new tile so END/menu input lands on
    // the party.
    view_.setCursor(kDefeatTiles[0][0], kDefeatTiles[0][1]);
    // Put one mobile SE soldier adjacent to each friendly (south
    // row, open ground): (7,13) by the hero, (8,13) by the
    // friend, (9,13) by whiteblue, (10,13) by the mage. SE
    // soldiers are saveIdx 14-17 in the T6 scenario (mobile, AI
    // runs them) with acted=false, so they attack in the T6 enemy
    // phase. The friend was already attacked from (8,13) in an
    // earlier runC, so that tile is a valid attack position.
    static const int kAttackerTiles[][2] = {{7, 13}, {8, 13}, {9, 13}, {10, 13}};
    int ai = 0;
    for (auto& u : units_) {
        if (u.isEnemy && u.saveIdx >= 14 && u.saveIdx <= 17) {
            u.x = kAttackerTiles[ai][0];
            u.y = kAttackerTiles[ai][1];
            ++ai;
        }
    }
    syncMapUnits();
    std::printf("fd2x86: scenario opening-defeat: turn 6, %zu units, "
                "friendlies at 1 HP, 3 attackers adjacent\n",
                units_.size());
}

// --- fd2-4 task 15: post-battle s7/s8/s9 ----------------------------
// joinSon(): the son Harugo (小千) joins the party after s9. The
// original's join is the s9 dialogue itself (b8: the son introduces
// himself; b9: "以後你就是我們的伙伴了"; b10: he agrees) -- the
// mechanical record here is the flag + the son leaving the map
// with the party. His NPC sprite at (11,13) (FDICON 12) is
// removed (he is no longer standing at the house); the father NPC
// at (11,12) stays on the island (S1-S9-S11-LABEL-125.md §3).
// His battle stats (class/HP/etc. for future battles) are
// UNMEASURED and are NOT invented here -- no BattleUnit is added;
// the party roster for future battles is a later task.
void Battle::joinSon() {
    if (sonJoined_) return;
    sonJoined_ = true;
    npcUnits_.erase(
        std::remove_if(npcUnits_.begin(), npcUnits_.end(),
                       [](const MapUnit& m) {
                           return m.x == 11 && m.y == 13 &&
                                  m.iconBase == 12;
                       }),
        npcUnits_.end());
    rebuildSprites();
    std::printf("fd2x86: son Harugo joined the party (left (11,13) "
                "with the party; father stays on the island)\n");
}

// applyScenarioOpeningVictory(): the post-battle-sequence test.
// T7, waves exhausted (SE + north + final all spawned), one
// faction-0 soldier left at 1 HP next to the hero -- a single
// hero attack kills it, Victory fires, and the s7/s8/s9 sequence
// can be tested without a full 26-turn battle. The soldier is a
// test fixture (pre-wounded to 1 HP; maxHp stays 28, the measured
// value); the full-battle path (final wave fought to Victory) is
// verified separately. The hero starts at (7,14), the soldier at
// (7,12): the hero walks to (7,13) and attacks (adjacent).
void Battle::applyScenarioOpeningVictory() {
    applyScenarioOpeningFinal();
    BattleUnit s = kOpeningBattleUnits[4];
    s.x = 7;
    s.y = 12;
    s.hp = 1;
    s.number = 1;
    s.acted = true;
    int idx = spawnWaveUnit(s, 7, 12);
    finalWaveSpawned_ = true;
    turnStartFaction0_ = livingFaction0Count();
    s7EventPending_ = false;
    s7Played_ = false;
    s8EventPending_ = false;
    s8Played_ = false;
    s9Played_ = false;
    sonJoined_ = false;
    postBattleDone_ = false;
    std::printf("fd2x86: scenario opening-victory: turn 7, %zu units "
                "(4 friendlies + 1 wounded soldier at 1 HP, saveIdx "
                "%d), waves exhausted, victory pending one kill\n",
                units_.size(), idx);
}

// Dialogue backdrop for the story event: map + sprites only, no
// HUD/cursor/banner (the original s3 frames show the bare map behind
// the dialogue box). Does not touch the battle state.
void Battle::renderMapOnly(Framebuffer& fb) const {
    view_.setCursorVisible(false);
    view_.setHudVisible(false);
    view_.render(fb);
}

// Acceptance harness (see applyScenarioX3Turn3): the T3-end state --
// the 3 original soldiers dead (the s3 precondition), turn 3, map,
// friendlies un-acted at their deployment tiles -- so the s3 trigger
// can be tested without playing two turns of unverified combat.
void Battle::applyScenarioOpeningS3() {
    // fd2-4 task 18: remove the 3 SOUTHERN soldiers (saveIdx 8/10/11);
    // the north soldiers (4-7) and the disappeared one (9) stay.
    units_.erase(
        std::remove_if(units_.begin(), units_.end(),
                       [](const BattleUnit& u) {
                           return u.saveIdx == 8 || u.saveIdx == 10 ||
                                  u.saveIdx == 11;
                       }),
        units_.end());
    mapUnits_.clear();
    for (const auto& u : units_)
        mapUnits_.push_back(
            MapUnit{u.x, u.y, u.iconBase, u.number, u.acted});
    for (auto& u : units_)
        if (!u.isEnemy) u.acted = false;
    rebuildSprites();
    turn_ = 3;
    // fd2-4 task 14 (revised task 18): the scenario starts at T3
    // with the north soldiers as the faction-0 enemies (the 3
    // southern soldiers are removed above; the disappeared one
    // does not count); the wave schedule is unspawned.
    seWaveSpawned_ = false;
    northWaveSpawned_ = false;
    finalWaveSpawned_ = false;
    turnStartFaction0_ = livingFaction0Count();
    state_ = BattleState::Map;
    selectedUnit_ = -1;
    statusUnit_ = -1;
    result_ = BattleResult::InProgress;
    view_.setCamera(initCamX_, initCamY_);
    view_.setCursor(heroX_, heroY_);
    std::printf("fd2x86: scenario opening-s3: turn 3, %zu units "
                "(3 original soldiers removed), camera (%d,%d)\n",
                units_.size(), initCamX_, initCamY_);
}

// T5: Victory = no enemies remain; Defeat = no friendlies remain.
// Called after every combat resolution and after the enemy phase.
void Battle::checkBattleEnd() {
    if (result_ != BattleResult::InProgress) return;
    // fd2-4 task 14: the default victory hook (0x205b4,
    // S1-VICTORY-TRIGGER.md §1.3) -- the battle ends when no
    // faction-0 enemy survives, AND the wave schedule is exhausted.
    // Faction-1 enemies (the A-group, cls 68) never block victory.
    // fd2-4 task 18: a disappeared unit never blocks victory
    // (the (4,23) soldier is in the table but not on the map, and
    // the original's battle does end -- T18-INVESTIGATION.md §4).
    // Killing all visible enemies does NOT win while waves remain
    // (the original keeps spawning -- 53 T9 / 56 T8 kill-all but
    // no s9, waves still scheduled).
    // Defeat is unchanged: no friendly survives.
    bool anyFaction0 = false, anyFriendly = false;
    for (const auto& u : units_) {
        if (u.isEnemy && u.faction == 0 && !u.disappeared)
            anyFaction0 = true;
        else if (!u.isEnemy)
            anyFriendly = true;
    }
    if (!anyFaction0 && wavesExhausted()) {
        result_ = BattleResult::Victory;
        // fd2-4 task 15: Victory arms the post-battle s7 event.
        // The caller (runOpeningBattle) plays s7 in the next enemy
        // phase (after the banner), then s8 at the next player
        // phase end, then s9, then the son joins and the scene cuts
        // to the town shop. Victory alone does NOT end the loop --
        // the caller exits only after the post-battle sequence
        // (isPostBattleDone). Only the opening battle has a
        // post-battle sequence (openingStoryEvents_); X3 Victory
        // is unaffected (its caller never reads s7).
        if (openingStoryEvents_ && !s7EventPending_ && !s7Played_) {
            s7EventPending_ = true;
            std::printf("fd2x86: post-battle s7 armed (victory, turn "
                        "%d)\n",
                        turn_);
        }
    } else if (!anyFriendly)
        result_ = BattleResult::Defeat;
}

int Battle::livingFaction0Count() const {
    int n = 0;
    for (const auto& u : units_)
        // fd2-4 task 18: disappeared units do not count.
        if (u.isEnemy && u.faction == 0 && !u.disappeared) ++n;
    return n;
}

bool Battle::wavesExhausted() const {
    // Non-opening battles have no wave schedule: exhausted.
    if (!openingStoryEvents_) return true;
    return seWaveSpawned_ && northWaveSpawned_ && finalWaveSpawned_;
}

const BattleUnit* Battle::unitAtCursor() const {
    for (const auto& u : units_)
        // fd2-4 task 18: a disappeared unit is not at the cursor
        // (the original's FUN_00012c0d skips unit[5]&1 units).
        if (!u.disappeared && u.x == view_.cursorX() &&
            u.y == view_.cursorY())
            return &u;
    return nullptr;
}

BattleUnit* Battle::unitAtCursorMut() {
    for (auto& u : units_)
        // fd2-4 task 18: disappeared units are not at the cursor
        // (same as unitAtCursor).
        if (!u.disappeared && u.x == view_.cursorX() &&
            u.y == view_.cursorY())
            return &u;
    return nullptr;
}

void Battle::menuBoxPos(int slot, int& x, int& y) const {
    // The four 24x20 boxes sit around the cursor tile. Measured
    // with the cursor at (10,15), camera (96,240): the cursor
    // tile's screen origin is (148,124); boxes at top (148,104),
    // left (124,126), right (172,126), bottom (148,148).
    // Hence the offsets from the tile origin: top (0,-20),
    // left (-24,+2), right (+24,+2), bottom (0,+24). (T17-fix:
    // the old comment wrote +1 for top/bottom; the code and the
    // REA 0x179d5 offsets are +0 -- the +1 was a stale note.)
    int ox = MapView::kOriginX + view_.screenCol() * MapView::kTilePx;
    int oy = MapView::kOriginY + view_.screenRow() * MapView::kTilePx;
    switch (slot) {
        case 0: x = ox; y = oy - 20; break;   // top
        case 1: x = ox - 24; y = oy + 2; break;   // left
        case 2: x = ox + 24; y = oy + 2; break;   // right
        case 3: x = ox; y = oy + 24; break;   // bottom
        default: x = ox; y = oy; break;
    }
}

void Battle::enterConfirm(ConfirmKind kind) {
    confirm_ = kind;
    confirmYes_ = true;
    state_ = BattleState::Confirm;
}

void Battle::doMarch() {
    // Only the 7 southern friendlies redeploy (kMarchPos has 7
    // entries); the northern enemies stay in place (whether a march
    // moves them is unverified).
    // T5: the formation comes from marchPos_ when set (opening
    // battle via setMarchFormation); otherwise the X3 kMarchPos.
    // The formation is in unit order (friendlies first) and only
    // covers as many units as it has entries.
    if (!marchPos_.empty()) {
        for (std::size_t i = 0; i < units_.size() && i < marchPos_.size();
             ++i) {
            units_[i].x = marchPos_[i].first;
            units_[i].y = marchPos_[i].second;
        }
    } else {
        for (std::size_t i = 0;
             i < units_.size() &&
             i < sizeof(kMarchPos) / sizeof(kMarchPos[0]);
             ++i) {
            units_[i].x = kMarchPos[i][0];
            units_[i].y = kMarchPos[i][1];
        }
    }
    // Verified post-march state: camera (96,216). The cursor
    // does NOT follow the hero: it stays on its pre-march tile
    // (10,15), so the HUD thumbnail (the unit on the cursor tile)
    // shows the hero, who marched onto (10,15), number 029 --
    // verified against the original post-march frame. The cursor
    // ring IS still drawn at (10,15) in the plain post-march map
    // frame (the 96/99/189/187 ring pattern is present there); the
    // earlier "cursor hidden" reading came from a status-window
    // frame, where the ring is hidden because a window is open.
    // Marching does NOT mark the hero acted: the original
    // post-march frame (f7B-m4-wait-04) shows the hero in FULL
    // COLOR at (10,15), not the grey acted statue (2026-12-03:
    // setting acted=true here produced a 339 px diff on the hero
    // tile + ~460 px on the HUD portrait). The hero's post-march
    // Return behaviour is still open (F7-ACCEPTANCE.md §4:
    // f7B-m7-ret shows a range highlight, not MenuA nor a status
    // window); do NOT re-add acted=true without an original frame
    // proving both the grey rendering and the Return behaviour.
    syncMapUnits();
    // T5: post-march camera is marchCamX_/marchCamY_ (X3 default
    // (96,216); the opening battle sets its own via
    // setMarchFormation).
    view_.setCamera(marchCamX_, marchCamY_);
    selectedUnit_ = -1;
    state_ = BattleState::Map;
    // R2: arm the auto-enemy-phase timer (fired by
    // maybeAutoEnemyPhase once the delay elapses and the battle is
    // back on the map). The march time is the last tick the main
    // loop fed via noteTick.
    if (marchAutoPhaseDelayMs_ > 0) {
        marchAutoPhasePending_ = true;
        marchEndMs_ = lastTickMs_;
    }
}

void Battle::advancePhase() {
    if (state_ == BattleState::EnemyPhase) {
        // F7 (2026-12-03): enemies move during the enemy phase
        // (greedy-south model, cap 3 -- UNVERIFIED, see
        // F7-IMPLEMENT-2026-12-03.md §6), then the banner
        // advances to PLAYER PHASE.
        advanceEnemies();
        // T5: a friendly wiped out during the enemy phase ends the
        // battle (Defeat); the caller checks result().
        checkBattleEnd();
        // fd2-4 task 13: leaving the enemy phase -- the banner is no
        // longer showing. Without this the flag stays true from the
        // previous enemy phase and the s5 dialogue would play at the
        // T4 attack instead of after the T5 banner.
        enemyPhaseBannerShown_ = false;
        state_ = BattleState::PlayerPhase;
        return;
    }
    if (state_ == BattleState::PlayerPhase) {
        ++turn_;
        // fd2-4 task 14: record how many faction-0 enemies are
        // alive when this turn starts -- the final wave spawns in
        // the enemy phase of the first turn >= 7 that starts at 0
        // (see maybeSpawnWaves).
        turnStartFaction0_ = livingFaction0Count();
        // A new player turn: every friendly unit can act again.
        // (Verified: in the original, turn 2 the hero at (10,15)
        // is actionable after an END.) The END confirm marks them
        // acted for the turn just ended; the new turn clears it.
        for (auto& u : units_)
            if (!u.isEnemy) u.acted = false;
        syncMapUnits();
        // Verified: after the player phase the camera returns to
        // (96,240) -- the initial southern view -- and the turn
        // banner shows. (Measured: three turn-2 map frames and the
        // turn-2 war-report background all match camera (96,240)
        // at 100%. The (96,216) camera is the post-MARCH camera,
        // for the north-shifted post-march formation; END without
        // a march returns to (96,240). March-then-END is
        // unverified.)
        // T5: the reset camera / cursor are initCamX_/initCamY_ /
        // heroX_/heroY_ (X3 defaults (96,240)/(10,16); the opening
        // battle sets (0,312)/(7,14)).
        view_.setCamera(initCamX_, initCamY_);
        // Verified: after the player phase the cursor is on
        // (10,16), the hero's tile -- the ring corners sit at
        // screen (148,148)/(171,148) in three turn-2 frames, and
        // the HUD thumbnail shows 029 (the hero, the unit on the
        // cursor tile). The "next unit" rule behind this is not
        // fully determined (march-then-END is unverified).
        view_.setCursor(heroX_, heroY_);
        state_ = BattleState::Map;
        return;
    }
}

// R2: auto-enter the enemy phase after a march. Called once per
// frame by the main loop (after noteTick). Fires only when the
// battle is back on the map -- never interrupts a menu, a confirm,
// a status window or an action (p1/p2/target); if the player is
// mid-action when the delay elapses, it fires when they return to
// the map. Same transition as confirming END: the friendlies are
// done for the turn, and the ENEMY PHASE banner shows.
void Battle::maybeAutoEnemyPhase() {
    if (!marchAutoPhasePending_) return;
    if (state_ != BattleState::Map) return;
    if (lastTickMs_ - marchEndMs_ < marchAutoPhaseDelayMs_) return;
    for (auto& u : units_)
        if (!u.isEnemy) u.acted = true;
    syncMapUnits();
    selectedUnit_ = -1;
    marchAutoPhasePending_ = false;
    // fd2-4 task 13: a fresh enemy phase -- the banner has not been
    // shown yet (the s5 dialogue waits for it).
    enemyPhaseBannerShown_ = false;
    // fd2-4 task 20: s4 trigger (march path). The schedule does not
    // depend on how the turn was ended (END confirm vs march), so
    // the T4 enemy phase arms s4 here too; the confirmYes arming
    // covers the END path and the !s4EventFired_ guard prevents
    // double-arming. The turn_ == 4 guard keeps the pre-battle
    // march (turn 1) from arming it.
    if (openingStoryEvents_ && turn_ == 4 && !s4EventFired_) {
        s4EventFired_ = true;
        s4EventPending_ = true;
        std::printf("fd2x86: s4 story event triggered (turn 4 march, "
                    "schedule)\n");
    }
    state_ = BattleState::EnemyPhase;
}

void Battle::confirmYes() {
    switch (confirm_) {
        case ConfirmKind::March:
            doMarch();
            break;
        case ConfirmKind::EndTurn: {
            // All friendly units are done for the turn.
            for (auto& u : units_)
                if (!u.isEnemy) u.acted = true;
            syncMapUnits();
            selectedUnit_ = -1;
            // R2: a manual END disarms the march auto-enemy-phase
            // timer (it is already entering the enemy phase).
            marchAutoPhasePending_ = false;
            // fd2-4 task 13: a fresh enemy phase -- the banner has
            // not been shown yet (the s5 dialogue waits for it).
            enemyPhaseBannerShown_ = false;
            state_ = BattleState::EnemyPhase;
            // fd2-4 task 12: s3 trigger. The original plays s11 b0 +
            // s3 b0-b11 at the start of the T3 enemy phase, right
            // after the player ENDs turn 3, provided all 3 original
            // soldiers died within T2 (battle 11/16/45). Flag it for
            // the caller (runOpeningBattle plays the dialogue, then
            // spawns the reinforcements); the banner itself is
            // rendered after the dialogue returns.
            if (openingStoryEvents_ && turn_ == 3 && !s3EventFired_ &&
                originalSoldiersDead()) {
                s3EventFired_ = true;
                s3EventPending_ = true;
                std::printf("fd2x86: s3 story event triggered (turn 3 "
                            "END, 3 original soldiers dead)\n");
            }
            // fd2-4 task 20: s4 trigger. The original plays s4 b0-b1
            // in the T4 enemy phase, right after the ENEMY PHASE
            // banner (battle 49/55/58), on a fixed schedule (turn 4,
            // event 1, phase 0) -- no attack/death condition
            // (T20-INVESTIGATION.md). Flag it for the caller
            // (runOpeningBattle plays it after the banner, like s5);
            // the banner itself is rendered after the dialogue
            // returns. The march path arms it in
            // maybeAutoEnemyPhase; the !s4EventFired_ guard prevents
            // double-arming.
            if (openingStoryEvents_ && turn_ == 4 && !s4EventFired_) {
                s4EventFired_ = true;
                s4EventPending_ = true;
                std::printf("fd2x86: s4 story event triggered (turn 4 "
                            "END, schedule)\n");
            }
            // fd2-4 task 13: s6 trigger. The original plays s6 b0-b5
            // at T6, after the END confirm and BEFORE the ENEMY PHASE
            // banner (the same pre-banner slot as s3 at T3; battle
            // 55/58), but only when s5 played in T5 (the caller arms
            // it after the s5 dialogue). Flag it for the caller; the
            // banner itself is rendered after the dialogue returns.
            if (openingStoryEvents_ && turn_ == 6 && s6EventArmed_ &&
                !s6EventFired_) {
                s6EventFired_ = true;
                s6EventPending_ = true;
                std::printf("fd2x86: s6 story event triggered (turn 6 "
                            "END, s5 played)\n");
            }
            // fd2-4 task 15: s8 trigger. The original plays s8 b0 at
            // the player-phase end after s7 (T13, battle 125 -- all
            // friendlies standby), then s9 follows immediately. Flag
            // it for the caller (pre-banner slot, like s3/s6); the
            // caller plays s8 + s9, then the son joins and the scene
            // cuts to the town shop. Only after s7 has PLAYED (not
            // just armed -- s7 plays in the enemy phase, s8 at the
            // next player-phase end).
            if (openingStoryEvents_ && s7Played_ && !s8Played_ &&
                !s8EventPending_) {
                s8EventPending_ = true;
                std::printf("fd2x86: s8 story event triggered (player "
                            "phase end, s7 played)\n");
            }
            break;
        }
        case ConfirmKind::WarReport:
            selectedUnit_ = -1;
            state_ = BattleState::WarReport;
            break;
        case ConfirmKind::Leave:
            // The leave-YES result was NOT measured (the original
            // was left at the confirm). Stay on the confirm and
            // report it as untested.
            break;
        case ConfirmKind::Record:
            // The record result was NOT measured. Same as Leave.
            break;
    }
}

void Battle::openStatus() {
    const BattleUnit* u = unitAtCursor();
    if (!u) return;
    statusUnit_ = static_cast<int>(u - units_.data());
    selectedUnit_ = statusUnit_;
    statusRange_.clear();
    // Verified range sets only. Any other unit/state shows the
    // status window with NO blob (statusRangeUnverified()).
    if (u->x == 10 && u->y == 15 && !u->isEnemy) {
        // Hero post-march (S (10,15)).
        for (const auto& t : kHeroMarchRange)
            statusRange_.push_back(t);
    } else if (u->x == 10 && u->y == 17 && !u->isEnemy) {
        // u1, friendly mage (cls 9) at its initial tile S (10,17).
        // (The old condition `u->isEnemy` here was wrong: (10,17)
        // is a friendly tile; the "enemy C" label was an F-coordinate
        // misreading -- see F7-IMPLEMENT-PLAN §1.3.)
        for (const auto& t : kEnemyCRange)
            statusRange_.push_back(t);
    }
    state_ = BattleState::Status;
}

// T17: unit-turn entry display (FUN_00018890 -> 0x18b84). The
// range is the LIVE flood (0x4e390 + 0x146d1 occupied marking),
// not the two hardcoded verified sets openStatus() uses -- the
// original computes it for whatever unit is acting. The blob
// (statusRange_) and the left-top status window (rendered by
// render() for UnitTurn) show until any key; that key is then
// processed by p1 (see applyKey's UnitTurn branch).
void Battle::enterUnitTurn(int unitIdx) {
    statusUnit_ = unitIdx;
    selectedUnit_ = unitIdx;
    statusRange_ = moveRangeTiles(unitIdx);
    // The cursor sits on the unit when the turn opens (Map entry)
    // and returns to the unit's origin on a p2 Escape reopen.
    view_.setCursor(units_[static_cast<std::size_t>(unitIdx)].x,
                    units_[static_cast<std::size_t>(unitIdx)].y);
    state_ = BattleState::UnitTurn;
}

// --- F7 combat (2026-12-03) ---------------------------------------

void Battle::syncMapUnits() {
    for (std::size_t i = 0; i < units_.size(); ++i) {
        mapUnits_[i].x = units_[i].x;
        mapUnits_[i].y = units_[i].y;
        mapUnits_[i].iconBase = units_[i].iconBase;
        mapUnits_[i].number = units_[i].number;
        mapUnits_[i].acted = units_[i].acted;
    }
    // The view draws mapUnits_ + npcUnits_; keep the installed list
    // in sync (cheap: 7-11 entries).
    rebuildSprites();
}

int Battle::terrainCategoryAt(int x, int y) const {
    int frame = view_.tileFrame(x, y);
    if (frame < 0) return 0;
    if (!terrainCat_.empty() &&
        frame < static_cast<int>(terrainCat_.size()))
        return terrainCat_[static_cast<std::size_t>(frame)];
    // Fallback (frame ranges only, F7-STATIC-2 §2.4): road frames
    // 0-15 and fence frames 24-31 are category 1; tree frames
    // 128-139 are category 2; everything else is category 0.
    // The verified per-frame table (FDSHAP entry 2N+1 for the map's
    // tileset 2N; entry 1 for map 0) is loaded by main via
    // setTerrainCategories; this fallback only runs when it was not
    // provided.
    if ((frame >= 0 && frame <= 15) || (frame >= 24 && frame <= 31))
        return 1;
    if (frame >= 128 && frame <= 139) return 2;
    return 0;
}

int Battle::moveCost(int moveIdx, int category) const {
    if (category < 0 || category > 5) return 1;
    if (moveIdx == 0) return kMoveRec0[category];
    if (moveIdx == 3 || moveIdx == 11) return kMoveRec3[category];
    if (moveIdx == 15 || moveIdx == 19) return kMoveRec15[category];
    return kMoveRec5[category];  // idx 5 (standard) + unknown indices
}

std::map<std::pair<int, int>, int> Battle::flood(
    int sx, int sy, int moveIdx, int budget, bool applyEnemyRules) const {
    // Dijkstra over movement cost. Enemy-occupied tiles are
    // blocked (0x40); tiles adjacent to an enemy are enterable but
    // their remaining budget is cleared to 0 (0x80 -- cannot pass
    // through); friendly-occupied tiles are passable. When
    // applyEnemyRules is false the flood is plain (the 14818
    // attack-range flood, whose buffer is clean at that point --
    // F7-STATIC-2 §2.6). Mirrors verification-side
    // /tmp/enemysim1.py (same tie behaviour for the enemy model).
    std::map<std::pair<int, int>, int> remaining;
    std::map<std::pair<int, int>, int> costSoFar;
    using Node = std::pair<int, std::pair<int, int>>;  // (cost, tile)
    std::priority_queue<Node, std::vector<Node>, std::greater<Node>> pq;
    costSoFar[std::make_pair(sx, sy)] = 0;
    pq.push({0, {sx, sy}});
    auto isEnemyTile = [&](int x, int y) {
        for (const auto& u : units_)
            if (u.isEnemy && u.x == x && u.y == y) return true;
        return false;
    };
    // T17: the enemy-adjacency stop (remaining forced to 0, no
    // expansion) is NOT part of the player's move-range flood.
    // It comes from the enemy-AI marking (aiBufMarkOpposing sets
    // 0x80 on tiles adjacent to opposing units, and aiFlood never
    // expands from them). But the original's player range includes
    // (11,14) in the opening battle, which is only reachable by
    // expanding through (10,14) -- a tile orthogonally adjacent to
    // the mage at (10,15) (friendly since task 18; the flood
    // expands through friendly-adjacent tiles freely). So the
    // 0x80 flags are not set that way
    // when the player's range (0x4e390) is computed; the player's
    // flood expands through enemy-adjacent tiles freely. Only
    // enemy-OCCUPIED tiles are blocked (0x40 / 0x146d1 0xff).
    // (Removing this also keeps the X3 u1 17-tile set unchanged:
    // no enemy-adjacent tile lies in u1's flood there, verified
    // by accept_f7 after the change.)
    while (!pq.empty()) {
        auto [c, tile] = pq.top();
        pq.pop();
        auto it = costSoFar.find(tile);
        if (it == costSoFar.end() || it->second != c) continue;
        int rem = budget - c;
        remaining[tile] = rem;
        if (rem <= 0) continue;
        static const int kD[4][2] = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};
        for (const auto& d : kD) {
            int nx = tile.first + d[0], ny = tile.second + d[1];
            if (view_.tileFrame(nx, ny) < 0) continue;
            if (applyEnemyRules && isEnemyTile(nx, ny)) continue;
            int nc = c + moveCost(moveIdx, terrainCategoryAt(nx, ny));
            if (nc > budget) continue;
            auto jt = costSoFar.find(std::make_pair(nx, ny));
            if (jt != costSoFar.end() && jt->second <= nc) continue;
            costSoFar[std::make_pair(nx, ny)] = nc;
            pq.push({nc, {nx, ny}});
        }
    }
    return remaining;
}

std::vector<std::pair<int, int>> Battle::moveRangeTiles(
    int unitIdx) const {
    std::vector<std::pair<int, int>> out;
    if (unitIdx < 0 || unitIdx >= static_cast<int>(units_.size()))
        return out;
    const BattleUnit& u = units_[static_cast<std::size_t>(unitIdx)];
    auto fl = flood(u.x, u.y, u.moveIdx, u.mv, true);
    for (const auto& kv : fl) {
        int x = kv.first.first, y = kv.first.second;
        // Occupied friendly tiles are passable but NOT displayed
        // (verified: the u1 17-tile set excludes (10,16)/(9,17)/
        // (11,17)/(9,18)/(10,18)/(11,18); the unit's own tile IS
        // displayed). Enemy tiles cannot be reached (blocked).
        bool otherFriendly = false;
        for (std::size_t i = 0; i < units_.size(); ++i) {
            const BattleUnit& v = units_[i];
            if (static_cast<int>(i) != unitIdx && !v.isEnemy &&
                v.x == x && v.y == y) {
                otherFriendly = true;
                break;
            }
        }
        if (!otherFriendly) out.push_back({y, x});
    }
    std::sort(out.begin(), out.end());
    return out;
}

std::vector<std::pair<int, int>> Battle::findPath(int unitIdx, int tx,
                                                  int ty) const {
    std::vector<std::pair<int, int>> path;
    if (unitIdx < 0 || unitIdx >= static_cast<int>(units_.size()))
        return path;
    const BattleUnit& u = units_[static_cast<std::size_t>(unitIdx)];
    if (u.x == tx && u.y == ty) return path;  // 0 steps: Case A
    // T17-fix (audit NC 2): the original 0x4e4f6 is a DFS, NOT
    // Dijkstra. Measured 2026-12-09 (t17_measure_orig_path.py,
    // skin-centroid tracking):
    //   (7,14)->(4,15): original walks WEST first
    //     (6,14),(5,14),(4,14),(4,15). Dijkstra agrees; the
    //     "last minimal path wins" DFS model predicted south
    //     first -- RULED OUT.
    //   (7,14)->(8,15): original walks EAST first
    //     (8,14),(8,15) (dx=+18.2 at t=+0.264, dy=+0.0; dx=+24,
    //     dy=+8 at t=+0.441). The port's Dijkstra walked SOUTH
    //     first via (7,15) -- RULED OUT.
    // So the original records the FIRST minimal-step path found in
    // E,W,S,N exploration order (0x4e751 records only on strictly
    // shorter depth), over shortest-cost prefixes (0x4e680 model:
    // a tile is entered only if this path's cost equals its flood
    // cost). Replicate that DFS here. The range flood stays
    // Dijkstra (flood()).
    auto isEnemyTile = [&](int x, int y) {
        for (const auto& v : units_)
            if (v.isEnemy && v.x == x && v.y == y) return true;
        return false;
    };
    // Shortest cost to each tile (from the flood's remaining).
    // T17: no enemy-adjacency stop here either (see flood()): the
    // original's player range includes (11,14), reachable only by
    // walking through (10,14) next to the mage, so the player's
    // pathfinding must also pass through enemy-adjacent tiles.
    // Enemy-OCCUPIED tiles stay blocked (below).
    auto fl = flood(u.x, u.y, u.moveIdx, u.mv, true);
    auto costOf = [&](int x, int y) -> int {
        auto it = fl.find(std::make_pair(x, y));
        if (it == fl.end()) return -1;
        return u.mv - it->second;
    };
    if (costOf(tx, ty) < 0) return path;  // unreachable
    if (isEnemyTile(tx, ty)) return path;
    std::vector<std::pair<int, int>> best;
    int bestDepth = 1000000;
    std::vector<std::pair<int, int>> cur;
    std::set<std::pair<int, int>> inPath;
    std::function<void(int, int, int, int)> dfs = [&](int x, int y,
                                                       int depth,
                                                       int cost) {
        if (depth >= bestDepth) return;
        if (x == tx && y == ty) {
            best = cur;
            bestDepth = depth;
            return;
        }
        static const int kD[4][2] = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};
        for (const auto& d : kD) {
            int nx = x + d[0], ny = y + d[1];
            if (view_.tileFrame(nx, ny) < 0) continue;
            if (isEnemyTile(nx, ny)) continue;
            if (inPath.count(std::make_pair(nx, ny))) continue;
            int nc = cost + moveCost(u.moveIdx, terrainCategoryAt(nx, ny));
            if (nc > u.mv) continue;
            int fc = costOf(nx, ny);
            if (fc < 0 || nc > fc) continue;  // shortest-cost prefix only
            inPath.insert(std::make_pair(nx, ny));
            cur.push_back(std::make_pair(nx, ny));
            dfs(nx, ny, depth + 1, nc);
            cur.pop_back();
            inPath.erase(std::make_pair(nx, ny));
        }
    };
    inPath.insert(std::make_pair(u.x, u.y));
    dfs(u.x, u.y, 0, 0);
    return best;
}

std::vector<int> Battle::attackTargets(int unitIdx, int atX,
                                       int atY) const {
    std::vector<int> out;
    if (unitIdx < 0 || unitIdx >= static_cast<int>(units_.size()))
        return out;
    const BattleUnit& u = units_[static_cast<std::size_t>(unitIdx)];
    if (u.weaponId < 0) return out;
    // FUN_00014818: pure-Manhattan flood, moveRec idx 0 (all
    // costs 1), budget = weapon max range, no occupied-tile rules.
    auto fl = flood(atX, atY, 0, u.weaponMaxR, false);
    for (std::size_t i = 0; i < units_.size(); ++i) {
        const BattleUnit& v = units_[i];
        if (!v.isEnemy) continue;
        // fd2-4 task 18: a disappeared unit is never a target.
        if (v.disappeared) continue;
        // fd2-4 task 14: an untargetable unit is never a target
        // (T14-BOSS.md §2: the old opening boss was unattackable;
        // no opening unit is untargetable now, but the rule stays
        // for other tables). When only an untargetable unit is in
        // range computeP2Flags() disables the attack slot.
        if (!v.targetable) continue;
        int dist = std::abs(v.x - atX) + std::abs(v.y - atY);
        if (dist < u.weaponMinR) continue;  // min range (u5: 2)
        if (fl.count({v.x, v.y})) out.push_back(static_cast<int>(i));
    }
    return out;  // unit-array order (X3: first target is (8,9))
}

void Battle::enterP1(int unitIdx) {
    p1Unit_ = unitIdx;
    p1OriginX_ = units_[static_cast<std::size_t>(unitIdx)].x;
    p1OriginY_ = units_[static_cast<std::size_t>(unitIdx)].y;
    state_ = BattleState::P1;
}

void Battle::enterP2(int unitIdx, int mode, int originX, int originY) {
    p2Unit_ = unitIdx;
    p2Mode_ = mode;
    p2OriginX_ = originX;
    p2OriginY_ = originY;
    lastDir_.clear();
    computeP2Flags();
    // T17 (REA FUN_00018d8c): the initial selection is the first
    // flag==0 (enabled) slot -- attack, magic, item, then standby
    // (flags[3] is never written, so standby is always enabled).
    // In the opening battle the hero at (8,14) has no target in
    // melee range (attack disabled) and no spells (magic disabled),
    // so the initial selection is ITEM (slot 2), not attack.
    p2Selected_ = -1;
    for (int slot = 0; slot < 3; ++slot) {
        if (p2Flags_[slot]) {
            p2Selected_ = slot;
            break;
        }
    }
    if (p2Selected_ < 0) p2Selected_ = 3;  // standby always enabled
    // T17-fix (audit NC 1): start the 4-frame spread animation
    // (0x1741c). The boxes open from the stacked position over
    // 4 frames, then settle. Spread advances in tickAnimations.
    p2Spread_ = 0;
    p2SpreadStartMs_ = lastTickMs_;
    state_ = BattleState::P2;
}

// T17-fix (audit NC 1/2): per-frame spread offsets (0x1741c). The
// four boxes start stacked on the cursor tile (+2 rows) and spread
// outward: top -5 rows/frame, left -6 px/frame, right +6 px/frame,
// bottom +5 rows/frame. After frame 3 they jump to the settled
// position (top -20, bottom +24). Returns the (dx, dy) offset to
// add to the settled box position for the given spread frame.
static void p2SpreadOffset(int slot, int spread, int& dx, int& dy) {
    dx = 0;
    dy = 0;
    if (spread >= 4) return;  // settled
    switch (slot) {
        case 0:  // top: -3, -8, -13, -18 rows (settled -20)
            dy = -3 - 5 * spread + 20;
            break;
        case 1:  // left: -6, -12, -18, -24 px (settled -24)
            dx = -6 - 6 * spread + 24;
            break;
        case 2:  // right: +6, +12, +18, +24 px (settled +24)
            dx = 6 + 6 * spread - 24;
            break;
        case 3:  // bottom: +7, +12, +17, +22 rows (settled +24)
            dy = 7 + 5 * spread - 24;
            break;
        default:
            break;
    }
}

void Battle::tickAnimations(std::uint32_t nowMs) {
    // p2 spread: one frame every kP2SpreadMs (~40 ms), 4 frames.
    if (state_ == BattleState::P2 && p2Spread_ < 4) {
        std::uint32_t elapsed = nowMs - p2SpreadStartMs_;
        int frame = static_cast<int>(elapsed / 40);
        if (frame > 4) frame = 4;
        if (frame != p2Spread_) {
            p2Spread_ = frame;
            animDirty_ = true;
        }
    }
    // T17-fix (audit NC 5): item submenu spread, same 4-frame
    // 40 ms cadence as p2 (shared 0x1741c).
    if (state_ == BattleState::ItemMenu && itemSpread_ < 4) {
        std::uint32_t elapsed = nowMs - itemSpreadStartMs_;
        int frame = static_cast<int>(elapsed / 40);
        if (frame > 4) frame = 4;
        if (frame != itemSpread_) {
            itemSpread_ = frame;
            animDirty_ = true;
        }
    }
    // T17-fix (audit NC 7): overview dot blink phase 0..7
    // ping-pong, ~165 ms per phase (same cadence as the blob).
    if (state_ == BattleState::Overview) {
        std::uint32_t elapsed = nowMs - overviewStartMs_;
        int phase = static_cast<int>(elapsed / 165) % 8;
        if (phase != overviewPhase_) {
            overviewPhase_ = phase;
            animDirty_ = true;
        }
    }
    // T17-fix (audit NC 6): status close animation, 7 frames at
    // ~40 ms/frame, then back to the map.
    if (state_ == BattleState::StatusClose) {
        std::uint32_t elapsed = nowMs - statusCloseStartMs_;
        int frame = static_cast<int>(elapsed / 40);
        if (frame > 6) {
            state_ = BattleState::Map;
            animDirty_ = true;
            return;
        }
        if (frame != statusCloseFrame_) {
            statusCloseFrame_ = frame;
            animDirty_ = true;
        }
    }
    // Walk steps: one tile every ~280 ms; the sprite
    // interpolates pixel-by-pixel across the tile.
    // (Measured from the original burst t17-orig-walk/times.log:
    // 3 tiles take ~1.0-1.3 s -- t~0.5 s past (8,14), t~0.78 s at
    // (9,14), t~1.0-1.3 s at (10,14) -- so a step is ~280 ms.
    // CORRECTION 2026-12-09 (reaudit): the earlier comment here
    // claimed "3 tiles in <0.33 s, so a step is ~100 ms"; that
    // contradicted our own burst frames (at t=0.333 s the hero
    // was still mid-walk, the p2 boxes only appear in the
    // t=1.299 s frame). 280 ms is the calibrated value.)
    if (state_ != BattleState::Walking || walkUnit_ < 0) return;
    if (walkIdx_ >= walkPath_.size()) {
        // Path exhausted (should not happen: finishWalk below
        // handles it). Guard: enter p2.
        finishWalk();
        return;
    }
    std::uint32_t elapsed = nowMs - walkStepStartMs_;
    if (elapsed >= 280) {
        // Step complete: land on the next tile.
        const auto& dest = walkPath_[walkIdx_];
        units_[static_cast<std::size_t>(walkUnit_)].x = dest.first;
        units_[static_cast<std::size_t>(walkUnit_)].y = dest.second;
        ++walkIdx_;
        syncMapUnits();
        // Clear the pixel offset (the unit is on the tile now).
        mapUnits_[static_cast<std::size_t>(walkUnit_)].px = 0;
        mapUnits_[static_cast<std::size_t>(walkUnit_)].py = 0;
        rebuildSprites();
        animDirty_ = true;
        if (walkIdx_ >= walkPath_.size()) {
            finishWalk();
            return;
        }
        walkStepStartMs_ = nowMs;
        return;
    }
    // Mid-step: interpolate the pixel offset from the current tile
    // toward the next tile (0..24 px over the step).
    const auto& dest = walkPath_[walkIdx_];
    const BattleUnit& u = units_[static_cast<std::size_t>(walkUnit_)];
    int dx = (dest.first - u.x) * 24;
    int dy = (dest.second - u.y) * 24;
    int px = static_cast<int>(dx * static_cast<int>(elapsed) / 280);
    int py = static_cast<int>(dy * static_cast<int>(elapsed) / 280);
    MapUnit& mu = mapUnits_[static_cast<std::size_t>(walkUnit_)];
    if (mu.px != px || mu.py != py) {
        mu.px = px;
        mu.py = py;
        rebuildSprites();
        animDirty_ = true;
    }
}

void Battle::finishWalk() {
    // The walk is done: the unit stands on the destination tile.
    // Enter p2 mode 1 (Case C) and log the line the drivers wait
    // for ("p1 Return -> walk -> p2").
    int unit = walkUnit_;
    int ox = p1OriginX_, oy = p1OriginY_;
    walkUnit_ = -1;
    walkPath_.clear();
    walkIdx_ = 0;
    enterP2(unit, 1, ox, oy);
    pendingLog_ = "p1 Return -> walk -> p2 (case C, unit " +
                  std::to_string(unit) + ")";
}

void Battle::computeP2Flags() {
    if (p2Unit_ < 0 || p2Unit_ >= static_cast<int>(units_.size())) {
        p2Flags_[0] = p2Flags_[1] = p2Flags_[2] = false;
        return;
    }
    const BattleUnit& u = units_[static_cast<std::size_t>(p2Unit_)];
    // flags[0] attack: disabled iff no weapon OR target count 0
    // (the only two writes in FUN_00018d8c, verified 2026-12-03).
    p2Flags_[0] =
        u.weaponId >= 0 &&
        !attackTargets(p2Unit_, u.x, u.y).empty();
    // flags[1] magic: disabled iff no spells (byte 0x27 is 0 for
    // all live units, so no silence check is needed here).
    p2Flags_[1] = u.hasSpells;
    // flags[2] item: disabled iff no carried items (1b8a6 count).
    p2Flags_[2] = u.hasItems;
}

int Battle::itemCount(int unitIdx) const {
    if (unitIdx < 0 || unitIdx >= static_cast<int>(units_.size()))
        return 0;
    int n = 0;
    for (const auto& it : units_[static_cast<std::size_t>(unitIdx)].items)
        if (it.id >= 0) ++n;
    return n;
}

bool Battle::adjacentAlly(int unitIdx) const {
    if (unitIdx < 0 || unitIdx >= static_cast<int>(units_.size()))
        return false;
    const BattleUnit& u = units_[static_cast<std::size_t>(unitIdx)];
    static const int kDir[4][2] = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};
    for (const auto& d : kDir) {
        for (std::size_t i = 0; i < units_.size(); ++i) {
            if (static_cast<int>(i) == unitIdx) continue;
            const BattleUnit& v = units_[i];
            if (!v.isEnemy && v.x == u.x + d[0] && v.y == u.y + d[1])
                return true;
        }
    }
    return false;
}

void Battle::computeItemFlags() {
    // T17-fix (audit NC 5): item submenu flags (0x1bbdc, flags
    // table DS:0x3f32). USE / EQUIP / DISCARD are enabled iff the
    // unit carries an item (0x1b8a6 count > 0); GIVE is enabled
    // iff an adjacent friendly exists (0x14818 pre-check: range 1,
    // minDist 1, faction 3). In the first battle the hero stands
    // alone, so GIVE is disabled and the initial selection is USE.
    bool has = itemCount(itemUnit_) > 0;
    itemFlags_[0] = has;                            // USE
    itemFlags_[1] = has && adjacentAlly(itemUnit_);  // GIVE
    itemFlags_[2] = has;                            // EQUIP
    itemFlags_[3] = has;                            // DISCARD
}

void Battle::enterItemMenu() {
    // T17-fix (audit NC 5): p2 item submenu (0x1bbdc). Same four
    // box positions as p2 (menuBoxPos, cursor still on the unit
    // tile), same 4-frame spread (0x1741c) and blink as p2.
    // A fresh submenu session owns no pick: clear any stale
    // picked slot / pending USE left by an abandoned pick, so a
    // later attack TargetSelect cannot take the GIVE branch.
    pickedItemSlot_ = -1;
    itemUsePending_ = false;
    itemUnit_ = p2Unit_;
    computeItemFlags();
    itemSelected_ = -1;
    for (int slot = 0; slot < 4; ++slot) {
        if (itemFlags_[slot]) {
            itemSelected_ = slot;
            break;
        }
    }
    if (itemSelected_ < 0) itemSelected_ = 0;
    itemSpread_ = 0;
    itemSpreadStartMs_ = lastTickMs_;
    state_ = BattleState::ItemMenu;
}

void Battle::enterItemPicker(int mode) {
    // T17-fix (audit NC 5): item picker (0x1b932). mode 1 = USE
    // pick, 0 = GIVE/DISCARD/EQUIP pick. Selected starts at 0.
    pickerMode_ = mode;
    pickerSel_ = 0;
    state_ = BattleState::ItemPicker;
}

void Battle::enterMagicMenu() {
    // T17-fix (audit NC 5): magic submenu (0x1cff0): the spell
    // table (3 cols x 4 rows) on the full status screen. The hero
    // has no spells in the first battle, so this state is not
    // reachable there; the render is the REA layout (§5 of the
    // item/magic report) with an empty table.
    magicSel_ = 0;
    state_ = BattleState::MagicMenu;
}

void Battle::enterOverview() {
    // T17-fix (audit NC 7): full-map overview (0x2000a). Any key
    // closes it. The blink phase starts at 7 (the measured
    // ov-open frames show the dots in both phases already).
    overviewPhase_ = 7;
    overviewStartMs_ = lastTickMs_;
    state_ = BattleState::Overview;
}

void Battle::enterStatusClose() {
    // T17-fix (audit NC 6): the 7-frame close animation of the
    // independent status window (0x17aed). The original's close
    // wipe (0x18409, 12 slots) was not captured frame-by-frame
    // (the measured close frames were already map frames); this
    // runs 7 frames at ~40 ms/frame over the status window rect
    // and then returns to the map. The frame count (7) is the
    // audited value; the wipe geometry is a calibration (see the
    // T17 record §9).
    statusCloseFrame_ = 0;
    statusCloseStartMs_ = lastTickMs_;
    state_ = BattleState::StatusClose;
}

void Battle::removeItemSlot(int unitIdx, int slot) {
    // T17-fix (audit NC 5): 0x1b8e7 -- remove the carried slot;
    // later slots shift forward, the last slot is marked empty.
    if (unitIdx < 0 || unitIdx >= static_cast<int>(units_.size()))
        return;
    BattleUnit& u = units_[static_cast<std::size_t>(unitIdx)];
    if (slot < 0 || slot >= static_cast<int>(u.items.size())) return;
    u.items.erase(u.items.begin() + slot);
    u.hasItems = itemCount(unitIdx) > 0;
}

void Battle::enterItemTargetSelect() {
    // T17-fix (audit NC 5): after a USE pick of a usable item
    // (herb), the original selects a target (0x14818, minR =
    // class+0x10, maxR = class+0x12, mode = class+0x15). For the
    // herb (type 5, minR 1, maxR 0, mode 1) the only target in
    // the first battle is the user himself; reuse the TargetSelect
    // state with the user as the single target.
    if (itemUnit_ < 0) return;
    targets_.clear();
    targets_.push_back(itemUnit_);
    targetSel_ = 0;
    const BattleUnit& u = units_[static_cast<std::size_t>(itemUnit_)];
    view_.setCursor(u.x, u.y);
    itemUsePending_ = true;
    state_ = BattleState::TargetSelect;
}

CombatResult Battle::resolveCombat(int attackerIdx, int targetIdx) {
    CombatResult r;
    r.attackerIdx = attackerIdx;
    r.targetIdx = targetIdx;
    BattleUnit& att = units_[static_cast<std::size_t>(attackerIdx)];
    BattleUnit& tgt = units_[static_cast<std::size_t>(targetIdx)];
    int attCat = terrainCategoryAt(att.x, att.y);
    int defCat = terrainCategoryAt(tgt.x, tgt.y);
    DamageResult d = calcDamage(att, tgt, attCat, defCat, rng_);
    r.hit = d.hit;
    r.crit = d.crit;
    r.damage = d.damage;
    if (d.hit) tgt.hp = d.targetHpAfter;
    bool targetDead = (tgt.hp <= 0);
    // Double attack (FUN_0002e2b0): 3% after a hit, only while
    // the target survives.
    if (d.hit && !targetDead && rng_.next() % 100 < 3) {
        r.doubleAttack = true;
        DamageResult d2 = calcDamage(att, tgt, attCat, defCat, rng_);
        if (d2.hit) {
            r.damage += d2.damage;
            tgt.hp = d2.targetHpAfter;
        }
        targetDead = (tgt.hp <= 0);
    }
    r.targetHpAfter = targetDead ? 0 : tgt.hp;
    // Counterattack (FUN_0001f0dc): target alive, byte 0x26 == 0
    // (true for all live units), Manhattan distance exactly 1,
    // target weapon min range == 1. Single strike, no further
    // counter (the original's 2ebe1 flow counters once).
    bool attackerDead = false;
    if (!targetDead) {
        int dist = std::abs(att.x - tgt.x) + std::abs(att.y - tgt.y);
        if (dist == 1 && tgt.weaponId >= 0 && tgt.weaponMinR == 1) {
            r.countered = true;
            DamageResult c = calcDamage(tgt, att, defCat, attCat, rng_);
            r.counterDamage = c.damage;
            if (c.hit) att.hp = c.targetHpAfter;
            attackerDead = (att.hp <= 0);
        }
    }
    r.killed = targetDead;
    r.attackerHpAfter = attackerDead ? 0 : att.hp;
    // HUD numbers track HP (enemy number = HP assumption).
    if (tgt.isEnemy) tgt.number = r.targetHpAfter;
    if (att.isEnemy) att.number = r.attackerHpAfter;
    if (!attackerDead) att.acted = true;
    // Remove the dead (descending index order, units_ and the
    // map mirror together).
    std::vector<int> dead;
    if (targetDead) dead.push_back(targetIdx);
    if (attackerDead) dead.push_back(attackerIdx);
    std::sort(dead.begin(), dead.end(), std::greater<int>());
    for (int idx : dead) {
        units_.erase(units_.begin() + idx);
        mapUnits_.erase(mapUnits_.begin() + idx);
    }
    syncMapUnits();
    r.rngStateAfter = rng_.state();
    lastCombat_ = r;
    hasLastCombat_ = true;
    selectedUnit_ = -1;
    statusUnit_ = -1;
    p2Unit_ = -1;
    targets_.clear();
    // T5: a kill can end the battle (last enemy -> Victory, last
    // friendly -> Defeat); the caller checks result().
    checkBattleEnd();
    return r;
}

// --- F7 enemy-AI transliteration (2026-12-03) -----------------
// Literal C++ port of analysis/enemyai-sim-2026-12-03.py (which
// is itself a literal transliteration of the original engine;
// see verification/f7-battle/F7-ENEMY-AI-2026-12-03.md).
// The old greedy-south advanceEnemies is deleted: it scored
// 6/16 turn-3 tiles; this engine scores 16/16 in the
// L-surviving branch (seeds 8, 16 in the sim).

void Battle::AiBuf::reset() {
    for (int y = 0; y < 20; ++y)
        for (int x = 0; x < 20; ++x) {
            rem[y][x] = -1;
            flg[y][x] = 0;
            dirc[y][x] = 0;
        }
}

void Battle::aiBufMarkOpposing(AiBuf& buf, int param) const {
    for (const auto& u : units_) {
        bool opposing = (param == 0) ? !u.isEnemy : u.isEnemy;
        if (!opposing) continue;
        int x = u.x, y = u.y;
        if (x != 0) buf.flg[y][x - 1] |= 0x80;
        if (y != 0) buf.flg[y - 1][x] |= 0x80;
        if (x < 19) buf.flg[y][x + 1] |= 0x80;
        if (y < 19) buf.flg[y + 1][x] |= 0x80;
        buf.flg[y][x] |= 0x40;
    }
}

void Battle::aiBufExcludeSame(AiBuf& buf, int moverIdx,
                              int param) const {
    for (std::size_t i = 0; i < units_.size(); ++i) {
        if (static_cast<int>(i) == moverIdx) continue;
        const BattleUnit& u = units_[i];
        bool same = (param == 0) ? u.isEnemy : !u.isEnemy;
        if (same) buf.rem[u.y][u.x] = -1;
    }
}

void Battle::aiFlood(AiBuf& buf, int mvrecIdx, int sx, int sy,
                     int budget) const {
    // Dijkstra over movement cost; the final remaining values
    // equal the original's max-remaining fixpoint (strictly
    // greater remaining wins, so minimal cost wins). 0x40
    // tiles are blocked; 0x80 tiles get remaining 0 and are
    // never expanded (except the start tile, seeded directly).
    std::map<std::pair<int, int>, int> cost;
    using Node = std::pair<int, std::pair<int, int>>;
    std::priority_queue<Node, std::vector<Node>, std::greater<Node>> pq;
    cost[{sx, sy}] = 0;
    pq.push({0, {sx, sy}});
    buf.rem[sy][sx] = budget;
    static const int kD[4][2] = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};
    while (!pq.empty()) {
        auto [c, tile] = pq.top();
        pq.pop();
        auto it = cost.find(tile);
        if (it == cost.end() || it->second != c) continue;
        int x = tile.first, y = tile.second;
        if ((buf.flg[y][x] & 0x80) && !(x == sx && y == sy)) continue;
        if (c >= budget) continue;
        for (const auto& d : kD) {
            int nx = x + d[0], ny = y + d[1];
            if (nx < 0 || nx >= 20 || ny < 0 || ny >= 20) continue;
            if (view_.tileFrame(nx, ny) < 0) continue;
            if (buf.flg[ny][nx] & 0x40) continue;
            int nc = c + moveCost(mvrecIdx, terrainCategoryAt(nx, ny));
            if (nc > budget) continue;
            auto jt = cost.find({nx, ny});
            if (jt != cost.end() && jt->second <= nc) continue;
            cost[{nx, ny}] = nc;
            buf.rem[ny][nx] =
                (buf.flg[ny][nx] & 0x80) ? 0 : budget - nc;
            pq.push({nc, {nx, ny}});
        }
    }
}

std::vector<std::pair<int, int>> Battle::aiEnumTiles(
    const AiBuf& buf) const {
    std::vector<std::pair<int, int>> out;
    for (int y = 0; y < 20; ++y)
        for (int x = 0; x < 20; ++x)
            if (buf.rem[y][x] != -1) out.push_back({x, y});
    return out;
}

std::vector<int> Battle::aiCountTargets(int x, int y, int range,
                                        int minR, int facFlag) const {
    AiBuf buf;
    buf.reset();
    aiFlood(buf, 0, x, y, range);
    if (minR != 0) {
        for (int yy = 0; yy < 20; ++yy)
            for (int xx = 0; xx < 20; ++xx)
                if (std::abs(xx - x) + std::abs(yy - y) < minR)
                    buf.rem[yy][xx] = -1;
    }
    std::vector<int> out;
    for (std::size_t i = 0; i < units_.size(); ++i) {
        const BattleUnit& u = units_[i];
        if (buf.rem[u.y][u.x] == -1) continue;
        bool match = false;
        if (facFlag == 0) match = u.isEnemy;       // fac == 0
        else if (facFlag == 1) match = !u.isEnemy;  // fac != 0
        else if (facFlag == 2) match = false;       // fac == 1 (NPC)
        else if (facFlag == 3) match = !u.isEnemy;  // fac == 2
        if (match) out.push_back(static_cast<int>(i));
    }
    return out;
}

int Battle::aiF1f183(int idx) const {
    const BattleUnit& u = units_[static_cast<std::size_t>(idx)];
    if (u.cls == 0x1c) return 0;
    if (u.mvrec == 0x13 || u.b1f == 4 || u.b1f == 5) return 1;
    return 0;
}

int Battle::aiMoveRec(int idx) const {
    const BattleUnit& u = units_[static_cast<std::size_t>(idx)];
    int m = aiF1f183(idx) ? 0x13 : u.mvrec;
    if (u.cls == 0x1c) m = 1;
    return m;
}

int Battle::aiDebe(int tgtIdx, int x, int y) const {
    const BattleUnit& t = units_[static_cast<std::size_t>(tgtIdx)];
    if (t.b26 != 0) return -1;
    if (std::abs(x - t.x) + std::abs(y - t.y) != 1) return -1;
    if (t.weaponId < 0) return -1;
    if (t.weaponMinR > 1) return -1;
    return 1;
}

void Battle::aiEvalPhysical(int idx, int param2) {
    aiC43_ = aiC47_ = aiC4b_ = 0;
    aiC4f_ = 0;
    aiBestDmg_ = 0;
    const BattleUnit& u = units_[static_cast<std::size_t>(idx)];
    if (u.weaponId < 0) return;
    int minR = u.weaponMinR, maxR = u.weaponMaxR;
    int mvrec = aiMoveRec(idx);
    int flag = (param2 == 0) ? 1 : param2;
    AiBuf buf;
    buf.reset();
    aiBufMarkOpposing(buf, param2);
    aiFlood(buf, mvrec, u.x, u.y, u.mv);
    aiBufExcludeSame(buf, idx, param2);
    std::vector<std::pair<int, int>> tiles = aiEnumTiles(buf);
    for (const auto& t : tiles) {
        int tx = t.first, ty = t.second;
        std::vector<int> lst =
            aiCountTargets(tx, ty, maxR, minR, flag);
        for (int ti : lst) {
            const BattleUnit& tgt =
                units_[static_cast<std::size_t>(ti)];
            int d = u.ap - tgt.dp;
            int cls = (d < 3) ? 0 : 8;
            if (tgt.hp < d) {
                d *= 2;
                cls = 0x12;
            }
            if (aiDebe(ti, tx, ty) == 1) d += (u.dp - tgt.ap);
            if (tgt.cls == 0) {
                // (d*3)/2 with floor division (d may be < 0;
                // C++ truncates toward zero, the original
                // floors). Only reachable for a negative d,
                // which never wins a best update (bestDmg_
                // starts at 0), but keep it exact anyway.
                int dd = d * 3;
                d = (dd >= 0) ? dd / 2 : -((-dd + 1) / 2);
            }
            if (aiC4f_ < cls ||
                (cls == aiC4f_ && aiBestDmg_ < d)) {
                aiC43_ = tx;
                aiC47_ = ty;
                aiC4b_ = ti;
                aiC4f_ = cls;
                aiBestDmg_ = d;
            }
        }
    }
}

int Battle::aiSpellScore(int sid, const std::vector<int>& targets) {
    if (sid < 0 || sid >= 40) return 0;
    const SpellRec& rec = kSpellRecs[sid];
    int total = 0;
    if (sid < 0xd) {
        for (int ti : targets) {
            const BattleUnit& t =
                units_[static_cast<std::size_t>(ti)];
            if (sid < 10 || aiF1f183(ti) == 0) {
                int s = (t.hp < rec.power) ? 0x18 : 8;
                if (t.cls == 0) {
                    // Hero as spell target: score =
                    // ROUND(37af4()), a random float in [0,24].
                    // Never happens in turns 1-2 (the hero is
                    // out of spell range), but the draw is part
                    // of the original's RNG stream when it does.
                    s = static_cast<int>(
                        std::round(rng_.next() / 65535.0 * 24));
                }
                total += s;
            }
        }
    } else if (sid < 0x11) {
        for (int ti : targets) {
            const BattleUnit& t =
                units_[static_cast<std::size_t>(ti)];
            int s = 0;
            if (t.hp < t.maxHp / 3) s = 8;
            else if (t.hp < t.maxHp / 2) s = 3;
            if (t.aiByte & 1) s <<= 1;
            total += s;
        }
    } else if (sid == 0x14) {
        for (int ti : targets)
            if (units_[static_cast<std::size_t>(ti)].b25 != 0)
                total += 6;
    } else if (sid == 0x15) {
        for (int ti : targets)
            if (units_[static_cast<std::size_t>(ti)].b26 != 0)
                total += 6;
    }
    return total;
}

void Battle::aiEvalSpells(int idx, int param2) {
    aiC23_ = 0;
    aiC27_ = aiC2b_ = aiC2f_ = 0;
    aiC23Pow_ = 0;
    const BattleUnit& u = units_[static_cast<std::size_t>(idx)];
    if (u.spells.empty() || u.b27 != 0) return;
    for (int sid : u.spells) {
        if (sid < 0 || sid >= 40) continue;
        const SpellRec& rec = kSpellRecs[sid];
        if (rec.mp > u.mp) continue;
        AiBuf buf;
        buf.reset();
        aiFlood(buf, 0, u.x, u.y, rec.budget);
        std::vector<std::pair<int, int>> tiles = aiEnumTiles(buf);
        for (const auto& t : tiles) {
            int tx = t.first, ty = t.second;
            int fac = (param2 == 0) ? (rec.faction == 0 ? 1 : 0)
                                    : rec.faction;
            std::vector<int> lst =
                aiCountTargets(tx, ty, rec.range, 0, fac);
            if (!lst.empty()) {
                int sc = aiSpellScore(sid, lst);
                if (aiC23_ < sc ||
                    (sc == aiC23_ && aiC23Pow_ < rec.power)) {
                    aiC27_ = tx;
                    aiC2b_ = ty;
                    aiC2f_ = sid;
                    aiC23Pow_ = rec.power;
                    aiC23_ = sc;
                }
            }
        }
    }
}

void Battle::aiEvalItems(int idx, int param2) {
    (void)idx;
    (void)param2;
    // 1567e is gated by item record byte 0xd != 0; every
    // carried item record in chapter 3 (ids 1, 0x84, 0x85,
    // 0x35, 0xa5) has byte 0xd == 0 (verified from the EXE),
    // so 3c33 is always 0 for chapter-3 enemies.
    aiC33_ = 0;
}

int Battle::aiSpellNominal(int power, int targetMvrec) const {
    if (targetMvrec < 1 || targetMvrec > 28) return (power * 10) / 10;
    return (power * kSpellFactor[targetMvrec - 1]) / 10;
}

int Battle::aiSpellActual(int nominal) {
    // 1c81f: (D0*9)/10 + ((rng%100)*D0)/1000. The second RNG
    // draw per hit spell is part of the RNG stream: a hit
    // spell consumes TWO draws (hit roll + damage roll).
    return (nominal * 9) / 10 +
           ((rng_.next() % 100) * nominal) / 1000;
}

bool Battle::aiExecCast(int idx, int param2) {
    int sid = aiC2f_;
    if (sid < 0 || sid >= 40) return false;
    const SpellRec& rec = kSpellRecs[sid];
    if (aiC23_ < 6) return false;
    int fac = (param2 == 0) ? (rec.faction == 0 ? 1 : 0)
                            : rec.faction;
    std::vector<int> lst =
        aiCountTargets(aiC27_, aiC2b_, rec.range, 0, fac);
    std::vector<int> tgtSaves;
    for (int ti : lst)
        tgtSaves.push_back(
            units_[static_cast<std::size_t>(ti)].saveIdx);
    int casterSave = units_[static_cast<std::size_t>(idx)].saveIdx;
    std::printf("enemy cast: unit %d spell %d from (%d,%d) "
                "targets %d\n",
                casterSave, sid, aiC27_, aiC2b_,
                static_cast<int>(lst.size()));
    if (sid < 10) {
        // 2ff01 -> 1c75e -> 1c81f per target. The caster does
        // NOT move (only the cursor moves, via 12cea).
        for (int ts : tgtSaves) {
            int ti = aiUnitIndexBySaveIdx(ts);
            if (ti < 0) continue;
            if (rng_.next() % 100 <
                static_cast<unsigned>(rec.hit)) {
                int d0 = aiSpellNominal(
                    rec.power,
                    units_[static_cast<std::size_t>(ti)].mvrec);
                int dmg = aiSpellActual(d0);
                BattleUnit& t = units_[static_cast<std::size_t>(ti)];
                t.hp = std::max(0, t.hp - dmg);
                std::printf("enemy spell hit: target unit %d "
                            "damage %d hp %d\n",
                            ts, dmg, t.hp);
                if (t.hp == 0) {
                    units_.erase(units_.begin() + ti);
                    mapUnits_.erase(mapUnits_.begin() + ti);
                }
            } else {
                std::printf("enemy spell miss: target unit %d\n",
                            ts);
            }
        }
        int ci = aiUnitIndexBySaveIdx(casterSave);
        if (ci >= 0)
            units_[static_cast<std::size_t>(ci)].mp -= rec.mp;
        syncMapUnits();
    }
    // sid >= 10 (heal/status): dispatched via table[0x1d01]
    // in the original, NOT transliterated here (the sim does
    // the same). Unreachable in chapter-3 turns 1-2: heal
    // scores are 0 while every enemy is at full HP, and a
    // single counterattack cannot push a soldier below
    // maxHp/3 (70 - 43 = 27 > 23).
    return true;
}

void Battle::aiExecAttack(int idx, int param2) {
    int tx = aiC43_, ty = aiC47_, tgt = aiC4b_;
    aiMoveTo(idx, tx, ty, param2);
    int attSave = units_[static_cast<std::size_t>(idx)].saveIdx;
    int tgtSave = units_[static_cast<std::size_t>(tgt)].saveIdx;
    std::printf("enemy attack: unit %d -> (%d,%d) target unit %d\n",
                attSave, tx, ty, tgtSave);
    CombatResult r = resolveCombat(idx, tgt);
    std::printf("enemy-phase combat: attacker=%d target=%d hit=%d "
                "crit=%d double=%d damage=%d killed=%d "
                "countered=%d counterDamage=%d targetHp=%d "
                "attackerHp=%d rngState=0x%04x\n",
                attSave, tgtSave, r.hit ? 1 : 0, r.crit ? 1 : 0,
                r.doubleAttack ? 1 : 0, r.damage, r.killed ? 1 : 0,
                r.countered ? 1 : 0, r.counterDamage,
                r.targetHpAfter, r.attackerHpAfter, r.rngStateAfter);
}

bool Battle::aiActInPlace(int idx, int param2) {
    aiEvalPhysical(idx, param2);
    aiEvalSpells(idx, param2);
    aiEvalItems(idx, param2);
    int c4f = aiC4f_, c23 = aiC23_, c33 = aiC33_;
    if (c4f < 6 && c23 < 6 && c33 < 6) return false;
    const BattleUnit& u = units_[static_cast<std::size_t>(idx)];
    int ai40 = u.aiByte & 0x40;
    if (c4f <= c23 || c4f <= c33) {
        if (c4f == c23 && c33 < c4f) {
            const SpellRec& rec = kSpellRecs[aiC2f_];
            if (aiC2f_ < 0xb) {
                int tgtDp =
                    units_[static_cast<std::size_t>(aiC4b_)].dp;
                if ((u.ap - tgtDp) <= rec.power) {
                    aiExecCast(idx, param2);
                    return true;
                }
            } else if (ai40 == 0) {
                aiExecCast(idx, param2);
                return true;
            }
        } else {
            if (c4f != c33 || c4f <= c23) {
                if (c23 <= c4f || c23 < c33) {
                    if (c33 <= c4f) return true;
                    if (c23 < c33) return true;
                    return true;
                }
                aiExecCast(idx, param2);
                return true;
            }
            if (ai40 == 0) return true;
        }
    }
    aiExecAttack(idx, param2);
    return true;
}

int Battle::aiDfsDirCount(const AiDfs& st) const {
    int prev = 0xFF, n = 0;
    for (const auto& e : st.stack) {
        if (e[2] != prev) ++n;
        prev = e[2];
    }
    return n << 2;
}

bool Battle::aiDfsStepOk(AiBuf& buf, int mvrecIdx, int tx, int ty,
                         int mode, AiDfs& st, int nx, int ny,
                         int curRem, int& newRem) {
    int cost = moveCost(mvrecIdx, terrainCategoryAt(nx, ny));
    if (curRem < cost) return false;
    int nw = curRem - cost;
    int stored = buf.rem[ny][nx];
    if (nw < stored) return false;
    if (nw == stored) {
        if (mode != 1) return false;
        int cnt = aiDfsDirCount(st);
        if (cnt <= buf.dirc[ny][nx]) return false;
        buf.dirc[ny][nx] = cnt;
    } else {
        buf.dirc[ny][nx] = aiDfsDirCount(st);
    }
    if (mode == 2) {
        buf.rem[ny][nx] = nw;
        if (buf.flg[ny][nx] & 0x40) {
            st.last40 = {nx, ny};
            st.hasLast40 = true;
            st.bestLen = 1;
        }
        newRem = nw;
        return true;
    }
    if (buf.flg[ny][nx] & 0x40) return false;
    if (buf.flg[ny][nx] & 0x80) nw = 0;
    buf.rem[ny][nx] = nw;
    int depth = static_cast<int>(st.stack.size());
    if (nx == tx && ny == ty && depth <= st.bestLen && depth != 0) {
        st.bestLen = depth;
        st.path.clear();
        for (const auto& e : st.stack) st.path.push_back(e[2]);
    }
    newRem = nw;
    return true;
}

void Battle::aiDfsRecurse(AiBuf& buf, int mvrecIdx, int tx, int ty,
                          int mode, AiDfs& st) {
    // Direction order E(3), W(1), S(0), N(2).
    static const int kDirs[4][3] = {{1, 0, 3},
                                    {-1, 0, 1},
                                    {0, 1, 0},
                                    {0, -1, 2}};
    int x = st.stack.back()[0], y = st.stack.back()[1];
    int rem = st.stack.back()[3];
    for (const auto& d : kDirs) {
        int nx = x + d[0], ny = y + d[1];
        if (nx < 0 || nx >= 20 || ny < 0 || ny >= 20) continue;
        st.stack.back()[2] = d[2];
        int newRem = rem;
        if (!aiDfsStepOk(buf, mvrecIdx, tx, ty, mode, st, nx, ny,
                         rem, newRem))
            continue;
        st.stack.push_back({nx, ny, 3, newRem});
        aiDfsRecurse(buf, mvrecIdx, tx, ty, mode, st);
        st.stack.pop_back();
    }
}

int Battle::aiDfsRun(AiBuf& buf, int mvrecIdx, int sx, int sy,
                     int budget, int tx, int ty, int mode,
                     AiDfs& out) {
    out = AiDfs();
    if (sx == tx && sy == ty) return 0;  // 4e751 comma quirk
    buf.rem[sy][sx] = budget;
    out.stack.push_back({sx, sy, 3, budget});
    aiDfsRecurse(buf, mvrecIdx, tx, ty, mode, out);
    return out.bestLen;
}

bool Battle::aiMoveTo(int idx, int tx, int ty, int param4) {
    const BattleUnit& u = units_[static_cast<std::size_t>(idx)];
    int mvrec = aiMoveRec(idx);
    int sx = u.x, sy = u.y;
    int mv = u.mv;
    AiBuf buf;
    buf.reset();
    aiBufMarkOpposing(buf, param4);
    AiDfs d;
    int ln = aiDfsRun(buf, mvrec, sx, sy, mv, tx, ty, 0, d);
    if (ln == 0xFF) {
        // Stage B: DFS mode 1, budget 28, on a CLEAN buffer
        // (no opposing marks); the farthest MV-reachable tile
        // along that path becomes the new target.
        AiBuf bufB;
        bufB.reset();
        AiDfs d2;
        int ln2 = aiDfsRun(bufB, mvrec, sx, sy, 0x1c, tx, ty, 1, d2);
        if (ln2 != 0xFF) {
            AiBuf bufF;
            bufF.reset();
            aiBufMarkOpposing(bufF, param4);
            aiFlood(bufF, mvrec, sx, sy, mv);
            int nx = tx, ny = ty;
            int cx = sx, cy = sy;
            for (int dir : d2.path) {
                if (dir == 0) cy += 1;
                else if (dir == 1) cx -= 1;
                else if (dir == 2) cy -= 1;
                else cx += 1;
                if (cx >= 0 && cx < 20 && cy >= 0 && cy < 20 &&
                    bufF.rem[cy][cx] != -1) {
                    nx = cx;
                    ny = cy;
                }
            }
            tx = nx;
            ty = ny;
        }
    }
    // Stage C (always runs): flood MV, exclude same-side tiles,
    // pick the reachable tile minimising Manhattan distance to
    // the target (tie-break minimise ||dx|-|dy||, first in
    // row-major order wins), DFS mode 0 to it and walk.
    AiBuf bufC;
    bufC.reset();
    aiBufMarkOpposing(bufC, param4);
    aiFlood(bufC, mvrec, sx, sy, mv);
    aiBufExcludeSame(bufC, idx, param4);
    std::vector<std::pair<int, int>> tiles = aiEnumTiles(bufC);
    std::pair<int, int> best = {tx, ty};
    int bestM = 0xFF, bestT = 0xFF;
    for (const auto& t : tiles) {
        int cx = t.first, cy = t.second;
        int m = std::abs(cx - tx) + std::abs(cy - ty);
        int tt = std::abs(std::abs(cx - tx) - std::abs(cy - ty));
        if (m < bestM || (m == bestM && tt < bestT)) {
            bestM = m;
            bestT = tt;
            best = {cx, cy};
        }
    }
    AiBuf bufD;
    bufD.reset();
    aiBufMarkOpposing(bufD, param4);
    AiDfs d3;
    int ln3 = aiDfsRun(bufD, mvrec, sx, sy, mv, best.first,
                       best.second, 0, d3);
    bufD.reset();
    if (ln3 != 0 && ln3 != 0xFF) {
        units_[static_cast<std::size_t>(idx)].x = best.first;
        units_[static_cast<std::size_t>(idx)].y = best.second;
        syncMapUnits();
    } else if (ln3 == 0xFF) {
        std::printf("WARN 14b78: DFS to chosen tile (%d,%d) "
                    "failed for unit %d\n",
                    best.first, best.second,
                    units_[static_cast<std::size_t>(idx)].saveIdx);
    }
    return true;  // 14b78 return value is the free() leftover
    // EAX; empirically nonzero, unobservable in turns 1-2.
}

bool Battle::aiMoveNearestDfs(int idx, int param2) {
    const BattleUnit& u = units_[static_cast<std::size_t>(idx)];
    int mvrec = aiMoveRec(idx);
    AiBuf buf;
    buf.reset();
    aiBufMarkOpposing(buf, param2);
    AiDfs d;
    int ln = aiDfsRun(buf, mvrec, u.x, u.y, 0x1c, 0, 0, 2, d);
    buf.reset();
    if (ln == 0xFF) return false;
    if (!d.hasLast40) return false;
    int fx = d.last40.first, fy = d.last40.second;
    if (fx == u.x && fy == u.y) return false;
    return aiMoveTo(idx, fx, fy, param2);
}

bool Battle::aiMoveNearestManhattan(int idx, int param2) {
    const BattleUnit& u = units_[static_cast<std::size_t>(idx)];
    // NOTE (divergence, L-dead branches only): the original
    // scans ALL units with no alive check, so a dead unit's
    // tile could win here; the port erases dead units, so
    // they are simply absent. Only observable after a
    // friendly already died mid-phase.
    std::pair<int, int> best{-1, -1};
    int bestD = 0xFFFF;
    bool found = false;
    for (const auto& t : units_) {
        bool opposing = (param2 == 0) ? !t.isEnemy : t.isEnemy;
        if (!opposing) continue;
        int dd = std::abs(u.x - t.x) + std::abs(u.y - t.y);
        if (dd < bestD) {
            bestD = dd;
            best = {t.x, t.y};
            found = true;
        }
    }
    if (!found) return false;
    if (best.first == u.x && best.second == u.y) return false;
    return aiMoveTo(idx, best.first, best.second, param2);
}

bool Battle::aiRegen(int idx) {
    BattleUnit& u = units_[static_cast<std::size_t>(idx)];
    if (u.hp < u.maxHp && u.b25 == 0 && u.b26 == 0) {
        u.hp = std::min(u.maxHp, u.hp + u.maxHp / 5);
        if (u.isEnemy) u.number = u.hp;
        syncMapUnits();
        return true;
    }
    return false;
}

int Battle::aiUnitIndexBySaveIdx(int saveIdx) const {
    for (std::size_t i = 0; i < units_.size(); ++i)
        if (units_[i].saveIdx == saveIdx) return static_cast<int>(i);
    return -1;
}

void Battle::aiDispatch(int idx, int param2) {
    if (idx < 0 || idx >= static_cast<int>(units_.size())) return;
    int save = units_[static_cast<std::size_t>(idx)].saveIdx;
    // 13a9f gate (unit[5] & 5 != 0): vacuous in chapter 3 --
    // every live unit's save byte 5 is 0 (verified from the
    // save); dead units are not in units_ at all.
    int mode = units_[static_cast<std::size_t>(idx)].aiByte & 0xf;
    if (mode != 0) {
        std::printf("enemy ai: unit %d mode %d not transliterated, "
                    "skip\n",
                    save, mode);
        return;
    }
    bool acted = aiActInPlace(idx, param2);
    int cur = aiUnitIndexBySaveIdx(save);
    if (cur < 0) return;  // died by counterattack in own attack
    if (!acted) {
        if (!aiMoveNearestDfs(cur, param2)) {
            cur = aiUnitIndexBySaveIdx(save);
            if (cur < 0) return;
            if (!aiMoveNearestManhattan(cur, param2)) {
                cur = aiUnitIndexBySaveIdx(save);
                if (cur < 0) return;
                aiRegen(cur);
            }
        }
    }
    // Tail (13a44/13512/134e4/11cac): mark acted, redraw.
    cur = aiUnitIndexBySaveIdx(save);
    if (cur >= 0)
        units_[static_cast<std::size_t>(cur)].acted = true;
}

void Battle::aiEnemyPhase() {
    // Pass 1: evaluate spells/items; act at once if 3c23 > 5
    // or 3c33 > 5. (The re-evaluation inside aiDispatch is
    // literal: the original evaluates again in 14ef0.)
    // fd2-4 task 18: the range is 0-63, not 7-23. In the X3 table
    // the friendlies are save 0-6 and the enemies 7-23, so 7-23
    // was "all enemies" there; in the 12-unit opening table the
    // enemies are save 4-11, and the original's north/south
    // soldiers ACT from T1 (T18-INVESTIGATION.md §2) -- the old
    // 7-23 range left the opening soldiers standing still, a
    // divergence from the original. And the final wave spawns at
    // saveIdx 24-32 in a live battle (12 opening + 4 s3 + 4 SE +
    // 4 north = 24 units before it), so 0-23 would leave the
    // whole live final wave stationary -- the original's final
    // wave fights (S1 battle 125). The loop already skips
    // non-enemies and missing saveIdx, so 0-63 is safe for X3
    // too (save 0-23 there are the only units). Disappeared
    // units never act.
    for (int save = 0; save <= 63; ++save) {
        int i = aiUnitIndexBySaveIdx(save);
        if (i < 0) continue;
        const BattleUnit& u = units_[static_cast<std::size_t>(i)];
        if (!u.isEnemy || u.acted || u.b26 != 0 || u.disappeared)
            continue;
        aiEvalSpells(i, 0);
        aiEvalItems(i, 0);
        if (aiC23_ > 5 || aiC33_ > 5) aiDispatch(i, 0);
    }
    // Pass 2: every remaining enemy acts, save order.
    for (int save = 0; save <= 63; ++save) {
        int i = aiUnitIndexBySaveIdx(save);
        if (i < 0) continue;
        const BattleUnit& u = units_[static_cast<std::size_t>(i)];
        if (!u.isEnemy || u.acted || u.b26 != 0 || u.disappeared)
            continue;
        aiDispatch(i, 0);
    }
    // Clear the enemies' acted flags for the next turn (the
    // original clears the acted bit for every unit here; the
    // port's friendly acted flags are owned by the
    // player-phase advance, so only the enemies' are cleared).
    for (auto& u : units_)
        if (u.isEnemy) u.acted = false;
    syncMapUnits();
}

void Battle::advanceEnemies() {
    // fd2-4 task 14: waves spawn during the enemy phase, before
    // the AI acts -- so the s6 dialogue (which plays pre-banner,
    // before this runs) still sees the pre-wave board, as in the
    // original (battle 55: s6 at T6 pre-banner, north wave inside
    // the T6 enemy phase).
    maybeSpawnWaves();
    // 1a30b step (1): friendly regen (HP += maxHP/5, capped).
    // No-op in turns 1-2 (all friendlies at full HP when the
    // enemy phase starts), but part of the original sequence.
    for (auto& u : units_) {
        if (!u.isEnemy && u.hp < u.maxHp && u.b25 == 0 &&
            u.b26 == 0) {
            u.hp = std::min(u.maxHp, u.hp + u.maxHp / 5);
        }
    }
    syncMapUnits();
    // 1d8ba: the transliterated enemy-phase engine (13a9f
    // mode 0 + 14ef0/14237/1598a/1567e + 1548e/15311 +
    // 14b78/14121/13e9c/13fd4). See F7-ENEMY-AI-2026-12-03.md.
    aiEnemyPhase();
}

void Battle::applyScenarioX3Turn3() {
    // X3 turn-3 observed state (2026-12-03, see
    // F7-WALK-VERIFY-2026-12-03.md phase D). Enemy positions
    // below are TEMPLATE-VERIFIED against the original p2 frame
    // (f7x-x3d-p2-strict.png, phase 3, masked-icon diff 0 for
    // every in-view unit; row-5 soldiers 54 px phase residual):
    // soldiers (8,5),(9,5),(7,6),(8,6),(13,6),(9,7),(7,8),
    // (8,8),(9,8),(7,9),(8,9)=u11 HP39,(12,10); captain (10,8);
    // mageB (7,7),(8,7); mageA (12,9). Only ONE enemy is
    // off-view: the second mageA (u21), placed at its initial
    // tile (10,4) as a guess (no template match at rows 1-5 in
    // the p2 frame; does not affect any acceptance frame or the
    // L attack). Unit identities for the in-view soldiers are
    // save-order assignments except the verified u11/u15/u18/
    // u23; HPs are by type (soldier 70, captain 144, mageA 36,
    // mageB 30) except u11 = 39 (p1 HUD). L at (8,10) un-acted;
    // other friendlies at initial tiles, un-acted. Cursor
    // (8,10), camera (96,120), turn 3. The runtime enemy
    // engine is the 2026-12-03 transliteration (1d8ba/13a9f/
    // 14ef0/...), which reproduces this distribution 16/16 in
    // the L-surviving branch; the old greedy model (5/14) is
    // deleted.
    units_.clear();
    for (const auto& u : kInitialUnits) units_.push_back(u);
    mapUnits_.clear();
    for (const auto& u : units_)
        mapUnits_.push_back(
            MapUnit{u.x, u.y, u.iconBase, u.number, u.acted});
    auto place = [&](int idx, int x, int y) {
        units_[static_cast<std::size_t>(idx)].x = x;
        units_[static_cast<std::size_t>(idx)].y = y;
    };
    place(2, 8, 10);   // L
    place(11, 8, 9);   // soldier, HP39 observed
    units_[11].hp = 39;
    units_[11].number = 39;
    place(15, 8, 8);   // soldier HP70
    place(23, 8, 7);   // mage B HP30 observed
    place(18, 9, 7);   // soldier HP70 observed
    place(7, 8, 5);    // soldier (template-verified)
    place(8, 9, 5);    // soldier (template-verified, 54 px resid)
    place(9, 7, 6);    // soldier (template-verified)
    place(10, 8, 6);   // soldier (template-verified)
    place(12, 13, 6);  // soldier (template-verified)
    place(13, 12, 10); // soldier HP70
    place(14, 7, 8);   // soldier (template-verified)
    place(16, 9, 8);   // soldier (template-verified)
    place(17, 7, 9);   // soldier (template-verified)
    place(19, 10, 8);  // captain (template-verified)
    place(20, 12, 9);  // mage A (template-verified)
    place(21, 10, 4);  // mage A, off-view guess (see comment)
    place(22, 7, 7);   // mage B (template-verified)
    for (auto& u : units_) u.acted = false;
    syncMapUnits();
    turn_ = 3;
    view_.setCursor(8, 10);
    view_.setCamera(96, 120);
    state_ = BattleState::Map;
    selectedUnit_ = -1;
    statusUnit_ = -1;
    hasLastCombat_ = false;
    rng_.seed(1);
}

void Battle::renderP2(Framebuffer& fb) const {
    // p2 action menu (FUN_00018d8c): the same four 24x20 box
    // positions as MenuA (menuBoxPos). Art is extracted verbatim
    // from the original frames (battle_p2.inc): top = attack,
    // left = magic, right = item, bottom = standby.
    // T17: the SELECTED slot's icon blinks between its base and
    // sel variants, one phase every ~165 ms (blobStep_ advances
    // every 165 ms; phase = blobStep_ % 2). Phase 0 shows the base
    // variant, phase 1 the sel variant (REA: icon index
    // items*2 + flags*3 + phase). Attack and item have sel
    // variants (top_enabled_sel, 39 px; right_sel, 92 px);
    // standby's sel == base (0 px), magic has no sel variant
    // measured (disabled here; the port only holds the disabled
    // left art). Disabled slots never blink (they can't be
    // selected). The top box's bottom rows are covered by the
    // acting unit's sprite (drawn by the map render), as in the
    // original.
    int phase = blobStep_ % 2;
    const BattleArt* icons[4];
    icons[0] = p2Flags_[0]
                   ? (p2Selected_ == 0
                          ? (phase ? &kArtGlyph_p2_top_enabled_sel
                                   : &kArtGlyph_p2_top_enabled)
                          : &kArtGlyph_p2_top_enabled)
                   : &kArtGlyph_p2_top_disabled;
    icons[1] = &kArtGlyph_p2_left;
    icons[2] = (p2Selected_ == 2 && phase)
                   ? &kArtGlyph_p2_right_sel
                   : &kArtGlyph_p2_right;
    icons[3] = &kArtGlyph_p2_bottom;
    for (int slot = 0; slot < 4; ++slot) {
        int x, y;
        menuBoxPos(slot, x, y);
        // T17-fix (audit NC 1): the 4-frame spread animation
        // (0x1741c): offset the boxes from the settled position
        // while p2Spread_ < 4.
        int dx = 0, dy = 0;
        p2SpreadOffset(slot, p2Spread_, dx, dy);
        blitArt(fb, *icons[slot], x + dx, y + dy, 255);
    }
}

void Battle::renderItemMenu(Framebuffer& fb) const {
    // T17-fix (audit NC 5): item submenu (0x1bbdc): the same four
    // 24x20 box positions as p2 (menuBoxPos), the same 4-frame
    // spread (0x1741c) and the same ~165 ms selected-slot blink.
    // Art is the extracted submenu art (battle_item.inc): top =
    // USE, left = GIVE, right = EQUIP, bottom = DISCARD. Disabled
    // slots never blink. There are no separate sel variants
    // extracted for the submenu, so the selected slot blinks by
    // redrawing the same art (the blink amplitude for the submenu
    // icons was not separately measured; see the T17 record).
    int phase = blobStep_ % 2;
    (void)phase;
    const BattleArt* icons[4];
    icons[0] = &kArtGlyph_item_top;
    icons[1] = &kArtGlyph_item_left;
    icons[2] = &kArtGlyph_item_right;
    icons[3] = &kArtGlyph_item_bottom;
    for (int slot = 0; slot < 4; ++slot) {
        int x, y;
        menuBoxPos(slot, x, y);
        int dx = 0, dy = 0;
        p2SpreadOffset(slot, itemSpread_, dx, dy);
        blitArt(fb, *icons[slot], x + dx, y + dy, 255);
    }
}

void Battle::renderItemPicker(Framebuffer& fb) const {
    // T17-fix (audit NC 5): item picker (0x1b932): the full status
    // screen (battle_picker.inc, 320x192 at y=4) with the item
    // names redrawn in the selection colour. The screen art is
    // the hero's picker frame verbatim; the names are the only
    // selection-dependent pixels (ink 172 when selected, 205 when
    // not, shadow 76), so each row's name area is erased to the
    // screen fill (73) and redrawn. Row tops are y=101/123/145;
    // name glyphs are at x=42/58, y=rowTop+2.
    static const BattleArt kPickerArt = {320, 192, kArt_picker_screen};
    blitArt(fb, kPickerArt, 0, 4, 255);
    if (itemUnit_ < 0) return;
    const BattleUnit& u = units_[static_cast<std::size_t>(itemUnit_)];
    // Display order is slot order; only non-empty slots are shown.
    int row = 0;
    for (std::size_t s = 0; s < u.items.size() && row < 4; ++s) {
        const auto& it = u.items[s];
        if (it.id < 0) continue;
        int yTop = 101 + 22 * row;
        // Erase the name area, then draw the two name glyphs.
        fillRect(fb, 41, yTop + 1, 73, yTop + 19, 73);
        std::uint8_t ink = (row == pickerSel_) ? 172 : 205;
        // Item ids 0/1/192 are the hero's sword/armour/herb; any
        // other id has no extracted name glyphs and is skipped.
        int nameIdx = -1;
        if (it.id == 0) nameIdx = 0;
        if (it.id == 1) nameIdx = 1;
        if (it.id == 192) nameIdx = 2;
        if (nameIdx >= 0) {
            blitGlyph16(fb, font_, kItemNameGlyphs[nameIdx][0], 42,
                        yTop + 2, ink, 76);
            blitGlyph16(fb, font_, kItemNameGlyphs[nameIdx][1], 58,
                        yTop + 2, ink, 76);
        }
        ++row;
    }
}

void Battle::renderMagicMenu(Framebuffer& fb) const {
    // T17-fix (audit NC 5): magic submenu (0x1cff0): the spell
    // table (3 cols x 4 rows) on the full status screen. The hero
    // has no spells in the first battle, so the table is empty and
    // the screen is the status base only. The layout follows the
    // REA §5 geometry (col i/4, x=col*100+18; row i%4,
    // y=row*22+103; icon glyph=spellId+0x1b9, name x+50, MP x+73).
    // The picker screen art is the status base WITH the item rows
    // (0x184c0); the magic screen draws the spell table instead,
    // so erase the three item-row column runs to the screen fill
    // (73) -- otherwise an empty spell table would wrongly show
    // the sword/armour/herb rows. Unreachable in the first battle
    // (the hero's magic slot is disabled with no spells), so this
    // is the REA empty-table expectation, not a measured frame.
    static const BattleArt kPickerArt = {320, 192, kArt_picker_screen};
    blitArt(fb, kPickerArt, 0, 4, 255);
    static const int kCols[4][2] = {{13, 36}, {41, 72}, {110, 130}, {135, 152}};
    for (int row = 0; row < 3; ++row) {
        int yTop = 101 + 22 * row;
        for (const auto& c : kCols)
            fillRect(fb, c[0], yTop + 1, c[1], yTop + 19, 73);
    }
}

void Battle::renderOverview(Framebuffer& fb) const {
    // T17-fix (audit NC 7): full-map overview (0x2000a). The whole
    // map is scaled down (scale 4 for the 24x24 first-battle map:
    // 96x96 at (112,52)) and each live unit is a (scale-1)x(scale-1)
    // dot at (unit.x*scale + 160 - mapW*scale/2, unit.y*scale +
    // 100 - mapH*scale/2). The dots blink: the unit colour is
    // aiStack_4c[faction] + phase (phase 0..7 ping-pong). The map
    // itself is rendered by scaling the tile frame indices: each
    // overview pixel takes the tile at (ox + px/4, oy + py/4).
    // The background outside the 96x96 overview is the map as the
    // original leaves it (the zoom wipes the frame); draw the
    // overview over the current map frame.
    const int scale = 4;
    const int mapW = 24, mapH = 24;
    const int ox = 112, oy = 52;
    // Scaled map: each overview pixel samples the tile image at
    // (px%4 * 6, py%4 * 6) -- a 24px tile downscaled to 4px by
    // nearest-neighbour sampling (the 0x1f558 scaler's behaviour
    // for integer scale 4, calibrated against ov-open frames).
    for (int py = 0; py < mapH * scale; ++py) {
        for (int px = 0; px < mapW * scale; ++px) {
            int tx = px / scale, ty = py / scale;
            int frame = view_.tileFrame(tx, ty);
            const Image& img = view_.tileImage(frame);
            int sx = (px % scale) * 6, sy = (py % scale) * 6;
            std::uint8_t idx = 0;
            if (sx < img.w && sy < img.h)
                idx = img.pixels[static_cast<std::size_t>(sy) * img.w +
                                 sx];
            fb.data()[static_cast<std::size_t>(oy + py) *
                          Framebuffer::kWidth +
                      ox + px] = idx;
        }
    }
    // Unit dots (3x3), colours reverse-looked-up from the measured
    // ov-open screenshot BGR via the FDOTHER entry-0 DAC palette
    // (6-bit RGB, v*255//63): hero grey (101,101,101)/(60,60,60)
    // -> palette 27/30; friendlies (28,52,117)/(0,16,65) ->
    // 75/78; soldiers (142,0,0)/(69,0,0) -> 35/38. The earlier
    // code used the BGR channel values (101/60/117/65/142/69) as
    // palette indices -- those indices are unrelated colours
    // (e.g. 101 is (36,52,52)); the dots were the wrong colours.
    // Phase 0 = bright, phase 1 = dim (the 0..7 ping-pong is
    // approximated by the two measured phases).
    int phase = overviewPhase_ % 2;
    for (const auto& u : units_) {
        // fd2-4 task 18: no dot for a disappeared unit (the
        // original's overview filter is (unit[5]&1)==0).
        if (u.disappeared) continue;
        int dx = u.x * scale + 160 - mapW * scale / 2;
        int dy = u.y * scale + 100 - mapH * scale / 2;
        std::uint8_t col;
        if (u.saveIdx == 0) {
            col = phase ? 30 : 27;
        } else if (u.isEnemy && u.faction == 0) {
            col = phase ? 38 : 35;
        } else {
            col = phase ? 78 : 75;
        }
        for (int yy = 0; yy < scale - 1; ++yy)
            for (int xx = 0; xx < scale - 1; ++xx)
                fb.data()[static_cast<std::size_t>(dy + yy) *
                              Framebuffer::kWidth +
                          dx + xx] = col;
    }
    // Cursor dot (phase + 0x18 colour): the cursor tile's dot is
    // drawn in the cursor colour over the unit dot if present.
    int cx = view_.cursorX() * scale + 160 - mapW * scale / 2;
    int cy = view_.cursorY() * scale + 100 - mapH * scale / 2;
    std::uint8_t ccol = static_cast<std::uint8_t>(phase + 0x18);
    for (int yy = 0; yy < scale - 1; ++yy)
        for (int xx = 0; xx < scale - 1; ++xx)
            fb.data()[static_cast<std::size_t>(cy + yy) *
                          Framebuffer::kWidth +
                      cx + xx] = ccol;
}

void Battle::renderStatusClose(Framebuffer& fb) const {
    // T17-fix (audit NC 6): the 7-frame close animation of the
    // independent status window (0x17aed). The window rect is
    // x163..305, y12..47 (the Status render). The close wipe
    // (0x18409, 12 slots) was not captured frame-by-frame, so this
    // is a calibration: each frame reveals one more 1/7-wide
    // vertical slice of the map underneath, left to right; after
    // frame 6 the window is gone and the state returns to Map.
    // The Status render already drew the window over the map, so
    // re-rendering the map tiles for the revealed slices restores
    // them. (The map tiles are re-rendered by the caller via
    // renderTiles when the state changes; here we only paint the
    // revealed slices with the map's tile colours by re-running
    // the tile render for those columns is not available, so the
    // slices are painted with the status-window fill's underlying
    // map colour from the last map frame is unavailable -- the
    // wipe is drawn as the window fill shrinking: the unrevealed
    // part keeps fill 73 and the revealed part is cleared to the
    // framebuffer's map content by the next render pass.)
    // Practical approach: shrink the window rect from the right
    // by (frame+1)/7 of its width; the rest of the window is
    // redrawn each frame by the Status render path, and the final
    // frame clears it entirely.
    int w = 305 - 163 + 1;
    int revealed = (statusCloseFrame_ + 1) * w / 7;
    int x0 = 163 + revealed;
    if (x0 <= 305) fillRect(fb, x0, 12, 305, 47, 73);
}

void Battle::renderP1Range(Framebuffer& fb) const {
    // T17: the p1 move-range blob is now applied in render()
    // (between the map tiles and the overlays), not here. This
    // method is kept for the call site; it draws nothing extra.
    (void)fb;
    if (p1Unit_ < 0) return;
}

std::string Battle::applyKey(const std::string& keyIn) {
    // T17-fix (audit NC 7): key remapping (REA §7.1). R ≡ Return
    // (confirm) and S ≡ Escape (cancel) in Map/p1/p2/Menu/Status.
    // Normalize here so the state handlers below see Return/Escape.
    std::string key = keyIn;
    if (key == "R") key = "Return";
    if (key == "S") key = "Escape";
    bool isDir = (key == "Up" || key == "Down" || key == "Left" ||
                  key == "Right");
    // Any key advances a phase banner (the original shows each
    // banner for a few seconds, then continues automatically).
    if (state_ == BattleState::EnemyPhase ||
        state_ == BattleState::PlayerPhase) {
        // fd2-4 task 20: s4 plays after the ENEMY PHASE banner, before
        // the enemies act -- but only in the T4 enemy phase (turn_ ==
        // 4). The T4 END arms it; the caller plays the SE-wave spawn
        // + camera move + dialogue and clears the flag; this keypress
        // only reports the pending event and does not advance the
        // phase.
        if (state_ == BattleState::EnemyPhase && s4EventPending_ &&
            turn_ == 4) {
            return "enemy-phase s4 story pending";
        }
        // fd2-4 task 13: s5 plays after the ENEMY PHASE banner, before
        // the enemies act -- but only in the T5 enemy phase (turn_ ==
        // 5). The T4 attack arms it; the T4 enemy phase and the T5
        // player phase run first (the original: T4 attack -> T4 enemy
        // phase (s4) -> T5 player phase -> T5 enemy phase (s5)). The
        // caller plays the cut-in + dialogue and clears the flag;
        // this keypress only reports the pending event and does not
        // advance the phase.
        if (state_ == BattleState::EnemyPhase && s5EventPending_ &&
            turn_ == 5) {
            return "enemy-phase s5 story pending";
        }
        // fd2-4 task 15: s7 plays after the ENEMY PHASE banner in
        // the first enemy phase after Victory (armed by
        // checkBattleEnd). Same mechanism as s5: this keypress only
        // reports the pending event and does not advance the phase,
        // so the caller's s7 check (gated on
        // enemyPhaseBannerShown) can fire before the flag is
        // cleared. No turn gate: s7 is armed only on Victory, which
        // happens once. (s5 and s7 cannot co-occur: s5 is T5, s7 is
        // post-Victory at T7+.)
        if (state_ == BattleState::EnemyPhase && s7EventPending_) {
            return "enemy-phase s7 story pending";
        }
        advancePhase();
        return state_ == BattleState::PlayerPhase
                   ? "enemy-phase -> player-phase"
                   : "player-phase -> map (turn " +
                         std::to_string(turn_) + ")";
    }
    if (state_ == BattleState::Walking) {
        // T17-fix (audit NC 2): keys during the step-by-step walk
        // are ignored; the walk finishes in tickAnimations and
        // opens p2. (The original's 0x13488 walk likewise runs to
        // completion before the menu opens.)
        return "";
    }
    if (state_ == BattleState::WarReport) {
        // Any key closes the war report back to the map.
        state_ = BattleState::Map;
        selectedUnit_ = -1;
        return "war-report -> map";
    }
    if (state_ == BattleState::Map) {
        if (isDir) {
            if (view_.applyKey(key))
                return "move " + key;
            return "";
        }
        if (key == "Return" || key == "Enter" || key == "Space") {
            // T17 (REA FUN_000117e7): Space == Return (both are the
            // confirm key, 0x39/0x1c). This is the OPENING-battle
            // flow (!heroMenuA_): empty tile -> MenuA, un-acted
            // friendly -> unit-turn entry display, enemy/acted ->
            // independent status window. X3 (heroMenuA_) keeps its
            // F7-verified flow (Space -> MenuB, hero -> MenuA)
            // because accept_f7's war-report/march sequences depend
            // on it; the opening battle is the T17 scope.
            if (!heroMenuA_) {
                const BattleUnit* u = unitAtCursor();
                if (!u) {
                    selectedUnit_ = -1;
                    lastDir_.clear();
                    state_ = BattleState::MenuA;
                    return "menu A (empty tile)";
                }
                int idx = static_cast<int>(u - units_.data());
                if (u->isEnemy || u->acted) {
                    openStatus();
                    return "status window (unit " +
                           std::to_string(idx) + ")";
                }
                enterUnitTurn(idx);
                return "status window (unit " + std::to_string(idx) +
                       ") [unit-turn]";
            }
            if (key == "Space") {
                // X3 only: Space == Up in MenuA terms, but on the
                // map it opens MenuB directly (verified: Space+
                // Return -> war report, i.e. Space enters MenuB).
                const BattleUnit* u = unitAtCursor();
                if (!u || u->isEnemy || u->acted) return "";
                selectedUnit_ = static_cast<int>(u - units_.data());
                lastDir_.clear();
                state_ = BattleState::MenuB;
                return "menu B (via Space)";
            }
            const BattleUnit* u = unitAtCursor();
            if (!u) {
                // Empty tile: the original still opens MenuA
                // (F7-ANALYSIS §7: "Return 在任意格（单位格/空格）
                // 都开菜单 A"). The menu actions (march / END /
                // settings / system) are global, so no unit is
                // selected.
                selectedUnit_ = -1;
                lastDir_.clear();
                state_ = BattleState::MenuA;
                return "menu A (empty tile)";
            }
            int idx = static_cast<int>(u - units_.data());
            // Status window: any enemy, any acted unit, and any
            // non-hero friendly (even un-acted -- F7-ANALYSIS §7:
            // "Return 在已行动/非主角友军格 → 状态窗"). Only the
            // UN-ACTED HERO gets MenuA. (The old condition
            // `isEnemy || acted` missed un-acted non-hero
            // friendlies such as u1 at (10,17); with F coordinates
            // that tile looked like "enemy C", which hid the gap.)
            // T5: heroMenuA_ gates the hero exception. When false
            // (opening battle) the hero uses the status route like
            // every other friendly, so the hero can enter p1 and
            // attack (MenuA has no attack option). See the
            // setHeroOpensMenuA comment.
            if (u->isEnemy || u->acted || idx != 0 || !heroMenuA_) {
                openStatus();
                return "status window (unit " + std::to_string(idx) + ")";
            }
            // Un-acted hero: MenuA.
            selectedUnit_ = idx;
            lastDir_.clear();
            state_ = BattleState::MenuA;
            return "menu A (unit " + std::to_string(idx) + ")";
        }
        if (key == "Escape") {
            // T17 (REA 0x117e7): map Escape jumps to the next
            // UN-ACTED friendly (unit[6]==2, not acted). First
            // battle only; X3 keeps the old cycle-to-next-unit
            // (accept_f7).
            if (!heroMenuA_) {
                int cur = -1;
                for (std::size_t i = 0; i < units_.size(); ++i)
                    if (units_[i].x == view_.cursorX() &&
                        units_[i].y == view_.cursorY())
                        cur = static_cast<int>(i);
                int n = static_cast<int>(units_.size());
                for (int step = 1; step <= n; ++step) {
                    int idx = (cur + step) % n;
                    const BattleUnit& u =
                        units_[static_cast<std::size_t>(idx)];
                    if (!u.isEnemy && !u.acted) {
                        view_.setCursor(u.x, u.y);
                        return "cursor -> unit " + std::to_string(idx);
                    }
                }
                return "";
            }
            // Cycles the cursor to the next unit (verified).
            // Find the next unit in map order after the cursor unit.
            int cur = -1;
            for (std::size_t i = 0; i < units_.size(); ++i)
                if (units_[i].x == view_.cursorX() &&
                    units_[i].y == view_.cursorY())
                    cur = static_cast<int>(i);
            int next = (cur + 1) % static_cast<int>(units_.size());
            view_.setCursor(units_[static_cast<std::size_t>(next)].x,
                            units_[static_cast<std::size_t>(next)].y);
            return "cursor -> unit " + std::to_string(next);
        }
        // T17-fix (audit NC 7): Z/L in Map jump to the next
        // un-acted friendly, same as Escape (REA §7.2). First
        // battle only for the un-acted filter; X3 cycles to the
        // next unit (same as its Escape).
        if (key == "Z" || key == "L") {
            if (!heroMenuA_) {
                int cur = -1;
                for (std::size_t i = 0; i < units_.size(); ++i)
                    if (units_[i].x == view_.cursorX() &&
                        units_[i].y == view_.cursorY())
                        cur = static_cast<int>(i);
                int n = static_cast<int>(units_.size());
                for (int step = 1; step <= n; ++step) {
                    int idx = (cur + step) % n;
                    const BattleUnit& u =
                        units_[static_cast<std::size_t>(idx)];
                    if (!u.isEnemy && !u.acted) {
                        view_.setCursor(u.x, u.y);
                        return "cursor -> unit " + std::to_string(idx) +
                               " (via " + keyIn + ")";
                    }
                }
                return "";
            }
            int cur = -1;
            for (std::size_t i = 0; i < units_.size(); ++i)
                if (units_[i].x == view_.cursorX() &&
                    units_[i].y == view_.cursorY())
                    cur = static_cast<int>(i);
            int next = (cur + 1) % static_cast<int>(units_.size());
            view_.setCursor(units_[static_cast<std::size_t>(next)].x,
                            units_[static_cast<std::size_t>(next)].y);
            return "cursor -> unit " + std::to_string(next) + " (via " +
                   keyIn + ")";
        }
        // T17-fix (audit NC 7): F2/Home in Map open the status
        // window for the unit at the cursor (REA §7.2). No unit
        // at the cursor: no action.
        if (key == "F2" || key == "Home") {
            const BattleUnit* u = unitAtCursor();
            if (!u) return "";
            int idx = static_cast<int>(u - units_.data());
            openStatus();
            return "status window (unit " + std::to_string(idx) +
                   ") via " + keyIn;
        }
        // T17-fix (audit NC 7): F1/PgUp call 0x2000a (REA §7.2):
        // the full-map overview (96x96 at (112,52) for the 24x24
        // first-battle map, unit dots, any key closes).
        if (key == "F1" || key == "PgUp") {
            enterOverview();
            return std::string(keyIn) + " -> overview";
        }
        return "";
    }
    if (state_ == BattleState::MenuA || state_ == BattleState::MenuB) {
        if (isDir) {
            lastDir_ = key;
            return "menu dir " + key;
        }
        if (key == "Return" || key == "Enter" || key == "Space") {
            // Direction keys are direct-select hotkeys: the LAST
            // direction wins.
            // T17-fix (audit NC 8): the original's Menu Space/Enter
            // CONFIRMS the current selection (REA §7.5, same as
            // p2) -- it does not force Up. First battle only
            // (!heroMenuA_): X3 keeps Space == Up (accept_f7's
            // menu sequences were verified against it).
            std::string dir = lastDir_;
            if (key == "Space" && heroMenuA_) dir = "Up";
            if (state_ == BattleState::MenuA) {
                if (dir == "Left") {
                    enterConfirm(ConfirmKind::March);
                    return "menu A Left -> march confirm";
                }
                if (dir == "Right") {
                    state_ = BattleState::Settings;
                    return "menu A Right -> settings";
                }
                if (dir == "Down") {
                    enterConfirm(ConfirmKind::EndTurn);
                    return "menu A Down -> END confirm";
                }
                // Up or no direction -> MenuB.
                state_ = BattleState::MenuB;
                lastDir_.clear();
                return "menu A Up/none -> menu B";
            }
            // MenuB.
            if (dir == "Right") {
                enterConfirm(ConfirmKind::WarReport);
                return "menu B Right -> war-report confirm";
            }
            if (dir == "Down") {
                enterConfirm(ConfirmKind::Leave);
                return "menu B Down -> leave confirm";
            }
            if (dir == "Left") {
                enterConfirm(ConfirmKind::Record);
                return "menu B Left -> record confirm";
            }
            // Up or no direction -> war report directly (verified
            // in Run B; the Down-x3 path lands on Leave instead --
            // that path is modelled by the last-direction rule).
            state_ = BattleState::WarReport;
            selectedUnit_ = -1;
            return "menu B Up/none -> war report";
        }
        if (key == "Escape") {
            if (state_ == BattleState::MenuB) {
                state_ = BattleState::MenuA;
                lastDir_.clear();
                return "menu B Escape -> menu A";
            }
            state_ = BattleState::Map;
            selectedUnit_ = -1;
            return "menu A Escape -> map";
        }
        return "";
    }
    if (state_ == BattleState::Settings) {
        if (key == "Return" || key == "Enter") {
            // Return on the settings page toggles the top item
            // (verified: the top box changes; YES->NO suspected,
            // unconfirmed). No state change.
            return "settings Return (toggle top item, unconfirmed)";
        }
        if (key == "Escape") {
            state_ = BattleState::MenuA;
            return "settings Escape -> menu A";
        }
        return "";
    }
    if (state_ == BattleState::Confirm) {
        if (key == "Return" || key == "Enter") {
            if (confirmYes_) {
                ConfirmKind k = confirm_;
                confirmYes();
                switch (k) {
                    case ConfirmKind::March: return "march YES -> redeploy";
                    case ConfirmKind::EndTurn:
                        return "END YES -> enemy phase";
                    case ConfirmKind::WarReport:
                        return "war-report YES -> war report";
                    default:
                        return "confirm YES (result untested)";
                }
            }
            // NO: back to the map (verified: the confirm closes;
            // the exact return state is the map).
            state_ = BattleState::Map;
            selectedUnit_ = -1;
            return "confirm NO -> map";
        }
        if (key == "Escape") {
            // Escape from a confirm goes straight back to the map
            // (verified).
            state_ = BattleState::Map;
            selectedUnit_ = -1;
            return "confirm Escape -> map";
        }
        return "";
    }
    if (state_ == BattleState::Status) {
        // F7 (2026-12-03): Up from the status window enters p1
        // (FUN_00018890) for an UN-ACTED friendly unit -- the
        // attack entry (verified in X3: L's status window, Up,
        // p1 cursor).
        // T17-fix (audit NC 6): the original's status window
        // (0x17aed, key-wait 0x16c57) closes on ANY key (REA
        // §7.6). So Up on an enemy / acted unit closes the window
        // back to the map (it used to be a no-op). Up on an
        // un-acted friendly still enters p1 (verified, unchanged).
        // (The 7-frame close animation is a separate item; see
        // the StatusClose state below.)
        if (key == "Up" && statusUnit_ >= 0) {
            const BattleUnit& u =
                units_[static_cast<std::size_t>(statusUnit_)];
            if (!u.isEnemy && !u.acted) {
                enterP1(statusUnit_);
                return "status Up -> p1 (unit " +
                       std::to_string(statusUnit_) + ")";
            }
            // Enemy / acted: Up closes (any key closes) via the
            // 7-frame close animation (0x17aed close wipe).
            int closedUnit = statusUnit_;
            statusUnit_ = -1;
            selectedUnit_ = -1;
            statusRange_.clear();
            (void)closedUnit;
            enterStatusClose();
            return "status Up -> map (unit closed)";
        }
        // Any other key (Return/Escape/arrows) closes the status
        // window back to the map (via the 7-frame close animation).
        // (The original closes on Return/Escape; arrows were not
        // separately verified here.)
        statusUnit_ = -1;
        selectedUnit_ = -1;
        statusRange_.clear();
        enterStatusClose();
        return "status -> map";
    }
    if (state_ == BattleState::UnitTurn) {
        // T17 (REA 0x18b84): the unit-turn entry display waits for
        // ANY key; that key is PEEKED, not consumed -- it falls
        // through to p1 (0x115b6) and acts there. So: enter p1 for
        // the unit, then let this same key be processed by the p1
        // branch below (do NOT return here). A direction moves the
        // cursor from the unit's tile; Return/Space confirms in
        // place (p2 case A); Escape cancels to the map. The log
        // line keeps the "status <key> -> p1" shape the opening
        // drivers wait for.
        if (statusUnit_ < 0) {
            state_ = BattleState::Map;
            return "unit-turn -> map";
        }
        int unit = statusUnit_;
        std::string dismiss = "status " + key + " -> p1 (unit " +
                              std::to_string(unit) + ")";
        std::printf("fd2x86: %s\n", dismiss.c_str());
        enterP1(unit);
        // Fall through: the p1 branch below processes this key.
    }
    if (state_ == BattleState::P1) {
        // p1 cursor (FUN_000115b6): arrow keys move exactly 1
        // tile (map bounds only, no range check); Return/Space on
        // an in-range tile walks (Case C) or opens p2 in place
        // (Case A); Return on an out-of-range tile is ignored
        // (verified X3); Escape cancels p1 (unit stays at origin).
        if (isDir) {
            if (view_.applyKey(key))
                return "p1 move " + key;
            return "";
        }
        if (key == "Return" || key == "Enter" || key == "Space") {
            int cx = view_.cursorX(), cy = view_.cursorY();
            if (p1Unit_ < 0) return "";
            const BattleUnit& u =
                units_[static_cast<std::size_t>(p1Unit_)];
            // Return on an enemy tile: unobserved in the original
            // (the p1 cursor moves freely onto enemy tiles, but
            // no Return was captured there). No-op.
            for (const auto& v : units_)
                if (v.isEnemy && v.x == cx && v.y == cy) return "";
            // Return on another friendly's tile: the flood marks
            // occupied friendly tiles 0xFF (not in the display
            // set), so the original rejects it. No-op.
            for (std::size_t i = 0; i < units_.size(); ++i) {
                const BattleUnit& v = units_[i];
                if (static_cast<int>(i) != p1Unit_ && !v.isEnemy &&
                    v.x == cx && v.y == cy)
                    return "";
            }
            if (cx == u.x && cy == u.y) {
                // Case A: no walk, p2 mode 0.
                enterP2(p1Unit_, 0, u.x, u.y);
                return "p1 Return -> p2 (case A, unit " +
                       std::to_string(p1Unit_) + ")";
            }
            std::vector<std::pair<int, int>> path =
                findPath(p1Unit_, cx, cy);
            if (path.empty())
                return "";  // out of range: ignored (verified X3)
            // Case C: walk to the tile, then p2 mode 1.
            if (!heroMenuA_) {
                // T17-fix (audit NC 2): step-by-step walk animation
                // (0x13488) in the opening battle. The unit moves
                // along the path one tile at a time (~150 ms/step);
                // finishWalk() enters p2 when the path is done and
                // logs "p1 Return -> walk -> p2" for the drivers.
                // Keys during the walk are ignored (Walking state).
                walkUnit_ = p1Unit_;
                walkPath_ = path;
                walkIdx_ = 0;
                walkStepStartMs_ = lastTickMs_;
                state_ = BattleState::Walking;
                // Log the path tiles so drivers can verify the
                // walk order against the original (T17-fix NC 2).
                std::string pathStr;
                for (const auto& t : path) {
                    pathStr += "(" + std::to_string(t.first) + "," +
                               std::to_string(t.second) + ")";
                }
                return "p1 Return -> walk start (case C, unit " +
                       std::to_string(p1Unit_) + ", " +
                       std::to_string(path.size()) + " steps " + pathStr +
                       ")";
            }
            // X3: instant walk (unchanged; accept_f7 depends on it).
            units_[static_cast<std::size_t>(p1Unit_)].x = cx;
            units_[static_cast<std::size_t>(p1Unit_)].y = cy;
            syncMapUnits();
            enterP2(p1Unit_, 1, p1OriginX_, p1OriginY_);
            return "p1 Return -> walk -> p2 (case C, unit " +
                   std::to_string(p1Unit_) + ")";
        }
        if (key == "Escape") {
            // T17 (REA FUN_000115b6): p1 Escape cancels the move
            // and returns the cursor to the unit's origin tile.
            view_.setCursor(p1OriginX_, p1OriginY_);
            state_ = BattleState::Map;
            p1Unit_ = -1;
            return "p1 Escape -> map";
        }
        return "";
    }
    if (state_ == BattleState::P2) {
        // p2 menu (FUN_00018d8c): direction keys are direct-select
        // hotkeys (last direction wins, as in MenuA); Return on
        // the attack slot (Up) with flags[0] set opens the target
        // select; Return on a disabled slot is a no-op; standby
        // (Down) marks the unit acted and returns to the map;
        // magic/item are unimplemented (no spell/item system --
        // Return on an enabled magic/item slot is a no-op, logged
        // as such). Escape cancels: Case A returns to the map,
        // Case C restores the unit to its walk origin (verified
        // in the original: Esc in p2 restores the unit tile).
        if (isDir) {
            // T17 (REA FUN_00018d8c): direction keys are
            // direct-select hotkeys, but a DISABLED slot does NOT
            // switch the selection -- the selection stays where it
            // was. Standby (slot 3) is always enabled.
            int slot = (key == "Up")      ? 0
                       : (key == "Left")  ? 1
                       : (key == "Right") ? 2
                                          : 3;
            bool enabled =
                slot == 3 || (slot >= 0 && slot < 3 && p2Flags_[slot]);
            if (enabled) {
                lastDir_ = key;
                p2Selected_ = slot;
            }
            return "p2 dir " + key;
        }
        if (key == "Return" || key == "Enter" || key == "Space") {
            if (p2Selected_ < 0 || p2Unit_ < 0) return "";
            if (p2Selected_ == 0) {
                // Attack.
                if (!p2Flags_[0]) return "";  // disabled: no-op
                targets_ = attackTargets(
                    p2Unit_, units_[static_cast<std::size_t>(p2Unit_)].x,
                    units_[static_cast<std::size_t>(p2Unit_)].y);
                if (targets_.empty()) return "";
                targetSel_ = 0;
                const BattleUnit& t =
                    units_[static_cast<std::size_t>(targets_[0])];
                view_.setCursor(t.x, t.y);
                // T17-fix: an attack TargetSelect owns no pick.
                // Clear any stale item-target state left by an
                // abandoned GIVE/EQUIP/DISCARD pick (picked slot
                // survives a picker Escape and a submenu Escape):
                // without this, an attack confirm would take the
                // GIVE branch and move the item instead of
                // attacking, and an attack TargetSelect Escape
                // would return to the picker instead of p2.
                itemUsePending_ = false;
                pickedItemSlot_ = -1;
                state_ = BattleState::TargetSelect;
                return "p2 attack -> target select (" +
                       std::to_string(targets_.size()) + " targets)";
            }
            if (p2Selected_ == 1) {
                // Magic: opens the magic submenu (0x1cff0).
                if (!p2Flags_[1]) return "";
                enterMagicMenu();
                return "p2 magic -> magic menu (unit " +
                       std::to_string(p2Unit_) + ")";
            }
            if (p2Selected_ == 2) {
                // Item: opens the item submenu (0x1bbdc).
                if (!p2Flags_[2]) return "";
                enterItemMenu();
                return "p2 item -> item menu (unit " +
                       std::to_string(p2Unit_) + ")";
            }
            // Standby (Down): mark acted, back to the map.
            units_[static_cast<std::size_t>(p2Unit_)].acted = true;
            syncMapUnits();
            int idx = p2Unit_;
            p2Unit_ = -1;
            p1Unit_ = -1;
            state_ = BattleState::Map;
            return "p2 standby -> map (unit " + std::to_string(idx) +
                   " acted)";
        }
        if (key == "Escape") {
            // T17 (REA FUN_00018890 / 0x18d8c): p2 Escape with no
            // item used restores the unit to its walk origin and
            // REOPENS the unit turn (0x18890 returns 0, the map
            // dispatcher re-invokes it) -- the player can move
            // again. With an item used (only GIVE sets _DAT_00003c53
            // in the original: 0x1bfa7), the unit is NOT restored,
            // is marked acted, and the turn ends. First battle
            // only; X3 keeps the old return-to-map (accept_f7).
            int idx = p2Unit_;
            if (usedItem_ && idx >= 0) {
                // GIVE was used: no restore, mark acted, map.
                units_[static_cast<std::size_t>(idx)].acted = true;
                syncMapUnits();
                usedItem_ = false;
                p2Unit_ = -1;
                p1Unit_ = -1;
                state_ = BattleState::Map;
                return "p2 Escape -> map (item used, unit " +
                       std::to_string(idx) + " acted)";
            }
            if (idx >= 0 && p2Mode_ == 1) {
                // Case C: restore the unit to its walk origin.
                units_[static_cast<std::size_t>(idx)].x = p2OriginX_;
                units_[static_cast<std::size_t>(idx)].y = p2OriginY_;
                syncMapUnits();
            }
            p2Unit_ = -1;
            p1Unit_ = -1;
            if (!heroMenuA_ && idx >= 0) {
                enterUnitTurn(idx);
                return "p2 Escape -> unit turn (unit " +
                       std::to_string(idx) + ", restored to origin)";
            }
            state_ = BattleState::Map;
            return "p2 Escape -> map (restored to origin)";
        }
        return "";
    }
    if (state_ == BattleState::ItemMenu) {
        // Item submenu (0x1bbdc): same key dispatch as p2
        // (0x177fc): direction keys are direct-select hotkeys
        // (disabled slots do not switch), Space/Enter confirms,
        // Esc returns -1 to p2 (which reopens p2).
        if (isDir) {
            int slot = (key == "Up")      ? 0
                       : (key == "Left")  ? 1
                       : (key == "Right") ? 2
                                          : 3;
            if (itemFlags_[slot]) {
                lastDir_ = key;
                itemSelected_ = slot;
            }
            return "item menu dir " + key;
        }
        if (key == "Return" || key == "Enter" || key == "Space") {
            if (itemSelected_ < 0 || itemUnit_ < 0) return "";
            if (!itemFlags_[itemSelected_]) return "";
            if (itemSelected_ == 0) {
                // USE: open the picker in mode 1.
                enterItemPicker(1);
                return "item menu USE -> picker (unit " +
                       std::to_string(itemUnit_) + ")";
            }
            if (itemSelected_ == 1) {
                // GIVE: open the picker in mode 0 (pick an item,
                // then pick an adjacent-ally target).
                enterItemPicker(0);
                return "item menu GIVE -> picker (unit " +
                       std::to_string(itemUnit_) + ")";
            }
            if (itemSelected_ == 2) {
                // EQUIP: open the equip picker (mode 0).
                enterItemPicker(0);
                return "item menu EQUIP -> picker (unit " +
                       std::to_string(itemUnit_) + ")";
            }
            // DISCARD: open the picker in mode 0.
            enterItemPicker(0);
            return "item menu DISCARD -> picker (unit " +
                   std::to_string(itemUnit_) + ")";
        }
        if (key == "Escape") {
            // Esc returns -1: p2 reopens (0x18d8c loop).
            int idx = itemUnit_;
            itemUnit_ = -1;
            if (idx >= 0) {
                enterP2(idx, p2Mode_, p2OriginX_, p2OriginY_);
                return "item menu Escape -> p2 (unit " +
                       std::to_string(idx) + ")";
            }
            state_ = BattleState::P2;
            return "item menu Escape -> p2";
        }
        return "";
    }
    if (state_ == BattleState::ItemPicker) {
        // Item picker (0x1b9de): Up/Down +/-1 (wrap), Left -4
        // (only if selected > 3), Right +4 (only if selected < 4
        // and selected < count-4). Enter/Space confirms (mode 1:
        // a type-0 item -- weapon/armour -- is ignored and the
        // picker stays open; otherwise the pick proceeds);
        // Esc cancels back to the item submenu.
        int count = itemCount(itemUnit_);
        if (count <= 0) {
            state_ = BattleState::ItemMenu;
            return "item picker (empty) -> item menu";
        }
        if (key == "Up") {
            pickerSel_ = (pickerSel_ - 1 + count) % count;
            return "item picker Up -> " + std::to_string(pickerSel_);
        }
        if (key == "Down") {
            pickerSel_ = (pickerSel_ + 1) % count;
            return "item picker Down -> " + std::to_string(pickerSel_);
        }
        if (key == "Left") {
            if (pickerSel_ > 3) pickerSel_ -= 4;
            return "item picker Left -> " + std::to_string(pickerSel_);
        }
        if (key == "Right") {
            if (pickerSel_ < 4 && pickerSel_ < count - 4)
                pickerSel_ += 4;
            return "item picker Right -> " +
                   std::to_string(pickerSel_);
        }
        if (key == "Return" || key == "Enter" || key == "Space") {
            // Map the display index to the slot index.
            int slot = -1, seen = -1;
            BattleUnit& u = units_[static_cast<std::size_t>(itemUnit_)];
            for (std::size_t s = 0; s < u.items.size(); ++s) {
                if (u.items[s].id < 0) continue;
                ++seen;
                if (seen == pickerSel_) {
                    slot = static_cast<int>(s);
                    break;
                }
            }
            if (slot < 0) return "";
            int id = u.items[static_cast<std::size_t>(slot)].id;
            bool usable = (id == 192);  // herb is the only usable
            // item in the first battle; weapons/armour (type 0)
            // are not usable.
            if (pickerMode_ == 1 && !usable) {
                // Mode 1 (USE) on a type-0 item: ignored, the
                // picker stays open (0x1b9de).
                return "item picker USE on non-usable item (ignored)";
            }
            pickedItemSlot_ = slot;
            if (pickerMode_ == 1) {
                // USE: pick the herb, then choose its target.
                enterItemTargetSelect();
                return "item picker USE herb -> target select";
            }
            // Mode 0: GIVE / EQUIP / DISCARD by submenu slot.
            if (itemSelected_ == 1) {
                // GIVE: pick an adjacent-ally target, then move
                // the item. The target step reuses TargetSelect
                // with the adjacent allies as the target list.
                targets_.clear();
                for (std::size_t i = 0; i < units_.size(); ++i) {
                    if (static_cast<int>(i) == itemUnit_) continue;
                    const BattleUnit& v = units_[i];
                    if (v.isEnemy) continue;
                    int d = std::abs(v.x - u.x) + std::abs(v.y - u.y);
                    if (d == 1) targets_.push_back(static_cast<int>(i));
                }
                if (targets_.empty()) {
                    state_ = BattleState::ItemMenu;
                    return "item picker GIVE (no target) -> item menu";
                }
                targetSel_ = 0;
                const BattleUnit& t =
                    units_[static_cast<std::size_t>(targets_[0])];
                view_.setCursor(t.x, t.y);
                itemUsePending_ = false;
                state_ = BattleState::TargetSelect;
                return "item picker GIVE -> target select";
            }
            if (itemSelected_ == 2) {
                // EQUIP: toggle the equipped flag (0x1c142): clear
                // the 0x40 flag on any already-equipped slot of
                // the same group (id < 0x80 vs >= 0x80), then set
                // it on the picked slot. Recompute stats (0x1b750
                // -- the port's stats are static, so no change)
                // and redraw the picker (the loop continues).
                // FUN_0001c142 (listing, not the report's "toggles"
                // wording): clear 0x40 on every same-group
                // equipped slot, then unconditionally SET 0x40 on
                // the picked slot -- picking an equipped item
                // re-equips it; there is no unequip-by-pick.
                bool group = id < 0x80;
                for (auto& it : u.items) {
                    if (it.equipped && (it.id < 0x80) == group)
                        it.equipped = false;
                }
                u.items[static_cast<std::size_t>(slot)].equipped =
                    true;
                return "item picker EQUIP equipped item " +
                       std::to_string(id);
            }
            // DISCARD: remove the slot (0x1b8e7), redraw, loop.
            removeItemSlot(itemUnit_, slot);
            if (pickerSel_ >= itemCount(itemUnit_) && pickerSel_ > 0)
                --pickerSel_;
            return "item picker DISCARD removed item " +
                   std::to_string(id);
        }
        if (key == "Escape") {
            // Esc cancels the picker back to the item submenu.
            // The pick is abandoned: clear the picked slot so a
            // later attack TargetSelect cannot take the GIVE
            // branch (see the P2 attack entry reset).
            pickedItemSlot_ = -1;
            int idx = itemUnit_;
            state_ = BattleState::ItemMenu;
            (void)idx;
            return "item picker Escape -> item menu";
        }
        return "";
    }
    if (state_ == BattleState::MagicMenu) {
        // Magic submenu (0x1cff0 / keys 0x1d51d): Up/Down +/-1
        // (wrap), Left/Right -/+4. Enter/Space confirms only if
        // MP >= the spell's cost, else stays. Esc returns -1 to
        // p2. The hero has no spells in the first battle, so the
        // table is empty and every key except Esc is a no-op.
        if (key == "Escape") {
            int idx = itemUnit_;
            if (idx < 0) idx = p2Unit_;
            if (idx >= 0) {
                enterP2(idx, p2Mode_, p2OriginX_, p2OriginY_);
                return "magic menu Escape -> p2";
            }
            state_ = BattleState::P2;
            return "magic menu Escape -> p2";
        }
        return "";
    }
    if (state_ == BattleState::Overview) {
        // Overview (0x2000a): ANY key closes it (back to the map
        // via the zoom-out). The key is not otherwise processed.
        state_ = BattleState::Map;
        return "overview -> map";
    }
    if (state_ == BattleState::StatusClose) {
        // The close animation runs to completion; keys are
        // ignored until it finishes (tickAnimations advances it).
        return "";
    }
    if (state_ == BattleState::TargetSelect) {
        // Target select (FUN_000115b6(0, count, list)): the
        // cursor moves ONE TILE per arrow key (map bounds
        // only) -- it does NOT cycle the target list.
        // (X5, 2026-12-03: Down moved the bracket from (8,9)
        // one tile south onto L's own tile (8,10); Up moved it
        // back to (8,9), then to (8,8). IMPLEMENT-2026-12-03
        // §2's "direction keys cycle the target list (Up/Left
        // = previous, Down/Right = next)" was wrong.) Return
        // on a target tile resolves the combat instantly (the
        // FIGANI combat screen is NOT rendered -- the port
        // returns straight to the map, and the post-combat map
        // frame is what acceptance compares); Return on any
        // other tile (including the acting unit's own tile) is
        // a no-op (X5: 20 frames, no combat, L un-acted).
        // Escape returns to p2.
        if (isDir) {
            if (targets_.empty()) return "";
            if (view_.applyKey(key)) {
                // Keep targetSel_ in sync when the cursor
                // lands on a target tile (logging / tests).
                for (std::size_t i = 0; i < targets_.size(); ++i) {
                    const BattleUnit& t =
                        units_[static_cast<std::size_t>(targets_[i])];
                    if (t.x == view_.cursorX() &&
                        t.y == view_.cursorY())
                        targetSel_ = static_cast<int>(i);
                }
                return "target select move " + key;
            }
            return "";
        }
        // T17-fix (audit NC 7): Z/L in target select rotate the
        // target list (REA §7.7). Move the cursor to the next /
        // previous target's tile and keep targetSel_ in sync.
        if ((key == "Z" || key == "L") && !targets_.empty()) {
            int n = static_cast<int>(targets_.size());
            int cur = targetSel_;
            int next = (key == "Z") ? (cur - 1 + n) % n : (cur + 1) % n;
            targetSel_ = next;
            const BattleUnit& t =
                units_[static_cast<std::size_t>(targets_[static_cast<std::size_t>(next)])];
            view_.setCursor(t.x, t.y);
            return "target select " + keyIn + " -> target " +
                   std::to_string(next);
        }
        if (key == "Return" || key == "Enter" || key == "Space") {
            if (p2Unit_ < 0 || targets_.empty()) return "";
            int tgt = -1;
            for (std::size_t i = 0; i < targets_.size(); ++i) {
                const BattleUnit& t =
                    units_[static_cast<std::size_t>(targets_[i])];
                if (t.x == view_.cursorX() &&
                    t.y == view_.cursorY()) {
                    tgt = targets_[i];
                    targetSel_ = static_cast<int>(i);
                    break;
                }
            }
            if (tgt < 0)
                return "target select Return on non-target tile "
                       "(no-op)";
            // T17-fix (audit NC 5): herb-use target confirm
            // (0x20c6f, type 5 -> 0x211a4 heal). The herb heals the
            // target by its value (40), capped at maxHp, is consumed
            // (0x1b8e7), marks the user acted (0x13512), and ends
            // the turn (return 1: no p2 Esc after a USE).
            if (itemUsePending_) {
                int user = itemUnit_;
                int slot = pickedItemSlot_;
                itemUsePending_ = false;
                BattleUnit& tgtU =
                    units_[static_cast<std::size_t>(tgt)];
                int maxHp = (tgtU.maxHp > 0) ? tgtU.maxHp : tgtU.hp;
                int healed = tgtU.hp + 40;
                if (healed > maxHp) healed = maxHp;
                tgtU.hp = healed;
                if (user >= 0 && slot >= 0)
                    removeItemSlot(user, slot);
                if (user >= 0) {
                    units_[static_cast<std::size_t>(user)].acted = true;
                    syncMapUnits();
                }
                pickedItemSlot_ = -1;
                p2Unit_ = -1;
                p1Unit_ = -1;
                itemUnit_ = -1;
                state_ = BattleState::Map;
                return "item USE herb -> unit " + std::to_string(tgt) +
                       " healed to " + std::to_string(healed);
            }
            // T17-fix (audit NC 5): GIVE target confirm (0x1bb8c):
            // move the picked item into the target's first empty
            // slot (or swap if full -- the first battle's targets
            // always have room). Sets _DAT_00003c53 (usedItem_) and
            // returns 0, so p2 reopens the item submenu.
            if (pickerMode_ == 0 && itemSelected_ == 1 &&
                pickedItemSlot_ >= 0 && itemUnit_ >= 0) {
                BattleUnit& from =
                    units_[static_cast<std::size_t>(itemUnit_)];
                BattleUnit& to = units_[static_cast<std::size_t>(tgt)];
                auto it = from.items[static_cast<std::size_t>(
                    pickedItemSlot_)];
                it.equipped = false;
                removeItemSlot(itemUnit_, pickedItemSlot_);
                to.items.push_back(it);
                to.hasItems = true;
                usedItem_ = true;
                pickedItemSlot_ = -1;
                int idx = itemUnit_;
                itemUnit_ = -1;
                // p2 reopens the item submenu (0x1bbdc loop).
                if (idx >= 0) {
                    p2Unit_ = idx;
                    enterItemMenu();
                    return "item GIVE -> unit " + std::to_string(tgt) +
                           " (item menu reopened)";
                }
                state_ = BattleState::ItemMenu;
                return "item GIVE -> unit " + std::to_string(tgt);
            }
            int atk = p2Unit_;
            // fd2-4 task 13: s5 trigger is checked against the target
            // BEFORE resolveCombat (a kill erases the unit, and a
            // counterattack kill can erase the attacker too, shifting
            // indices). Any friendly attacking a T3 reinforcement
            // soldier in T4 arms s5; the attack itself triggers, a
            // kill is not required (battle 49/51/55/56/58/59/60: the
            // target survived and s5 still played in the T5 enemy
            // phase; the attacker need not be the hero).
            int tgtSave = units_[static_cast<std::size_t>(tgt)].saveIdx;
            int atkSave = units_[static_cast<std::size_t>(atk)].saveIdx;
            bool atkIsEnemy =
                units_[static_cast<std::size_t>(atk)].isEnemy;
            bool tgtIsReinforcement =
                std::find(s3ReinforcementSaveIdx_.begin(),
                          s3ReinforcementSaveIdx_.end(),
                          tgtSave) != s3ReinforcementSaveIdx_.end();
            CombatResult r = resolveCombat(atk, tgt);
            if (turn_ == 4 && openingStoryEvents_ && s3EventFired_ &&
                !s5EventFired_ && !s5EventPending_ && tgtIsReinforcement &&
                !atkIsEnemy) {
                s5EventFired_ = true;
                s5EventPending_ = true;
                std::printf("fd2x86: s5 story event triggered (turn 4, "
                            "friendly unit %d attacked reinforcement "
                            "soldier saveIdx=%d)\n",
                            atkSave, tgtSave);
            }
            p1Unit_ = -1;
            state_ = BattleState::Map;
            return "combat: unit " + std::to_string(atk) + " -> unit " +
                   std::to_string(tgt) + (r.hit ? " hit" : " miss") +
                   " dmg=" + std::to_string(r.damage) +
                   (r.killed ? " KILL" : "") +
                   (r.countered
                        ? " counter dmg=" +
                              std::to_string(r.counterDamage)
                        : "") +
                   [&] {
                       char buf[16];
                       std::snprintf(buf, sizeof(buf), " rngState=0x%04x",
                                     r.rngStateAfter);
                       return std::string(buf);
                   }();
        }
        if (key == "Escape") {
            // T17-fix (audit NC 5): Esc in an item target select
            // cancels back to the picker (0x1b932 loop), not to p2.
            if (itemUsePending_ ||
                (pickerMode_ == 0 && pickedItemSlot_ >= 0)) {
                itemUsePending_ = false;
                // The pick is abandoned (back to the picker to
                // choose another item): clear the slot as well.
                pickedItemSlot_ = -1;
                targets_.clear();
                state_ = BattleState::ItemPicker;
                return "item target select Escape -> picker";
            }
            targets_.clear();
            state_ = BattleState::P2;
            // Cursor back to the acting unit's tile.
            if (p2Unit_ >= 0) {
                const BattleUnit& u =
                    units_[static_cast<std::size_t>(p2Unit_)];
                view_.setCursor(u.x, u.y);
            }
            return "target select Escape -> p2";
        }
        return "";
    }
    return "";
}

// --- rendering -----------------------------------------------------

void Battle::render(Framebuffer& fb) const {
    // Cursor visibility (F7): the ring is drawn in the Map, P1
    // and TargetSelect states. Any menu, status window, confirm,
    // war report or banner hides it (verified: 0 idx-187 pixels
    // in the cursor tile rect in the original menu-A and status
    // frames). In p1 the ring is the cursor (verified in the X2
    // p1 frames); in target select it is the target bracket (the
    // same ring art, indices 187-191 -- verified in atk1).
    // The ring is NOT hidden after a march: the plain post-march
    // map frame shows the full ring at the cursor tile.
    view_.setCursorVisible(state_ == BattleState::Map ||
                           state_ == BattleState::P1 ||
                           state_ == BattleState::UnitTurn ||
                           state_ == BattleState::TargetSelect);
    // The war report hides the HUD (verified: the original
    // war-report frame shows plain map in the left HUD rect).
    // T5: hudVisible_ is the opening battle's ~2 s cut-in delay
    // (false until the HUD appears); default true (X3 unchanged).
    view_.setHudVisible(state_ != BattleState::WarReport && hudVisible_);
    // Base: map + cursor + sprites + HUD (F4/F5).
    // T17: in the Status and P1 states the move-range blob is drawn
    // on the terrain ONLY. The original's map renderer (0x11eee)
    // draws flag tiles with the remap during map render, before the
    // cursor ring and sprites go on top un-remapped -- so the blob
    // must sit between the tiles and the overlays, not as a
    // post-process over the finished frame (which would also remap
    // sprite pixels). Split the render for blob states; other
    // states keep the single render() call.
    bool blobState = false;
    std::vector<std::pair<int, int>> blobTiles;
    if ((state_ == BattleState::Status ||
         state_ == BattleState::UnitTurn) &&
        !statusRange_.empty()) {
        blobState = true;
        blobTiles = statusRange_;
    } else if (state_ == BattleState::P1 && p1Unit_ >= 0) {
        blobState = true;
        blobTiles = moveRangeTiles(p1Unit_);
    }
    if (blobState) {
        view_.renderTiles(fb);
        renderRangeBlob(fb, view_, blobTiles, blobTable());
        view_.renderOverlays(fb);
    } else {
        view_.render(fb);
    }
    if (state_ == BattleState::Map) {
        return;
    }
    if (state_ == BattleState::Status) {
        // (Move-range blob already applied above, between the tiles
        // and the overlays.)
        // 1) Status window (top-right). Geometry measured from the
        // original enemy-C frame: fill 73, box x 163..305,
        // y 12..47. (Border rendering follows the dialog style;
        // the exact border indices are the F6 dialog border
        // colours 189/99/254.)
        // Fill only. The original status window has NO 189/99/254
        // border rows (its y12 row is plain fill 73); an earlier
        // version drew a dialog-style border here, which was wrong
        // and is removed.
        fillRect(fb, 163, 12, 305, 47, 73);
        if (statusUnit_ >= 0) {
            const BattleUnit& u =
                units_[static_cast<std::size_t>(statusUnit_)];
            // Name: two 16x16 glyphs at (165,13) and (181,13),
            // main 205, shadow 76. u1 (friendly mage) = 0x035/0x036,
            // hero 索爾 = 0x024/0x025 (both 0-diff template matches).
            if (u.nameGlyphs[0])
                blitGlyph16(fb, font_, u.nameGlyphs[0], 165, 13, 205,
                            76);
            if (u.nameGlyphs[1])
                blitGlyph16(fb, font_, u.nameGlyphs[1], 181, 13, 205,
                            76);
            // LV: "LV.NN" -- L at (276,13), V at (282,13), dot at
            // (289,13), tens at (293,13), ones at (299,13). Blue
            // small font (measured from the enemy-C frame).
            if (u.level >= 0) {
                blitSmallShadow(fb, kBattleGlyph_L, 276, 13, 75);
                blitSmallShadow(fb, kBattleGlyph_V, 282, 13, 75);
                blitSmallShadow(fb, kBattleGlyph_dot, 288, 13, 75);
                const BattleGlyph* lt = smallBlueDigitStatus(u.level / 10);
                const BattleGlyph* lo = smallBlueDigitStatus(u.level % 10);
                if (lt) blitSmallShadow(fb, *lt, 292, 13, 75);
                if (lo) blitSmallShadow(fb, *lo, 298, 13, 75);
            }
            // HP/MP labels: "HP" at (164,30)/(172,30),
            // "MP" at (164,39)/(172,39). Blue small font.
            blitSmallShadow(fb, kBattleGlyph_H, 164, 30, 75);
            blitSmallShadow(fb, kBattleGlyph_P, 172, 30, 75);
            blitSmallShadow(fb, kBattleGlyph_M, 164, 39, 75);
            blitSmallShadow(fb, kBattleGlyph_P, 172, 39, 75);
            // Bevelled bars (measured from the enemy-C frame).
            // Outer x180-284, y0-y0+6. Top edge 75, bottom edge
            // 207, left edge 207, right edge 75. Inner top row:
            // edge + track. Middle rows: edge + fill/track + track.
            // Inner bottom row: edge + track. Fill is 101px max
            // (x182-282), scaled by hp/maxHp (MP likewise).
            auto drawBar = [&](int y0, int fillLen, std::uint8_t fill,
                               std::uint8_t track, std::uint8_t edge) {
                const int W = Framebuffer::kWidth;
                fillRect(fb, 180, y0, 284, y0, 75);          // top
                fillRect(fb, 180, y0 + 6, 283, y0 + 6, 207);  // bottom
                fillRect(fb, 180, y0 + 1, 180, y0 + 6, 207);  // left
                fillRect(fb, 284, y0, 284, y0 + 6, 75);       // right
                fb.data()[static_cast<std::size_t>(y0 + 1) * W + 181] =
                    edge;
                fillRect(fb, 182, y0 + 1, 283, y0 + 1, track);
                for (int y = y0 + 2; y <= y0 + 4; ++y) {
                    fb.data()[static_cast<std::size_t>(y) * W + 181] =
                        edge;
                    if (fillLen > 0)
                        fillRect(fb, 182, y, 182 + fillLen - 1, y,
                                 fill);
                    if (fillLen < 101)
                        fillRect(fb, 182 + fillLen, y, 282, y, track);
                    fb.data()[static_cast<std::size_t>(y) * W + 283] =
                        track;
                }
                fillRect(fb, 181, y0 + 5, 282, y0 + 5, edge);
                fb.data()[static_cast<std::size_t>(y0 + 5) * W + 283] =
                    track;
            };
            if (u.hp >= 0) {
                int maxHp = (u.maxHp > 0) ? u.maxHp : u.hp;
                int fillLen = (maxHp > 0) ? (101 * u.hp / maxHp) : 101;
                if (fillLen < 0) fillLen = 0;
                if (fillLen > 101) fillLen = 101;
                drawBar(30, fillLen, 197, 195, 199);
                const BattleGlyph* h =
                    smallBlueDigitStatus((u.hp / 100) % 10);
                const BattleGlyph* t =
                    smallBlueDigitStatus((u.hp / 10) % 10);
                const BattleGlyph* o = smallBlueDigitStatus(u.hp % 10);
                if (h) blitSmallShadow(fb, *h, 286, 30, 75);
                if (t) blitSmallShadow(fb, *t, 292, 30, 75);
                if (o) blitSmallShadow(fb, *o, 298, 30, 75);
            }
            if (u.mp >= 0) {
                int maxMp = (u.maxMp > 0) ? u.maxMp
                                          : ((u.mp > 0) ? u.mp : 1);
                int fillLen = (maxMp > 0) ? (101 * u.mp / maxMp) : 101;
                if (fillLen < 0) fillLen = 0;
                if (fillLen > 101) fillLen = 101;
                drawBar(39, fillLen, 157, 155, 165);
                const BattleGlyph* h =
                    smallBlueDigitStatus((u.mp / 100) % 10);
                const BattleGlyph* t =
                    smallBlueDigitStatus((u.mp / 10) % 10);
                const BattleGlyph* o = smallBlueDigitStatus(u.mp % 10);
                if (h) blitSmallShadow(fb, *h, 286, 39, 75);
                if (t) blitSmallShadow(fb, *t, 292, 39, 75);
                if (o) blitSmallShadow(fb, *o, 298, 39, 75);
            }
        }
        return;
    }
    if (state_ == BattleState::UnitTurn) {
        // T17: unit-turn entry display (0x18b84 + 0x18c6d). Left-top
        // status window, measured from the original A-after-space
        // frame: fill 99, box x 9..156, y 9..50. Top border 189
        // (y9), left border 189 (x10) + highlight 254 (x11),
        // right highlight 254 (x155), bottom highlight 254 (y48)
        // + border 189 (y49). Name / LV / HP-MP bars / numbers
        // follow the 0x18c6d listing (bars via 0x18795/0x17d6f,
        // fillLen = cur*101/max + 1, max 102px x30..131).
        fillRect(fb, 9, 9, 156, 50, 99);
        fillRect(fb, 12, 12, 154, 47, 73);
        fillRect(fb, 9, 9, 156, 9, 189);
        fillRect(fb, 9, 49, 156, 49, 189);
        fillRect(fb, 11, 11, 155, 11, 254);
        fillRect(fb, 11, 48, 155, 48, 254);
        fillRect(fb, 10, 10, 10, 49, 189);
        fillRect(fb, 11, 12, 11, 47, 254);
        fillRect(fb, 155, 12, 155, 47, 254);
        // Frame ornaments (measured from the original frame --
        // bevel rivets at the corners and at the name / MP rows).
        // Top border.
        fb.data()[9 * Framebuffer::kWidth + 9] = 96;
        fb.data()[9 * Framebuffer::kWidth + 10] = 190;
        fb.data()[9 * Framebuffer::kWidth + 16] = 188;
        fb.data()[9 * Framebuffer::kWidth + 17] = 187;
        fb.data()[9 * Framebuffer::kWidth + 18] = 191;
        fb.data()[9 * Framebuffer::kWidth + 147] = 188;
        fb.data()[9 * Framebuffer::kWidth + 148] = 187;
        fb.data()[9 * Framebuffer::kWidth + 149] = 191;
        fb.data()[9 * Framebuffer::kWidth + 156] = 190;
        // Top fill row.
        fb.data()[10 * Framebuffer::kWidth + 16] = 98;
        fb.data()[10 * Framebuffer::kWidth + 17] = 97;
        fb.data()[10 * Framebuffer::kWidth + 18] = 101;
        fb.data()[10 * Framebuffer::kWidth + 147] = 98;
        fb.data()[10 * Framebuffer::kWidth + 148] = 97;
        fb.data()[10 * Framebuffer::kWidth + 149] = 101;
        // Left / right edges at the name row (y14-16).
        fb.data()[14 * Framebuffer::kWidth + 9] = 98;
        fb.data()[14 * Framebuffer::kWidth + 10] = 188;
        fb.data()[15 * Framebuffer::kWidth + 9] = 97;
        fb.data()[15 * Framebuffer::kWidth + 10] = 187;
        fb.data()[16 * Framebuffer::kWidth + 9] = 101;
        fb.data()[16 * Framebuffer::kWidth + 10] = 191;
        fb.data()[14 * Framebuffer::kWidth + 156] = 98;
        fb.data()[15 * Framebuffer::kWidth + 156] = 97;
        fb.data()[16 * Framebuffer::kWidth + 156] = 101;
        // Left / right edges at the MP row (y41-43).
        fb.data()[41 * Framebuffer::kWidth + 9] = 98;
        fb.data()[41 * Framebuffer::kWidth + 10] = 188;
        fb.data()[42 * Framebuffer::kWidth + 9] = 97;
        fb.data()[42 * Framebuffer::kWidth + 10] = 187;
        fb.data()[43 * Framebuffer::kWidth + 9] = 101;
        fb.data()[43 * Framebuffer::kWidth + 10] = 191;
        fb.data()[41 * Framebuffer::kWidth + 156] = 98;
        fb.data()[42 * Framebuffer::kWidth + 156] = 97;
        fb.data()[43 * Framebuffer::kWidth + 156] = 101;
        // Bottom border.
        fb.data()[49 * Framebuffer::kWidth + 9] = 99;
        fb.data()[49 * Framebuffer::kWidth + 16] = 188;
        fb.data()[49 * Framebuffer::kWidth + 17] = 187;
        fb.data()[49 * Framebuffer::kWidth + 18] = 191;
        fb.data()[49 * Framebuffer::kWidth + 146] = 188;
        fb.data()[49 * Framebuffer::kWidth + 147] = 187;
        fb.data()[49 * Framebuffer::kWidth + 148] = 191;
        // Bottom fill row.
        fb.data()[50 * Framebuffer::kWidth + 9] = 97;
        fb.data()[50 * Framebuffer::kWidth + 16] = 98;
        fb.data()[50 * Framebuffer::kWidth + 17] = 97;
        fb.data()[50 * Framebuffer::kWidth + 18] = 101;
        fb.data()[50 * Framebuffer::kWidth + 146] = 98;
        fb.data()[50 * Framebuffer::kWidth + 147] = 97;
        fb.data()[50 * Framebuffer::kWidth + 148] = 101;
        if (statusUnit_ >= 0) {
            const BattleUnit& u =
                units_[static_cast<std::size_t>(statusUnit_)];
            // Name: two 16x16 glyphs at (13,12) and (29,12),
            // main 205, shadow 76 (ink x14..28 / x30..44,
            // y13..26 in the original frame).
            if (u.nameGlyphs[0])
                blitGlyph16(fb, font_, u.nameGlyphs[0], 14, 13, 205,
                            76);
            if (u.nameGlyphs[1])
                blitGlyph16(fb, font_, u.nameGlyphs[1], 30, 13, 205,
                            76);
            // LV: "LV.NN" -- L (125,13), V (131,13), dot
            // (137,13), tens (141,13), ones (147,13). Blue
            // small font (ink x125..150, y14..20).
            if (u.level >= 0) {
                blitSmallShadow(fb, kBattleGlyph_L, 125, 13, 75);
                blitSmallShadow(fb, kBattleGlyph_V, 131, 13, 75);
                blitSmallShadow(fb, kBattleGlyph_dot, 137, 13, 75);
                const BattleGlyph* lt = smallBlueDigitStatus(u.level / 10);
                const BattleGlyph* lo = smallBlueDigitStatus(u.level % 10);
                if (lt) blitSmallShadow(fb, *lt, 141, 13, 75);
                if (lo) blitSmallShadow(fb, *lo, 147, 13, 75);
            }
            // HP/MP labels: "HP" at (13,30)/(19,30),
            // "MP" at (13,39)/(19,39). Blue small font.
            blitSmallShadow(fb, kBattleGlyph_H, 13, 30, 75);
            blitSmallShadow(fb, kBattleGlyph_P, 21, 30, 75);
            blitSmallShadow(fb, kBattleGlyph_M, 13, 39, 75);
            blitSmallShadow(fb, kBattleGlyph_P, 21, 39, 75);
            // Unit-turn bevelled bars. Outer x29..132.
            // Top edge 75, bottom edge 207, left edge 207,
            // shadow row 73 below. Inner top row: edge + fill
            // highlight + track. Middle rows: edge + fill
            // highlight + fill/track + track. Bottom-inner row:
            // edge + fill highlight + track. Fill is 102px max
            // (x30..131), fillLen = cur*101/max + 1.
            auto drawUnitBar = [&](int y0, int fillLen,
                                   std::uint8_t fillHi,
                                   std::uint8_t fillMain,
                                   std::uint8_t track) {
                const int W = Framebuffer::kWidth;
                fillRect(fb, 29, y0, 132, y0, 75);
                fillRect(fb, 29, y0 + 6, 132, y0 + 6, 207);
                for (int y = y0 + 1; y <= y0 + 6; ++y)
                    fb.data()[static_cast<std::size_t>(y) * W + 29] =
                        207;
                fillRect(fb, 29, y0 + 7, 132, y0 + 7, 73);
                if (fillLen > 0)
                    fb.data()[static_cast<std::size_t>(y0 + 1) * W +
                              30] = fillHi;
                fillRect(fb, 30 + (fillLen > 0 ? 1 : 0), y0 + 1, 132,
                         y0 + 1, track);
                for (int y = y0 + 2; y <= y0 + 4; ++y) {
                    if (fillLen > 0)
                        fb.data()[static_cast<std::size_t>(y) * W +
                                  30] = fillHi;
                    if (fillLen > 1)
                        fillRect(fb, 31, y, 30 + fillLen - 1, y,
                                 fillMain);
                    if (fillLen < 102)
                        fillRect(fb, 30 + fillLen, y, 131, y, track);
                    fb.data()[static_cast<std::size_t>(y) * W + 132] =
                        track;
                }
                if (fillLen > 0)
                    fillRect(fb, 30, y0 + 5, 30 + fillLen - 1, y0 + 5,
                             fillHi);
                if (fillLen < 102)
                    fillRect(fb, 30 + fillLen, y0 + 5, 131, y0 + 5,
                             track);
                fb.data()[static_cast<std::size_t>(y0 + 5) * W + 132] =
                    track;
            };
            if (u.hp >= 0) {
                int maxHp = (u.maxHp > 0) ? u.maxHp : u.hp;
                int fillLen = (maxHp > 0) ? (101 * u.hp / maxHp + 1)
                                          : 102;
                if (fillLen < 0) fillLen = 0;
                if (fillLen > 102) fillLen = 102;
                drawUnitBar(30, fillLen, 199, 197, 195);
                const BattleGlyph* h =
                    smallBlueDigitStatus((u.hp / 100) % 10);
                const BattleGlyph* t =
                    smallBlueDigitStatus((u.hp / 10) % 10);
                const BattleGlyph* o = smallBlueDigitStatus(u.hp % 10);
                if (h) blitSmallShadow(fb, *h, 135, 30, 75);
                if (t) blitSmallShadow(fb, *t, 141, 30, 75);
                if (o) blitSmallShadow(fb, *o, 147, 30, 75);
                // Left edge tick of the number (measured: 75 at
                // x133, y30..36 -- the bar's top edge run extends
                // 1px past the bar into the number area, and the
                // hundreds digit's left edge is a vertical 75 rule).
                for (int yy = 30; yy <= 36; ++yy)
                    fb.data()[static_cast<std::size_t>(yy) *
                                  Framebuffer::kWidth +
                              133] = 75;
            }
            if (u.mp >= 0) {
                // MP bar: maxMp 0 (hero) draws the empty slot --
                // solid red track 35 with 37 top-inner/right
                // edge -- exactly as the original frame shows.
                // MP>0 uses the yellow-green bevel measured from
                // the original mage unit-turn frame
                // (t18-orig-north/cls9-after-space.png, MP 8/8):
                // top/track 155 (142,182,20), body 157
                // (101,150,12), bottom/edge 165 (52,101,12) --
                // the same three DAC indices the independent
                // status window already uses for its MP bar.
                // (T18 audit NC-1: the old fill 37 / main 35
                // red was the empty-slot colour, wrong for MP>0.)
                int maxMp = u.maxMp;
                int fillLen = 0;
                if (maxMp > 0) {
                    fillLen = 101 * u.mp / maxMp + 1;
                    if (fillLen < 0) fillLen = 0;
                    if (fillLen > 102) fillLen = 102;
                    drawUnitBar(39, fillLen, 165, 157, 155);
                } else {
                    fillRect(fb, 29, 39, 132, 39, 75);
                    fillRect(fb, 29, 40, 29, 46, 207);
                    fillRect(fb, 30, 40, 132, 40, 37);
                    for (int y = 41; y <= 44; ++y) {
                        fillRect(fb, 30, y, 131, y, 35);
                        fb.data()[static_cast<std::size_t>(y) *
                                      Framebuffer::kWidth +
                                  132] = 37;
                    }
                    fillRect(fb, 29, 45, 132, 45, 207);
                    fillRect(fb, 29, 46, 132, 47, 73);
                }
                const BattleGlyph* h =
                    smallBlueDigitStatus((u.mp / 100) % 10);
                const BattleGlyph* t =
                    smallBlueDigitStatus((u.mp / 10) % 10);
                const BattleGlyph* o = smallBlueDigitStatus(u.mp % 10);
                if (h) blitSmallShadow(fb, *h, 135, 39, 75);
                if (t) blitSmallShadow(fb, *t, 141, 39, 75);
                if (o) blitSmallShadow(fb, *o, 147, 39, 75);
                fb.data()[39 * Framebuffer::kWidth + 133] = 75;
                fb.data()[40 * Framebuffer::kWidth + 133] = 75;
                for (int yy = 41; yy <= 45; ++yy)
                    fb.data()[static_cast<std::size_t>(yy) *
                                  Framebuffer::kWidth +
                              133] = 75;
            }
        }
        return;
    }
    if (state_ == BattleState::MenuA || state_ == BattleState::MenuB) {
        const BattleArt* icons[4];
        if (state_ == BattleState::MenuA) {
            icons[0] = &kArtGlyph_menuA_boot;
            icons[1] = &kArtGlyph_menuA_sword;
            icons[2] = &kArtGlyph_menuA_bars;
            icons[3] = &kArtGlyph_menuA_end;
        } else {
            icons[0] = &kArtGlyph_menuB_scroll;
            icons[1] = &kArtGlyph_menuB_floppyL;
            icons[2] = &kArtGlyph_menuB_floppyR;
            icons[3] = &kArtGlyph_menuB_exit;
        }
        for (int slot = 0; slot < 4; ++slot) {
            int x, y;
            menuBoxPos(slot, x, y);
            // The icon art is opaque (it includes its own border
            // and fill), so blit it whole (skip nothing).
            blitArt(fb, *icons[slot], x, y, 255);
        }
        return;
    }
    if (state_ == BattleState::Settings) {
        // The settings page (3rd menu page) uses the same four box
        // positions; its icons were not extracted as art (the page
        // was only observed in one frame). Render the menu-A boxes
        // as a placeholder is WRONG, so render nothing here and
        // note the gap: the settings page art is unextracted.
        return;
    }
    if (state_ == BattleState::Confirm) {
        // Confirm dialog: interior fill 74 (was 233: the UI blue must
        // be the non-cycled index 74, not the cycled 233 -- see
        // battle_p2.inc header), then the extracted
        // frame (border only, interior transparent) at (4,112).
        fillRect(fb, 8, 115, 311, 194, 74);
        blitArt(fb, kFrameGlyph_confirm, 4, 112, 0);
        // Portrait (left, x 4..95, y 115..194). March uses the
        // hero portrait; END / war-report / leave use the
        // brown-haired portrait.
        const BattleArt* portrait =
            (confirm_ == ConfirmKind::March)
                ? &kArtGlyph_portrait_hero
                : &kArtGlyph_portrait_brown;
        blitArt(fb, *portrait, 4, 115, 255);
        // Text (grid origin (99,127), 16x16 glyphs, main 205,
        // shadow 76).
        const std::uint16_t* text = nullptr;
        std::size_t n = 0;
        switch (confirm_) {
            case ConfirmKind::March:
                text = kTextMarch;
                n = sizeof(kTextMarch) / sizeof(kTextMarch[0]);
                break;
            case ConfirmKind::EndTurn:
                text = kTextEnd;
                n = sizeof(kTextEnd) / sizeof(kTextEnd[0]);
                break;
            case ConfirmKind::WarReport:
                text = kTextWar;
                n = sizeof(kTextWar) / sizeof(kTextWar[0]);
                break;
            case ConfirmKind::Leave:
                text = kTextLeave;
                n = sizeof(kTextLeave) / sizeof(kTextLeave[0]);
                break;
            case ConfirmKind::Record:
                text = kTextRecord;
                n = sizeof(kTextRecord) / sizeof(kTextRecord[0]);
                break;
        }
        for (std::size_t i = 0; i < n; ++i)
            blitGlyph16(fb, font_, text[i], 99 + 16 * static_cast<int>(i),
                        127, 205, 76);
        // YES / NO buttons (24x16) at (232,168) and (264,168).
        blitArt(fb, kArtGlyph_btn_yes, 232, 168, 255);
        blitArt(fb, kArtGlyph_btn_no, 264, 168, 255);
        return;
    }
    if (state_ == BattleState::WarReport) {
        renderWarReport(fb);
        return;
    }
    if (state_ == BattleState::EnemyPhase) {
        // fd2-4 task 13: the banner is now on screen; the s5 dialogue
        // plays only after this (the original shows s5 ~4 s after
        // the T5 banner).
        enemyPhaseBannerShown_ = true;
        blitArt(fb, kBannerGlyph_enemy, 97, 87, 0);
        return;
    }
    if (state_ == BattleState::PlayerPhase) {
        blitArt(fb, kBannerGlyph_player, 93, 87, 0);
        return;
    }
    if (state_ == BattleState::P1) {
        // p1: move-range blob for the acting unit (live BFS),
        // cursor ring on the cursor tile (from the map render).
        renderP1Range(fb);
        return;
    }
    if (state_ == BattleState::P2) {
        renderP2(fb);
        return;
    }
    if (state_ == BattleState::ItemMenu) {
        renderItemMenu(fb);
        return;
    }
    if (state_ == BattleState::ItemPicker) {
        renderItemPicker(fb);
        return;
    }
    if (state_ == BattleState::MagicMenu) {
        renderMagicMenu(fb);
        return;
    }
    if (state_ == BattleState::Overview) {
        renderOverview(fb);
        return;
    }
    if (state_ == BattleState::StatusClose) {
        renderStatusClose(fb);
        return;
    }
    if (state_ == BattleState::TargetSelect) {
        // Target select: the map render already shows the ring
        // (target bracket) on the target tile and the target's
        // portrait + HP in the HUD. Nothing extra to draw.
        return;
    }
}

// War-report screen (verified layout, f7E-menu-space-ret):
//   title bar "MAP·04 TURN·NNN": box x 111..208, y 19..35, fill 74
//   main box: x ~76..243, y 37..157, fill 74; the four phrases
//     (16x16 font) and the bottom counts (small font).
//   bottom bar "ENEMY:nn FRIEND:nn NPC:nn": box y 155..170
//   "100000083" number: box x 131..189, y 174..186
// The screen frame (idx 254, y 0-3 and 196-199) is the global
// screen border and is NOT drawn here (it belongs to the outer
// frame, which the original draws over the map).
void Battle::renderWarReport(Framebuffer& fb) const {
    // Title bar: interior fill, then the extracted frame.
    fillRect(fb, 112, 22, 207, 32, 74);
    blitArt(fb, kFrameGlyph_war_title, 109, 19, 0);
    // Title text "MAP·04 TURN·NNN": letters blue, digits gold.
    // Every glyph is at its MEASURED x (the font is proportional;
    // a uniform advance does not reproduce the layout). The turn
    // digits are at fixed x (188/194/200).
    {
        struct Pos {
            const BattleGlyph* g;
            int x;
        };
        const Pos prefix[] = {
            {&kBattleGlyph_M, 113}, {&kBattleGlyph_A, 122},
            {&kBattleGlyph_P, 129}, {&kBattleGlyph_dot, 138},
            {&kBattleGlyph_d0, 143}, {&kBattleGlyph_d4, 149},
            {&kBattleGlyph_T, 158}, {&kBattleGlyph_U, 163},
            {&kBattleGlyph_R, 169}, {&kBattleGlyph_N, 175},
            {&kBattleGlyph_dot, 183},
        };
        for (const auto& p : prefix) blitSmall(fb, *p.g, p.x, 24);
        int t = turn_;
        int d[3] = {t / 100, (t / 10) % 10, t % 10};
        int dx = 188;
        for (int i = 0; i < 3; ++i) {
            const BattleGlyph* g = smallGoldDigit(d[i]);
            if (g) blitSmall(fb, *g, dx, 24);
            dx += 6;
        }
    }
    // Main box: interior fill, then the extracted frame.
    fillRect(fb, 78, 40, 241, 150, 74);
    blitArt(fb, kFrameGlyph_war_main, 75, 37, 0);
    // Headers (static art) and values (16x16 font, main 205,
    // shadow 76).
    blitArt(fb, kWarGlyph_header_win, 122, 43, 255);
    blitArt(fb, kWarGlyph_header_lose, 122, 97, 255);
    {
        const std::uint16_t winVal[3] = {0x185, 0x16a, 0x222};
        const std::uint16_t loseVal[4] = {0x024, 0x025, 0x204, 0x205};
        for (int i = 0; i < 3; ++i)
            blitGlyph16(fb, font_, winVal[i], 80 + 16 * i, 61, 205, 76);
        for (int i = 0; i < 4; ++i)
            blitGlyph16(fb, font_, loseVal[i], 80 + 16 * i, 116, 205, 76);
    }
    // Bottom bar: interior fill, then the extracted frame.
    fillRect(fb, 78, 158, 241, 167, 74);
    blitArt(fb, kFrameGlyph_war_bottom, 75, 155, 0);
    // Bottom counts at their MEASURED positions. The counts are the
    // verified constants 17/07/00 (the full armies, not the 7
    // visible southern units -- see the note in the header).
    {
        struct Pos {
            const BattleGlyph* g;
            int x;
        };
        const Pos labels[] = {
            {&kBattleGlyph_E, 79}, {&kBattleGlyph_N, 85},
            {&kBattleGlyph_E, 91}, {&kBattleGlyph_M, 97},
            {&kBattleGlyph_Y, 105}, {&kBattleGlyph_colon, 114},
            {&kBattleGlyph_F, 138}, {&kBattleGlyph_R, 144},
            {&kBattleGlyph_I, 150}, {&kBattleGlyph_E, 155},
            {&kBattleGlyph_N, 161}, {&kBattleGlyph_D, 167},
            {&kBattleGlyph_colon, 176}, {&kBattleGlyph_N, 200},
            {&kBattleGlyph_P, 207}, {&kBattleGlyph_C, 214},
            {&kBattleGlyph_colon, 223},
        };
        for (const auto& p : labels) blitSmall(fb, *p.g, p.x, 159);
        // Count digits (gold) at fixed x: ENEMY 120/126, FRIEND
        // 182/188, NPC 228/234.
        const int countX[6] = {120, 126, 182, 188, 228, 234};
        const int countD[6] = {1, 7, 0, 7, 0, 0};
        for (int i = 0; i < 6; ++i) {
            const BattleGlyph* g = smallGoldDigit(countD[i]);
            if (g) blitSmall(fb, *g, countX[i], 159);
        }
    }
    // "100000083" number box: interior fill, then the frame.
    fillRect(fb, 132, 175, 188, 183, 74);
    blitArt(fb, kFrameGlyph_war_num, 131, 174, 0);
    {
        // The number is the verified constant "100000083".
        const char* num = "100000083";
        // Proportional positions (measured from the original):
        // the "1" is narrower, so the advance after it is 7, then
        // 6 for the rest. (A uniform +6 put every digit after the
        // "1" 1px too far left.)
        const int numX[9] = {133, 140, 146, 152, 158, 164, 170, 176, 182};
        for (int i = 0; num[i]; ++i) {
            const BattleGlyph* g = smallBlueDigit(num[i] - '0');
            if (g) blitSmall(fb, *g, numX[i], 176);
        }
    }
}
