#pragma once
// F7 battle (verified 2026-12-03, see verification/f7-battle/F7-ANALYSIS.md):
//   Battle state machine for the map-3 CONTINUE wild map:
//     Map -> (Return on the un-acted hero, or on an empty tile)
//       -> MenuA (action menu, 4 icons)
//     Map -> (Return on any other unit: enemy, acted unit, or
//       non-hero friendly even when un-acted) -> Status (status
//       window + move-range blob) -- F7-ANALYSIS §7; the old
//       "un-acted friendly -> MenuA" rule was wrong for non-hero
//       friendlies (u1 at (10,17) looked like "enemy C" in F
//       coordinates, which hid the gap).
//     MenuA -> direction+Return -> Confirm (march / END / settings / MenuB)
//     MenuA -> Up/Space+Return -> MenuB (system menu, 4 icons)
//     MenuB -> Right+Return -> Confirm (war report) / Return -> WarReport
//     Confirm YES -> march redeploy / END (enemy phase) / war report
//     Map -> (Return on an acted/enemy unit) -> Status (status window
//       + move-range blob)
//   The state machine is data-driven from the verified original
//   behaviour; every transition below is labelled with its evidence.
//
//   BLOCKED (explicit stubs, NOT implemented -- see F7-ANALYSIS.md):
//     * Attack (IMPLEMENTED 2026-12-03, F7 combat): the trigger is
//       p1, not MenuA. Return on an un-acted friendly unit opens
//       the status window; Up from the status window enters p1
//       (FUN_00018890), p1 moves the cursor one tile per arrow
//       key, Return on an in-range tile walks (Case C) or opens p2
//       in place (Case A), and p2 Up + Return opens the target
//       select. Attack was verified live in X3 (L at (8,10) killed
//       the (8,9) soldier). See F7-IMPLEMENT-2026-12-03.md.
//
//   T17 (fd2-4 task 17, first battle only -- heroMenuA_ false):
//   the opening battle uses the ORIGINAL live battle controls
//   (REA T17-REA-BATTLE-CONTROLS.md), NOT the X3 flow above:
//     Space == Return (0x117e7). On an un-acted friendly, either
//       key enters the unit turn (FUN_00018890): the left-top
//       status window (0x18b84 + 0x18c6d, fill 99, blue panel 73)
//       + the 20-step blob remap cycle, until ANY key; that key
//       is then processed by p1 (peek, not consumed).
//     p1 (FUN_000115b6 mode 4): arrows move the cursor 1 tile;
//       Return/Space confirms (Case A in place, Case C walk);
//       Escape cancels and returns the cursor to the unit origin.
//     p2 (FUN_00018d8c): 4 options around the unit (attack Up,
//       magic Left, item Right, standby Down); direction keys are
//       direct-select hotkeys; a DISABLED slot does NOT switch the
//       selection; the selected icon blinks between two variants
//       (~165 ms/phase). Escape with no item used restores the
//       unit to its walk origin and REOPENS the unit turn.
//     Map Escape jumps to the next un-acted friendly.
//   X3 (heroMenuA_ true) keeps the F7 flow above (Space -> MenuB,
//   hero -> MenuA, Status Up -> p1, p2 Escape -> Map) so the
//   accept_f7 regression is unchanged.
//     * Damage / hit formula: implemented from the FUN_0002f7b6
//       decompile (calcDamage, UNVERIFIED -- no measured damage
//       value yet; see F7-IMPLEMENT-PLAN §6.3).
//     * Move-range BFS: implemented (flood over the terrain-cost
//       table, FDSHAP entry 7 + moveRec); verified against the u1
//       17-tile and hero-post-march 26-tile sets. The blob is
//       still rendered from the two VERIFIED range sets in the
//       status window (hardcoded, to protect the 1329 regression);
//       p1 uses the live BFS.
//     * Enemy AI: transliterated from the original
//       (1d8ba/13a9f/14ef0/14237/1598a/1548e/15311/14b78/14121/
//       13e9c, see F7-ENEMY-AI-2026-12-03.md). Replaces the
//       old greedy-south model (6/16 turn-3 tiles); the
//       transliteration reproduces the verified turn-3
//       distribution 16/16 in the L-surviving branch.
//     * The phase-banner map darkening is a palette effect whose exact
//       rule is UNCONFIRMED; the banner text itself is pixel-exact,
//       the darkening is not reproduced.
//     * The YES-response typewriter dialogs (e.g. "那麼全軍發動吧！")
//       are transient FDTXT dialogs and are not rendered here.
//     * Gold small-font digits 3/5/6/8/9 are UNOBSERVED in the war
//       report and are absent from battle_font.inc; the war report
//       renders a blank for them (turns 1-2 only need 0/1/2/4/7,
//       which are verified).
#include <array>
#include <cstddef>
#include <cstdint>
#include <map>
#include <string>
#include <vector>

#include "dat.h"
#include "image.h"
#include "map.h"
#include "sprite.h"
#include "text.h"

// A static palette-index bitmap (menu icon, button, portrait,
// banner, war-report header strip). `pixels` is w*h palette
// indices, row-major. The skip/transparent index is decided by
// the caller (see battle.cpp blitArt).
struct BattleArt {
    int w;
    int h;
    const std::uint8_t* pixels;
};

// One battle unit. Positions/numbers are the verified map-3 state
// (S coordinates, save-decrypted -- see F7-IMPLEMENT-PLAN §2);
// HP/MP/level are from the save (status windows agree for u0/u1).
// Combat stats (F7, 2026-12-03): AP/DP/HIT/EV/MV and the weapon
// record are save-decrypted and cross-checked 24/24 against the
// FD2.EXE weapon table at file offset 0x792c1 (see
// F7-UNBLOCK-2-STATIC.md §1). critIdx is the save record byte 0x20;
// the crit chance is kCritTable[critIdx-1] (FUN_0002f7b6,
// table at EXE obj2+0x24a8, file offset 0x774bc).
// Enemy HUD numbers are taken as HP (X3 p1 probes: soldiers 070,
// mages 030 -- equal to HP; whether the HUD number is HP or a
// separate field is UNVERIFIED, see F7-IMPLEMENT-2026-12-03.md §5).
struct BattleUnit {
    int x, y;        // map tile
    int iconBase;    // FDICON base (down-facing idle A frame)
    int number;      // HUD 3-digit number, or -1 if unverified
    int hp, mp;      // current HP/MP, or -1 if unverified
    int level;       // or -1 if unverified
    bool isEnemy;
    bool acted;      // has acted this turn
    // Name as two 16x16 font glyph indices (0 = unverified).
    // Hero 索爾 = 0x024/0x025; u1 (friendly mage) = 0x035/0x036
    // (verified by 0-diff template match on the status window).
    std::uint16_t nameGlyphs[2] = {0, 0};
    // Max HP/MP for the status bar (fill = 101*hp/maxHp).
    // u1 51/24 is verified full; others are -1 (unknown,
    // bar drawn full as a placeholder).
    int maxHp = -1, maxMp = -1;
    // --- F7 combat fields (save-decrypted; see note above) ---
    int cls = 0;       // unit class (save byte 0x07)
    int ap = 0, dp = 0, hit = 0, ev = 0, mv = 4;  // stored stats
    int moveIdx = 5;   // move-record index (FD2.EXE 0x7a65a; 3 for u2)
    int weaponId = -1; // equipped weapon id, or -1 = none
    int weaponMinR = 1, weaponMaxR = 1;  // weapon record bytes 0xb/0xc
    int weaponType = 0, weaponParam = 0; // weapon record bytes 0x09/0x0a
    int critIdx = 1;   // save byte 0x20 (crit-table index + 1)
    bool hasSpells = false;  // any spell bits set (save spell bytes)
    bool hasItems = false;   // any carried item (save item slots)
    // --- F7 enemy-AI fields (save-decrypted 2026-12-03; see
    // F7-ENEMY-AI-2026-12-03.md §1.2 / §3.1) ---
    int aiByte = 0;    // save byte 0x34 (AI mode = low nibble;
                       // 0x40 = heal/status-cast branch in 14ef0)
    int b1f = 1;       // save byte 0x1f (FUN_0001f183 gate)
    int b25 = 0, b26 = 0, b27 = 0;  // save bytes 0x25/0x26/0x27
                       // (status turns / acted-lock / silence)
    int mvrec = 5;     // save byte 0x20 (move-record index; also
                       // the spell-damage factor-table index)
    // --- fd2-4 task 14: faction + targetability (original byte+6
    //     faction and the p2-target rules; see T14-BOSS.md §4/§5) ---
    // faction: 0 = enemy group B (counts toward the victory hook
    // 0x205b4), 1 = enemy group A (does NOT count), 2 = friendly.
    // Default 0 keeps every pre-existing unit's victory behaviour:
    // all old tables predate factions and their enemies all count.
    int faction = 0;
    // targetable: false = the unit can never be an attack target
    // (the opening boss: battle 44/45, p2 attack disabled in range
    // even at 1-2 tiles). Default true.
    bool targetable = true;
    // fd2-4 task 18: disappeared (original unit-record byte+5
    // bit 0): the unit is in the table but not on the map -- not
    // drawn, not acting, not targetable, not counted for victory
    // or the s3 trigger, and no overview dot (the original's
    // overview filter is (unit[5]&1)==0). The opening battle's
    // (4,23) soldier is disappeared from T1 (T18-INVESTIGATION
    // §2/§4: still disappeared at T3, HP 28/28, unmoved).
    // Default false: every pre-existing unit is visible.
    bool disappeared = false;
    int saveIdx = -1;  // save-order index 0..23: stable identity
                       // across combat erasures (units_ shifts)
    std::vector<int> spells;  // spell ids (save bytes 0x1a..0x1e,
                       // byte order 0..4, bit order 0..7)
    // T17-fix (audit NC 5): carried items (save bytes 0x0a..0x19,
    // 8 slots x 2 bytes; +0xa flag 0x80 = empty, +0xb = item id).
    // For the first battle the hero carries: short sword (weapon,
    // +AP 010), leather armour (+DP 008), herb (id 192, +HP 040).
    // `equipped` marks the weapon/armour slots (flag 0x40).
    struct CarriedItem {
        int id = -1;       // item id, or -1 = empty slot
        bool equipped = false;
    };
    std::vector<CarriedItem> items;
};

// FUN_0004ebe3: the original's 16-bit LFSR RNG. next() returns
// rol16(state - 0x6fec, 3) and stores it back as the new state.
// The initial state is UNVERIFIED (it comes from the DOS runtime);
// the port's default seed is fixed (see Battle::setRngSeed) so
// scripted replays are deterministic. Seedable for the damage
// cross-check interface (see calcDamage).
class CombatRng {
public:
    explicit CombatRng(std::uint16_t seed = 1) : state_(seed) {}
    void seed(std::uint16_t s) { state_ = s; }
    std::uint16_t state() const { return state_; }
    std::uint16_t next();

private:
    std::uint16_t state_;
};

// FUN_0002f7b6 damage calculation (decompiled; UNVERIFIED -- no
// measured damage value exists yet, see F7-IMPLEMENT-PLAN §6.3 and
// F7-IMPLEMENT-2026-12-03.md §4). Parameterised so the parallel
// damage-capture run can be checked against it without touching the
// state machine: calcDamage() is a pure function of its inputs.
//   ap/dp are terrain-adjusted inside (tables kTerrainAttPct /
//   kTerrainDefPct, FD2.EXE obj2+0x1a12 / +0x1a2a, indexed by the
//   FDSHAP entry-7 movement category of each unit's tile).
//   hit: rng()%100 < HIT-EV. On a hit, crit: rng()%100 < critChance
//   halves the defender's DP. damage = (AP-DP)*9/10 (floor 0) +
//   rng()%(damage/9). Weapon type 2 (status): before the hit roll,
//   rng()%100 < param sets statusEffect (target byte 0x25 =
//   rng()%4+2); type 4 (crit bonus): critChance += param;
//   type 3 (special): special = true. Double attack (3%,
//   FUN_0002e2b0) is NOT part of calcDamage; the caller rolls it.
struct DamageResult {
    bool hit = false;
    bool crit = false;
    bool statusEffect = false;
    bool special = false;
    int damage = 0;
    int targetHpAfter = 0;
    int critChance = 0;
    int adjAp = 0, adjDp = 0;
};

DamageResult calcDamage(const BattleUnit& attacker,
                        const BattleUnit& defender, int attTerrainCat,
                        int defTerrainCat, CombatRng& rng);

// One resolved combat (attacker -> target), for logging / tests.
struct CombatResult {
    int attackerIdx = -1, targetIdx = -1;
    bool hit = false, crit = false, killed = false;
    bool doubleAttack = false, countered = false;
    int damage = 0, counterDamage = 0;
    int targetHpAfter = -1, attackerHpAfter = -1;
    std::uint16_t rngStateAfter = 0;
};

// Battle outcome (T5, 2026-12-03): the F7 engine had no battle-end
// handling -- a battle with all enemies dead just continued. The
// opening battle needs a clear win/lose exit, so Battle tracks the
// result (checked after every combat resolution and after the enemy
// phase). Victory = no enemies remain; Defeat = no friendlies remain.
// What the game does AFTER the first battle (story continuation) is
// beyond the opening goal's scope; the caller exits cleanly on either.
enum class BattleResult {
    InProgress,
    Victory,
    Defeat,
};

enum class BattleState {
    Map,         // cursor on the map (F4 rules)
    MenuA,       // action menu (4 icons around the cursor tile)
    MenuB,       // system menu (4 icons)
    Settings,    // settings page (3rd menu page)
    Confirm,     // YES/NO confirm dialog
    Status,      // independent status window (0x17aed, right-top
                 // fill 73, NO blob; enemy/acted unit, any key -> Map)
    WarReport,   // war report screen
    EnemyPhase,  // ENEMY PHASE banner
    PlayerPhase, // PLAYER PHASE banner
    P1,          // p1 cursor: pick the destination tile for the
                 // acting unit (FUN_000115b6; walk or Case A)
    P2,          // p2 action menu: attack / magic / item / standby
                 // (FUN_00018d8c, flags[0..2])
    TargetSelect,  // target selection after choosing attack
                   // (FUN_000115b6(0, count, list))
    UnitTurn,    // T17: unit-turn entry display (0x18b84 + 0x18c6d):
                 // left-top status window (fill 99) + move-range
                 // blob; ANY key exits and that key is processed by
                 // p1 (peek, not consumed). Opening battle only
                 // (!heroMenuA_); X3 keeps the Status/Up flow.
                 // NOTE: appended last on purpose -- inserting it
                 // earlier would shift every later state's numeric
                 // value, and drivers (accept_f7's target-probe
                 // regex state=11, --battle-sequence logs) depend
                 // on those numbers.
    Walking,     // T17-fix (audit NC 2): step-by-step walk animation
                 // (0x13488): the unit moves along its findPath
                 // path one tile at a time, ~150 ms/step, sprite
                 // interpolating pixel-by-pixel. Opening battle only
                 // (!heroMenuA_); X3 keeps the instant walk.
                 // Appended after UnitTurn for the same reason.
    ItemMenu,    // T17-fix (audit NC 5): p2 item submenu (0x1bbdc):
                 // second four-box menu (USE/GIVE/EQUIP/DISCARD)
                 // around the unit, same spread + blink as p2.
                 // Appended after Walking for the same reason.
    ItemPicker,  // T17-fix (audit NC 5): item picker (0x1b932): the
                 // full status screen listing the unit's items;
                 // Up/Down select, Space confirms, Esc cancels.
    MagicMenu,   // T17-fix (audit NC 5): magic submenu (0x1cff0):
                 // spell table (3 cols x 4 rows) on the status
                 // screen. Hero has no spells in the first battle,
                 // so this cannot be opened there.
    Overview,    // T17-fix (audit NC 7): full-map overview (0x2000a):
                 // the whole map scaled down (96x96 at (112,52) for
                 // 24x24), unit dots, any key closes.
    StatusClose, // T17-fix (audit NC 6): the 7-frame close animation
                 // of the independent status window (0x17aed).
};  // NOTE: these are int values; see the doc comment above.

enum class ConfirmKind {
    March,      // 決定要行軍嗎？
    EndTurn,    // 要結束本回合的行動嗎？
    WarReport,  // 要看該戰況嗎？
    Leave,      // 要離開戰場嗎？
    Record,     // 要記錄戰況嗎？ (from MenuB; text verified, target untested)
};

// A verified move-range set: the highlighted tiles for one unit in
// one measured state. Rows are map y, values are map x.
struct RangeSet {
    int unitX, unitY;  // the unit the set belongs to
    // (y, x) pairs, sorted.
    std::vector<std::pair<int, int>> tiles;
};

// The battle state machine + renderer. Owns the mutable unit table
// (a copy of kMap3Units) and drives the MapView it wraps.
class Battle {
public:
    // view must already have map 3 loaded; font is the FDOTHER
    // entry-4 font table (for confirm / war-report text). icons is
    // the FDICON set (may be nullptr: then no sprites are drawn).
    // The Battle owns a mutable MapUnit mirror of the unit table
    // (so a march redeployment updates the sprites the MapView
    // draws); the mirror is installed on the view via setSprites.
    Battle(MapView& view, const FontTable& font, const IconSet* icons);
    BattleState state() const { return state_; }
    int turn() const { return turn_; }
    const std::vector<BattleUnit>& units() const { return units_; }
    // --- T5: opening-battle setup -----------------------------------
    // Replaces the unit table (the constructor loads the X3 map-3
    // table). The caller provides the full BattleUnit records
    // (positions, stats, faction); saveIdx is reassigned 0..n-1 in
    // array order and the map mirror is rebuilt. Resets the battle
    // state (turn 1, Map, no selection, result InProgress).
    void setUnits(const std::vector<BattleUnit>& units);
    // HUD visibility override (T5): the opening battle shows no HUD
    // for ~2 s after the cut-in (the original's setup phase; T5
    // audit clean re-measurement 1.89 s, overturning the T1 ~5 s
    // claim), then the HUD appears. Default true (X3 behaviour
    // unchanged).
    void setHudVisible(bool v) { hudVisible_ = v; }
    // Battle outcome (T5): InProgress until all enemies (Victory)
    // or all friendlies (Defeat) are gone.
    BattleResult result() const { return result_; }
    // Phase-reset camera / cursor (T5): after the player phase the
    // camera returns to the battle's initial view and the cursor to
    // the hero's tile. Defaults are the X3 values (96,240)/(10,16);
    // the opening battle sets (0,312)/(7,14).
    void setInitialCamera(int x, int y) {
        initCamX_ = x;
        initCamY_ = y;
    }
    void setHeroTile(int x, int y) {
        heroX_ = x;
        heroY_ = y;
    }
    // March formation (T5): the friendly redeployment tiles (in unit
    // order, friendlies first) and the post-march camera. Defaults
    // are the X3 kMarchPos / (96,216). The opening battle's march
    // formation is UNVERIFIED (measured from the original if
    // possible; otherwise the deployment tiles).
    void setMarchFormation(const std::vector<std::pair<int, int>>& pos,
                           int camX, int camY) {
        marchPos_ = pos;
        marchCamX_ = camX;
        marchCamY_ = camY;
    }
    // Hero MenuA (T5): whether Return on the un-acted hero (unit
    // index 0) opens MenuA (march/END/settings/MenuB) instead of the
    // status window. Default true = the F7 X3 behaviour (verified:
    // Return on the X3 hero opens MenuA). The opening battle sets
    // false: the original's map handler (FUN_000117e7) sends Return
    // on ANY un-acted friendly (save byte 6 == 2, which includes
    // the hero) to the p1 action executor (FUN_00018890), and the
    // hero must be able to attack in the opening battle -- MenuA
    // has no attack option. The F7 X3 hero->MenuA observation is
    // kept for the X3 battle; whether the opening hero opens MenuA
    // or the status window is confirmed by the live original probe
    // (T5 verification) and recorded there.
    void setHeroOpensMenuA(bool v) { heroMenuA_ = v; }
    // R2 (T5 audit): after a march the original auto-enters the enemy
    // phase ~5.4 s later and shows the ENEMY PHASE banner; the port
    // used to wait for a manual END. Battle has no clock, so the main
    // loop feeds it the time once per frame via noteTick(nowMs);
    // doMarch() arms the timer and maybeAutoEnemyPhase() fires it
    // once the delay has elapsed and the battle is back on the map
    // (state Map). The delay is 0 (disabled) unless set; the opening
    // battle sets 5400 ms via loadOpeningBattle, X3 leaves it 0 so
    // accept_f7 is unchanged. The manual END path is untouched (it
    // disarms the timer by leaving Map state). (The 10000 ms value
    // used first came from the T5 first-round coarse 10 s upper
    // bound; the audit's precise re-measurement is 5.4 s.)
    void setMarchAutoPhaseDelayMs(std::uint32_t ms) {
        marchAutoPhaseDelayMs_ = ms;
    }
    void noteTick(std::uint32_t nowMs) {
        lastTickMs_ = nowMs;
        // T17: the blob frame counter _DAT_00003c1f is free-running,
        // +1 every 3 DOS ticks (~165 ms). The step (0-19) selects
        // the remap table through kBlobCycle (battle.cpp).
        blobStep_ = static_cast<int>((nowMs / 165) % 20);
        // T17-fix: advance the time-based animations (p2 spread,
        // walk steps). tickWalk/tickSpread live in battle.cpp; they
        // set animDirty_ when a frame advances so the main loop
        // re-renders even with no keypress.
        tickAnimations(nowMs);
    }
    // True when an animation advanced since the last render (the
    // main loop re-renders on it, like the blob-step change).
    // Reading it clears it.
    bool takeAnimDirty() {
        bool d = animDirty_;
        animDirty_ = false;
        return d;
    }
    // A log line produced by noteTick (walk completion). Returns it
    // once, then clears it; empty when there is none.
    std::string takePendingLog() {
        std::string s = pendingLog_;
        pendingLog_.clear();
        return s;
    }
    // Current blob remap table id (0-10) for this tick.
    int blobTable() const;
    // Current blob cycle step (0-19), for the main loop's periodic
    // redraw: the blob remap and the p2 selected-icon blink both
    // advance with this step (~165 ms), so the frame must be
    // re-rendered when it changes even with no keypress.
    int blobStep() const { return blobStep_; }
    void maybeAutoEnemyPhase();
    // --- T5: opening battle (first battle, map 00) ----------------
    // Load the 12 opening-battle units (kOpeningBattleUnits: hero,
    // mage, friend, white-blue reinforcement, 4 north soldiers,
    // 3 south soldiers, 1 disappeared soldier),
    // camera (0,312), hero tile (7,14), the placeholder march
    // formation, and the hero status route (the hero must be able
    // to attack -- see setHeroOpensMenuA). Resets the battle state
    // (turn 1, result InProgress). The caller shows the HUD after
    // the ~2 s cut-in delay via setHudVisible(true).
    void loadOpeningBattle();
    // The unit whose menu/status is open, or nullptr.
    const BattleUnit* selectedUnit() const;
    // --- fd2-4 task 12: s3 reinforcement event (first battle) ------
    // The original plays s11 b0 + s3 b0-b11 at the start of the T3
    // enemy phase (right after the player ENDs turn 3), provided all
    // 3 original soldiers died within T2 (S1-TIMING, battle 11/16/45).
    // Battle only flags the event; the caller (runOpeningBattle,
    // which owns the dialogue machinery) plays it and then calls
    // spawnS3Reinforcements(). Armed only by loadOpeningBattle.
    //   hasPendingStoryEvent(): true from the T3 END confirm until
    //     the caller clears it (after the dialogue + spawn).
    //   spawnS3Reinforcements(): adds the 4 new soldiers
    //     (6,10)/(6,11)/(7,11)/(8,11) as enemy units (acted=true so
    //     they skip the T3 enemy phase -- the original shows them
    //     unmoved at T4 start) and the father/son as map NPC sprites
    //     (11,12) FDICON 36 / (11,13) FDICON 12
    //     (e1-s3-s11/T12-FATHER-SON-POS.md). NPCs are not battle
    //     units: they never act, are never attacked, and do not count
    //     for victory.
    //   renderMapOnly(): map + sprites, no HUD/cursor/banner -- the
    //     dialogue backdrop for the story event (the original s3
    //     frames show the bare map behind the dialogue box).
    //   applyScenarioOpeningS3(): acceptance harness: the T3-end
    //     state (3 original soldiers dead, turn 3, map) so the
    //     trigger can be tested without playing two turns of
    //     unverified combat.
    bool hasPendingStoryEvent() const { return s3EventPending_; }
    void clearPendingStoryEvent() { s3EventPending_ = false; }
    void spawnS3Reinforcements();
    void renderMapOnly(Framebuffer& fb) const;
    void applyScenarioOpeningS3();
    // --- fd2-4 task 14: wave/boss acceptance harnesses -------------
    // applyScenarioOpeningT6(): the T6-start state (boss + 4 s3
    // reinforcements + 4 SE soldiers on the map, s6 armed) for the
    // north-wave spawn + boss departure test.
    void applyScenarioOpeningT6();
    // applyScenarioOpeningFinal(): the T7-start state (friendlies
    // only, board clear of faction-0, SE + north spawned) for the
    // final-wave spawn + waves-exhausted victory test.
    void applyScenarioOpeningFinal();
    // applyScenarioOpeningAGroup(): the faction-1 victory test (3
    // friendlies + 4 A-group only, waves exhausted, 0 faction-0).
    void applyScenarioOpeningAGroup();
    // applyScenarioOpeningDefeat(): the defeat-transition test
    // (T6-start state, friendlies at 5 HP).
    void applyScenarioOpeningDefeat();
    // --- fd2-4 task 14: waves, boss departure, victory --------------
    // Called when an enemy phase starts (confirmYes EndTurn and
    // maybeAutoEnemyPhase): spawns the wave scheduled for this turn
    // (SE at T4, north at T6, final when the turn started with 0
    // living faction-0 enemies) and removes the boss at T6.
    // Spawned units have acted=true, so they skip their spawn
    // phase (same rule as the s3 reinforcements).
    void maybeSpawnWaves();
    // Living enemies with faction 0 (the victory-hook group).
    int livingFaction0Count() const;
    // True when the wave schedule is done: every scheduled wave has
    // spawned. Non-opening battles have no schedule, so this is true
    // for them (checkBattleEnd then reduces to the old rule).
    bool wavesExhausted() const;
    // One wave unit at (x, y) (free-tile fallback); the SE wave
    // (T4), the north wave (T6) and the final wave (turn >= 7 that
    // started with 0 living faction-0 enemies).
    int spawnWaveUnit(const BattleUnit& tmpl, int x, int y);
    void spawnSEWave();
    void spawnNorthWave();
    void spawnFinalWave();
    // --- fd2-4 task 13: s5 boss appearance + s6 kingdom team -------
    // Measured (T13-S5-TRIGGER-CUTIN.md, T13-S5-S8-SEQUENCE.md,
    // T13-S6-S7-S8-FRAMES.md; battle 49/51/55/56/58/59/60/125):
    //   * s5 trigger: ANY friendly attacks a T3 reinforcement soldier
    //     in T4 (attack itself triggers; a kill is NOT required --
    //     the target survived in all 7 measured runs; the attacker
    //     need not be the hero -- white-blue attacked in 5 runs).
    //   * s5 plays in the T5 enemy phase, ~4 s AFTER the ENEMY PHASE
    //     banner (5 runs: +3.70..+4.18 s), 11 blocks, one page each.
    //     Battle only flags the event; the caller plays the boss
    //     cut-in (FDOTHER entry 100) + sub 5 and then arms s6.
    //   * s6 plays at T6, after the END confirm, BEFORE the ENEMY
    //     PHASE banner (the same pre-banner slot as s3 at T3),
    //     6 blocks / 7 pages (b2 spans 2 pages), only when s5 played.
    //   * s7/s8 do NOT play in combat (6 runs, 1077 frames, zero
    //     hits); they play only at battle end, so they are NOT part
    //     of this event -- they belong to the post-battle flow
    //     (task 15). No post-s5 repositioning: the audit's
    //     "boss (11,13), soldiers (3,16)/(4,16)/(6,17), camera
    //     (24,264)" was a battle-16 bot coordinate artifact (all 7
    //     units offset (+1,-2) = the camera misread); three clean
    //     runs show no such shift, so nothing is moved here.
    //   hasPendingS5Event(): true from the T4 attack until the caller
    //     clears it (after the cut-in + dialogue). It plays only in
    //     the T5 enemy phase (turn == 5, gated in applyKey and in the
    //     caller): the T4 enemy phase and the T5 player phase run
    //     first, as in the original. The caller also gates playback
    //     on enemyPhaseBannerShown() (set by render() when it draws
    //     the banner, cleared on entering/leaving the phase), so the
    //     dialogue plays after the banner, not at the END confirm.
    //   hasPendingS6Event(): true from the T6 END confirm until the
    //     caller clears it (after the dialogue). Armed by armS6Event()
    //     (called by the caller after s5 plays).
    //   hasPendingS4Event(): true from the T4 END confirm (or the
    //     T4 march auto-enemy-phase) until the caller clears it
    //     (after the dialogue). fd2-4 task 20: fixed schedule (turn
    //     4, event 1, phase 0) -- no attack/death condition
    //     (T20-INVESTIGATION.md). It plays only in the T4 enemy
    //     phase (turn == 4, gated in applyKey and in the caller),
    //     after the ENEMY PHASE banner (enemyPhaseBannerShown).
    bool hasPendingS4Event() const { return s4EventPending_; }
    void clearPendingS4Event() { s4EventPending_ = false; }
    // fd2-4 task 20: ev1 0x135dd(11,16) -- move the camera to tile
    // (11,16) and the cursor to (16,20) before the s4 dialogue
    // (T4 MEMDUMP). Called by the caller after spawning the SE wave.
    void moveCameraForS4();
    bool hasPendingS5Event() const { return s5EventPending_; }
    void clearPendingS5Event() { s5EventPending_ = false; }
    bool hasPendingS6Event() const { return s6EventPending_; }
    void clearPendingS6Event() { s6EventPending_ = false; }
    void armS6Event() { s6EventArmed_ = true; }
    bool enemyPhaseBannerShown() const { return enemyPhaseBannerShown_; }
    // --- fd2-4 task 15: post-battle s7/s8/s9 (victory sequence) ---
    // Measured (S1-S9-S11-LABEL-125.md; battle 125 sixth run fifth
    // attempt, dlg-191-210): after the battle is won (0 enemies,
    // waves exhausted), the scene function plays the post-battle
    // sequence at phase boundaries, then cuts to the town shop:
    //   * s7 (4 blocks b0-b3, son goes back to rest, father rages)
    //     plays in the enemy phase AFTER the ENEMY PHASE banner
    //     (T12; the T11 enemy phase with 0 enemies has only 1 exp
    //     page, no s7 -- the waves were not yet confirmed exhausted).
    //     In the port, Victory already implies wavesExhausted(), so
    //     s7 plays at the FIRST enemy phase after Victory is set
    //     (gated on enemyPhaseBannerShown(), like s5).
    //   * s8 (1 block b0, boss "天亡我也") plays at the next player
    //     phase end (T13, after all friendlies standby), flagged in
    //     confirmYes EndTurn (pre-banner slot, like s3/s6), then s9
    //     follows immediately (1.13 s later in the original).
    //   * s9 (13 blocks b0-b12, 15 pages) is the post-battle
    //     dialogue: father thanks the party, asks them to take his
    //     son, the son Harugo (小千) introduces himself and joins,
    //     the father stays on the island; after s9 the scene cuts
    //     directly to the town shop (dlg-211, e0 s585 "有什麼事嗎？").
    //     No boat scene, no s10/s11 in this run (task 16).
    //   * s7/s8/s9 NEVER play in combat (task 13: 6 runs, 1077
    //     frames, zero hits) -- they belong to this post-battle
    //     flow only. Battle only flags the events; the caller
    //     (runOpeningBattle) plays them.
    //   hasPendingS7Event(): true from Victory until the caller
    //     clears it (after the dialogue). Armed by checkBattleEnd
    //     when it sets Victory.
    //   hasPendingS8Event(): true from the END confirm after s7
    //     until the caller clears it (after s8 + s9). Triggered in
    //     confirmYes EndTurn when s7 has played.
    //   joinSon(): the son Harugo joins the party -- sets
    //     sonJoined_, removes his NPC sprite from (11,13) (he
    //     leaves with the party; the father NPC stays on the
    //     island), rebuilds the sprites. His battle stats
    //     (class/HP/etc. for future battles) are UNMEASURED and
    //     are NOT invented here -- no BattleUnit is added; the
    //     party roster for future battles is a later task.
    //   isPostBattleDone(): true after s9 + son joined + the town
    //     cut have all run; the caller exits the battle loop then
    //     (Victory alone does NOT exit -- the loop must keep
    //     running so the phase machine can reach the s7/s8 slots).
    bool hasPendingS7Event() const { return s7EventPending_; }
    void clearPendingS7Event() { s7EventPending_ = false; }
    void markS7Played() { s7Played_ = true; }
    bool hasPlayedS7() const { return s7Played_; }
    bool hasPendingS8Event() const { return s8EventPending_; }
    void clearPendingS8Event() { s8EventPending_ = false; }
    void markS8Played() { s8Played_ = true; }
    bool hasPlayedS8() const { return s8Played_; }
    bool hasPlayedS9() const { return s9Played_; }
    void markS9Played() { s9Played_ = true; }
    bool sonJoined() const { return sonJoined_; }
    void joinSon();
    bool isPostBattleDone() const { return postBattleDone_; }
    void markPostBattleDone() { postBattleDone_ = true; }
    // applyScenarioOpeningVictory(): acceptance harness for the
    // post-battle sequence (T7, waves exhausted, one 1-HP
    // faction-0 soldier left next to the hero) so the driver can
    // trigger Victory with a single attack instead of a full
    // 26-turn battle. The soldier is a test fixture (pre-wounded
    // to 1 HP); the full-battle path is verified separately.
    void applyScenarioOpeningVictory();
    ConfirmKind confirmKind() const { return confirm_; }
    // Applies one key ("Up"/"Down"/"Left"/"Right"/"Return"/"Enter"/
    // "Space"/"Escape"/"Tab"). Returns a short description of the
    // transition taken (for --dump-steps logging); empty if the key
    // was a no-op in the current state.
    std::string applyKey(const std::string& key);
    // Renders the current state into fb (map + cursor + sprites +
    // HUD via the wrapped MapView, then the battle UI overlay).
    void render(Framebuffer& fb) const;
    // The highlighted tiles for the currently open status window
    // (empty when the range is unverified for that unit/state).
    const std::vector<std::pair<int, int>>& statusRange() const {
        return statusRange_;
    }
    // True when the status window is open but the range set is
    // unverified for this unit (blob intentionally omitted).
    bool statusRangeUnverified() const {
        return state_ == BattleState::Status && statusRange_.empty() &&
               statusUnit_ >= 0;
    }

    // --- F7 combat (2026-12-03; see F7-IMPLEMENT-2026-12-03.md) ---
    // Terrain categories per FDSHAP tile-frame index (FDSHAP.DAT
    // entry 7, byte 1 of each 4-byte record, 300 bytes). If unset,
    // the fallback is the frame-range table of
    // F7-STATIC-2-2026-12-03.md §2.4 (not the verified per-frame
    // table). Set from main via --battle-scenario / default load.
    void setTerrainCategories(const std::vector<std::uint8_t>& cats) {
        terrainCat_ = cats;
        // T5: forward to the view so the HUD A/D (MapView::
        // cursorTerrain) uses the same category table -- needed
        // for map 0, whose tileset has no verified frame table.
        view_.setTerrainCategories(cats);
    }
    // RNG seed for combat (default 1; see CombatRng note above).
    void setRngSeed(std::uint16_t seed) { rng_.seed(seed); }
    std::uint16_t rngState() const { return rng_.state(); }
    // Scenario harness (acceptance only, clearly labelled):
    // reproduces the observed X3 turn-3 state -- L at (8,10)
    // un-acted, (8,9) soldier HP39 (observed via p1 HUD),
    // (8,8) soldier HP70, (8,7) mageB HP30, (9,7) soldier HP70,
    // remaining enemies at the cap-3 greedy-model positions,
    // other friendlies at their initial tiles, cursor (8,10),
    // camera (96,120), turn 3. Call before applyKey().
    void applyScenarioX3Turn3();
    // Attack-range flood for unit idx (FUN_00014818): enemy tiles
    // reachable from (atX, atY) by the pure-Manhattan flood with
    // moveRec idx 0 (all costs 1), budget = weapon max range,
    // excluding tiles with Manhattan distance < weapon min range.
    // Returns enemy unit indices, in unit-array order (matches the
    // X3 first bracket: L's first target is the (8,9) soldier).
    std::vector<int> attackTargets(int unitIdx, int atX, int atY) const;
    // Number of in-range enemy targets (== attackTargets().size()).
    int targetCount(int unitIdx, int atX, int atY) const {
        return static_cast<int>(attackTargets(unitIdx, atX, atY).size());
    }
    // Movement-range flood (BFS, terrain costs, budget = MV):
    // display tiles for the acting unit (occupied friendly tiles
    // are passable but excluded from the display set, matching the
    // u1 17-tile verification in F7-STATIC-2 §2.4).
    std::vector<std::pair<int, int>> moveRangeTiles(int unitIdx) const;
    // Shortest (cheapest) walk path from the unit's tile to (tx,ty),
    // empty if unreachable. Steps = path.size() (0 = same tile,
    // Case A). Used by p1 confirm and by the acceptance script.
    std::vector<std::pair<int, int>> findPath(int unitIdx, int tx,
                                              int ty) const;
    // Result of the most recent combat resolution, if any.
    bool hasLastCombat() const { return hasLastCombat_; }
    const CombatResult& lastCombat() const { return lastCombat_; }
    // The p1 destination / p2 state, for tests / logging.
    int p1Unit() const { return p1Unit_; }
    int p2Unit() const { return p2Unit_; }
    int targetSel() const { return targetSel_; }

private:
    // Menu A/B icon positions (screen px), relative to the cursor
    // tile's screen origin. Verified: the four 24x20 boxes sit
    // around the cursor tile (top/left/right/bottom); with the
    // cursor at (10,15) and camera (96,240) they are at
    // top (149,104) left (124,126) right (172,126) bottom (149,148).
    // The cursor tile's screen origin is (4+vcol*24, 4+vrow*24).
    void menuBoxPos(int slot, int& x, int& y) const;
    // The unit at the cursor tile, or nullptr.
    const BattleUnit* unitAtCursor() const;
    BattleUnit* unitAtCursorMut();
    // Enters the confirm dialog for kind (from MenuA/MenuB).
    void enterConfirm(ConfirmKind kind);
    // Executes a confirmed YES (march / END / war report / leave).
    void confirmYes();
    // March redeployment (verified fixed formation, F7-ANALYSIS.md).
    void doMarch();
    // Advances from the enemy phase to the player phase / next turn.
    void advancePhase();
    // T5: updates result_ (Victory/Defeat) from the live unit table.
    // Called after every combat resolution and after the enemy phase.
    void checkBattleEnd();
    // Opens the status window for the unit at the cursor.
    void openStatus();
    // T17: enters the unit-turn entry display (0x18b84) for the
    // unit at the cursor (un-acted friendly): computes the live
    // move range (statusRange_) and shows the left-top status
    // window + blob until any key. Opening battle only.
    void enterUnitTurn(int unitIdx);
    // Renders the war-report screen (title / main box / bottom
    // bar / "100000083" number).
    void renderWarReport(Framebuffer& fb) const;

    // --- F7 combat internals (see F7-IMPLEMENT-2026-12-03.md) ---
    // Movement category of the tile frame at (x,y) (FDSHAP entry
    // 7 byte 1 if setTerrainCategories was called, else the
    // frame-range fallback).
    int terrainCategoryAt(int x, int y) const;
    // Move-record cost table for a unit (FD2.EXE 0x7a65a,
    // 20 bytes/record, indexed by movement category).
    // idx 0: all 1 (14818 flood). idx 3 (u2): [1,20,2,3,3,20,...].
    // idx 5 (standard): [1,20,1,2,2,20,...]. Other indices are
    // UNVERIFIED and fall back to idx 5.
    int moveCost(int moveIdx, int category) const;
    // Dijkstra flood from (sx,sy) with the given move record and
    // budget; returns tile -> remaining budget. Occupied-tile
    // rules (FUN_00014e390/145cd/146d1): enemy tiles are blocked
    // (0x40), tiles adjacent to an enemy are enterable but their
    // remaining budget is cleared to 0 (0x80 -- cannot pass
    // through), friendly-occupied tiles are passable. When
    // applyEnemyRules is false the flood is plain (used by 14818,
    // whose buffer is clean at that point -- F7-STATIC-2 §2.6).
    std::map<std::pair<int, int>, int> flood(int sx, int sy,
                                             int moveIdx, int budget,
                                             bool applyEnemyRules) const;
    // Enters p1 for the unit at the cursor (un-acted friendly).
    void enterP1(int unitIdx);
    // Enters p2 for the unit (mode 0 = Case A, 1 = Case C).
    void enterP2(int unitIdx, int mode, int originX, int originY);
    // T17-fix (audit NC 5): p2 item submenu (0x1bbdc) + picker
    // (0x1b932) + magic submenu (0x1cff0).
    // enterItemMenu opens the four-box submenu (USE/GIVE/EQUIP/
    // DISCARD) for the p2 unit; computeItemFlags sets itemFlags_
    // (USE/EQUIP/DISCARD enabled iff the unit carries an item,
    // GIVE iff an adjacent friendly exists). enterItemPicker opens
    // the full-status item list (pickerMode 1 = USE pick, 0 =
    // GIVE/DISCARD/EQUIP pick); enterMagicMenu opens the spell
    // table (hero has no spells in the first battle, so it cannot
    // be opened there). itemTargetSelectFor enters the herb target
    // step after a USE pick. removeItemSlot removes a carried
    // slot (0x1b8e7, later slots shift forward). adjacentAlly
    // is true iff a friendly unit stands on a 4-neighbour tile.
    void enterItemMenu();
    void computeItemFlags();
    void enterItemPicker(int mode);
    void enterMagicMenu();
    void enterItemTargetSelect();
    void removeItemSlot(int unitIdx, int slot);
    bool adjacentAlly(int unitIdx) const;
    int itemCount(int unitIdx) const;
    // T17-fix (audit NC 7): full-map overview (0x2000a).
    void enterOverview();
    // T17-fix (audit NC 6): 7-frame close animation of the
    // independent status window (0x17aed).
    void enterStatusClose();
    // Finishes a step-by-step walk: enters p2 mode 1 and queues
    // the "p1 Return -> walk -> p2" log line (takePendingLog).
    void finishWalk();
    // Computes p2 flags[0..2] (attack/magic/item enabled):
    // attack disabled iff no weapon OR target count 0 (the only
    // two writes in FUN_00018d8c, verified 2026-12-03);
    // magic disabled iff no spells; item disabled iff no items.
    void computeP2Flags();
    // Resolves one combat (attackerIdx -> targetIdx) with the
    // FUN_0002f7b6 formula, incl. double attack (3%) and the
    // counterattack rule (FUN_0001f0dc: target byte0x26==0,
    // Manhattan distance exactly 1, target weapon minR==1).
    // Marks the attacker acted, removes a killed unit from the
    // unit table and the map mirror, and records lastCombat_.
    CombatResult resolveCombat(int attackerIdx, int targetIdx);
    // Enemy-phase advance (greedy south, cap 3 -- UNVERIFIED
    // model, see F7-IMPLEMENT-2026-12-03.md §6): each enemy in
    // save order moves once, at most 3 cost, toward the nearest
    // friendly (destination = reachable tile minimising Manhattan
    // distance to the nearest friendly; ties: largest y, then
    // smallest x, then lowest cost). Enemies never attack in this
    // model (observed: 6-9 rounds, zero enemy attacks).
    void advanceEnemies();
    // --- F7 enemy-AI transliteration (2026-12-03; see
    // verification/f7-battle/F7-ENEMY-AI-2026-12-03.md and
    // analysis/enemyai-sim-2026-12-03.py). Literal C++ port of
    // the original engine: 1d8ba driver -> 13a9f mode 0 ->
    // 14ef0 (14237 physical / 1598a spell / 1567e item) ->
    // 1548e attack / 15311 cast / 14b78 move / 14121 /
    // 13e9c / 13fd4 regen. Replaces the greedy model above.
    // Flood/DFS buffer (buf51): per-tile remaining (signed,
    // -1 = unvisited), flags (0x40 opposing-occupied, 0x80
    // adjacent to opposing), direction-change count.
    struct AiBuf {
        int rem[20][20];
        int flg[20][20];
        int dirc[20][20];
        void reset();
    };
    // DFS state (4e4f6): best path length (0xFF = none), the
    // recorded direction path, and the last 0x40 tile seen
    // (mode 2 only). Stack entries are {x, y, dir, rem};
    // dir codes: E=3, W=1, S=0, N=2.
    struct AiDfs {
        int bestLen = 0xFF;
        std::vector<int> path;
        std::pair<int, int> last40{-1, -1};
        bool hasLast40 = false;
        std::vector<std::array<int, 4>> stack;
    };
    // 145cd: mark opposing tiles 0x40 + neighbours 0x80.
    // param == 0 -> opposing = fac != 0 (friendlies, as seen by
    // an enemy mover); param != 0 -> opposing = fac == 0.
    void aiBufMarkOpposing(AiBuf& buf, int param) const;
    // 146d1: blank remaining at other same-side units' tiles.
    void aiBufExcludeSame(AiBuf& buf, int moverIdx, int param) const;
    // 4e390 flood (max-remaining, signed-byte compare, 0x40
    // blocked, 0x80 enterable-not-passable with remaining 0).
    void aiFlood(AiBuf& buf, int mvrecIdx, int sx, int sy,
                 int budget) const;
    // 14b16: row-major (y outer, x inner) tiles with rem != -1.
    std::vector<std::pair<int, int>> aiEnumTiles(
        const AiBuf& buf) const;
    // 14818 target count (range < 0x10 flood branch only):
    // moveRec-0 flood budget = range, Manhattan < minR tiles
    // blanked, faction filter (0 -> fac == 0, 1 -> fac != 0,
    // 2 -> fac == 1, 3 -> fac == 2), array order, alive only.
    std::vector<int> aiCountTargets(int x, int y, int range,
                                    int minR, int facFlag) const;
    // 1f183 terrain-adjustment gate (0 for all 24 live units).
    int aiF1f183(int idx) const;
    // Effective move record for scoring/movement: 0x13 if
    // 1f183, 1 if cls == 0x1c, else the unit's mvrec.
    int aiMoveRec(int idx) const;
    // 1debe counterattack check: 1 iff the target's b26 == 0,
    // Manhattan distance from (x,y) is exactly 1, and the
    // target has a weapon with minR <= 1; else -1.
    int aiDebe(int tgtIdx, int x, int y) const;
    // 14237 physical scoring -> aiC43_/aiC47_ (best tile),
    // aiC4b_ (target), aiC4f_ (class), aiBestDmg_.
    void aiEvalPhysical(int idx, int param2);
    // 15b77 spell scoring (per target); may consume RNG for a
    // cls-0 (hero) target, as in the original's 37af4() call.
    int aiSpellScore(int sid, const std::vector<int>& targets);
    // 1598a spell scoring -> aiC23_ (score), aiC27_/aiC2b_
    // (best tile), aiC2f_ (spell), aiC23Pow_ (power).
    void aiEvalSpells(int idx, int param2);
    // 1567e item scoring -> aiC33_ (0 for all ch3 enemies:
    // every carried item record has byte 0xd == 0).
    void aiEvalItems(int idx, int param2);
    // 14ef0 act-in-place decision (branch tree, literal).
    bool aiActInPlace(int idx, int param2);
    // 1548e: 14b78 to the best tile, then physical combat.
    void aiExecAttack(int idx, int param2);
    // 15311: cast the best spell from the best tile (the
    // caster does NOT move); attack spells go through
    // 1c75e -> 1c81f (see aiSpellNominal/aiSpellActual).
    // Returns 1 if a cast was attempted, 0 if 3c23 < 6.
    bool aiExecCast(int idx, int param2);
    // 14b78 movement, stages A (DFS mode 0) -> B (DFS mode 1,
    // budget 28, only if A failed) -> C (flood MV, pick the
    // reachable tile minimising Manhattan distance to the
    // target, tie-break ||dx|-|dy||, row-major first wins,
    // then DFS mode 0 to it and walk). Always returns true:
    // the original's return value is the free() leftover EAX,
    // empirically nonzero (see ENEMY-AI §1.2/§5).
    bool aiMoveTo(int idx, int tx, int ty, int param4);
    // 14121: DFS mode 2 (budget 28), last 0x40 tile wins.
    bool aiMoveNearestDfs(int idx, int param2);
    // 13e9c: strictly smallest Manhattan distance to an
    // opposing unit (ties keep the lowest array index).
    bool aiMoveNearestManhattan(int idx, int param2);
    // 13fd4: HP += maxHp/5 (capped) if hurt and unstatused.
    bool aiRegen(int idx);
    // 13a9f mode 0 dispatcher: 14ef0 -> 14121 -> 13e9c ->
    // 13fd4, then mark acted. (All ch3 enemies are mode 0.)
    void aiDispatch(int idx, int param2);
    // 1d8ba driver: pass 1 (spell/item eval, act at once if
    // 3c23 > 5 or 3c33 > 5), pass 2 (every remaining enemy),
    // then clear the enemies' acted flags for the next turn.
    void aiEnemyPhase();
    // 4e4f6 DFS (literal transliteration of the sim's Dfs):
    // direction order E, W, S, N; strictly-greater remaining
    // acceptance (mode 1 also accepts equal remaining with a
    // strictly greater direction-change count, 4e71f); mode 2
    // records 0x40 tiles via 4e703; modes 0/1 record the path
    // via 4e751 when the target is reached with depth <= best
    // and depth != 0. Returns bestLen (0xFF = none; 0 if
    // start == target, via the 4e751 comma quirk).
    int aiDfsRun(AiBuf& buf, int mvrecIdx, int sx, int sy,
                 int budget, int tx, int ty, int mode, AiDfs& out);
    void aiDfsRecurse(AiBuf& buf, int mvrecIdx, int tx, int ty,
                      int mode, AiDfs& st);
    // 4e680 step test. Returns accept, and newRem on accept.
    bool aiDfsStepOk(AiBuf& buf, int mvrecIdx, int tx, int ty,
                     int mode, AiDfs& st, int nx, int ny,
                     int curRem, int& newRem);
    // 4e71f direction-change count (<< 2) along the stack.
    int aiDfsDirCount(const AiDfs& st) const;
    // 1c75e nominal spell damage: (power * factor[moveRec]) /
    // 10, factor table obj2:0x1f96 (28 i32, indexed moveRec-1).
    int aiSpellNominal(int power, int targetMvrec) const;
    // 1c81f applied spell damage: (D0*9)/10 +
    // ((rng%100)*D0)/1000 (a second RNG draw per hit spell).
    int aiSpellActual(int nominal);
    // Current index of the unit with saveIdx, or -1 if dead.
    int aiUnitIndexBySaveIdx(int saveIdx) const;
    // 14ef0/14237/1598a/1567e scoring globals.
    int aiC43_ = 0, aiC47_ = 0, aiC4b_ = 0, aiC4f_ = 0;
    int aiBestDmg_ = 0;
    int aiC23_ = 0, aiC27_ = 0, aiC2b_ = 0, aiC2f_ = 0;
    int aiC23Pow_ = 0;
    int aiC33_ = 0;
    // Renders the p2 menu (4 icon boxes from battle_p2.inc).
    void renderP2(Framebuffer& fb) const;
    // T17-fix (audit NC 5): renders the item submenu (4 boxes
    // from battle_item.inc), the item picker (full status screen
    // from battle_picker.inc + redrawn item names), and the magic
    // submenu (spell table on the same status screen).
    void renderItemMenu(Framebuffer& fb) const;
    void renderItemPicker(Framebuffer& fb) const;
    void renderMagicMenu(Framebuffer& fb) const;
    // T17-fix (audit NC 7): renders the full-map overview (96x96
    // scaled map at (112,52) + blinking unit dots).
    void renderOverview(Framebuffer& fb) const;
    // T17-fix (audit NC 6): renders one frame of the 7-frame
    // status-window close animation.
    void renderStatusClose(Framebuffer& fb) const;
    // Renders the move-range blob for p1 (same highlight remap
    // as the status range).
    void renderP1Range(Framebuffer& fb) const;
    // Syncs the MapUnit mirror (positions + acted flag) from
    // units_ after a move / combat / scenario change.
    void syncMapUnits();
    // fd2-4 task 12: rebuilds allSprites_ (mapUnits_ + npcUnits_)
    // and re-installs it on the view. Called after every change to
    // either list (setUnits, syncMapUnits, spawnS3Reinforcements).
    void rebuildSprites();
    // fd2-4 task 12: true when none of the 3 original soldiers
    // (saveIdx 4/5/6 in the opening table) remains in units_.
    bool originalSoldiersDead() const;

    // F7 combat state.
    std::vector<std::uint8_t> terrainCat_;
    CombatRng rng_;
    CombatResult lastCombat_;
    bool hasLastCombat_ = false;
    int p1Unit_ = -1;      // unit index in p1 (-1 = none)
    int p1OriginX_ = 0, p1OriginY_ = 0;  // unit tile at p1 entry
    int p2Unit_ = -1;      // unit index in p2 (-1 = none)
    int p2Mode_ = 0;       // 0 = Case A (no walk), 1 = Case C (walked)
    int p2OriginX_ = 0, p2OriginY_ = 0;  // unit tile before the walk
    bool p2Flags_[3] = {false, false, false};  // attack/magic/item
    int p2Selected_ = -1;  // selected p2 slot: 0 atk,1 mag,2 item,3 stb
    // T17-fix (audit NC 1): p2 spread animation (0x1741c). The four
    // boxes start stacked on the cursor tile (+2 rows) and spread
    // outward over 4 frames, then jump to the settled position.
    // p2Spread_ 0..3 = animation frames, 4 = settled. Advanced by
    // noteTick (~40 ms/frame); renderP2 offsets the boxes from it.
    int p2Spread_ = 4;
    std::uint32_t p2SpreadStartMs_ = 0;
    // T17-fix (audit NC 2): step-by-step walk animation (0x13488).
    // walkPath_ is the findPath tile list; walkIdx_ is the next tile
    // to step to. Each step moves the sprite pixel-by-pixel across
    // one tile in ~280 ms (original burst t17-orig-walk: 3 tiles
    // ~1.0-1.3 s); the unit's tile updates when a step
    // completes. When the path is exhausted, enterP2(mode 1) runs.
    // Opening battle only (!heroMenuA_); X3 keeps the instant walk.
    int walkUnit_ = -1;
    std::vector<std::pair<int, int>> walkPath_;
    std::size_t walkIdx_ = 0;
    std::uint32_t walkStepStartMs_ = 0;
    // T17-fix (audit NC 5): p2 item submenu (0x1bbdc) + picker.
    // itemUnit_ is the unit whose items are shown. itemSelected_ is
    // the submenu slot: 0 USE, 1 GIVE, 2 EQUIP, 3 DISCARD.
    // itemFlags_[i] = the slot is enabled. itemSpread_ is the
    // 4-frame spread (same as p2). pickerSel_ is the picked item's
    // display index in the full status screen. pickerMode_ is
    // 1 = USE pick, 0 = GIVE/DISCARD/EQUIP pick. usedItem_ is the
    // _DAT_00003c53 flag: set only by a successful GIVE; p2 Esc
    // consults it (0 = reset + reopen unit turn, 1 = mark acted).
    int itemUnit_ = -1;
    int itemSelected_ = 0;
    bool itemFlags_[4] = {true, false, true, true};
    int itemSpread_ = 4;
    std::uint32_t itemSpreadStartMs_ = 0;
    int pickerSel_ = 0;
    int pickerMode_ = 1;
    bool usedItem_ = false;
    // T17-fix (audit NC 5): herb-use target step. pickedItemSlot_
    // is the picked item's slot index in the unit's items vector;
    // itemUsePending_ is true while the TargetSelect state is
    // choosing a herb target instead of an attack target.
    int pickedItemSlot_ = -1;
    bool itemUsePending_ = false;
    // T17-fix (audit NC 5): magic submenu (0x1cff0) selected spell.
    int magicSel_ = 0;
    // T17-fix (audit NC 6): status close animation frame 0..6.
    int statusCloseFrame_ = 0;
    std::uint32_t statusCloseStartMs_ = 0;
    // T17-fix (audit NC 7): overview (0x2000a) blink phase 0..7.
    int overviewPhase_ = 7;
    std::uint32_t overviewStartMs_ = 0;
    // A log line produced by noteTick (walk completion) for the main
    // loop to print: drivers wait for "p1 Return -> walk -> p2",
    // which now appears when the walk finishes and p2 opens (not
    // when the walk starts). takePendingLog() returns it once.
    std::string pendingLog_;
    // Set by tickAnimations when a p2-spread frame or a walk step
    // advances; the main loop re-renders on it. Cleared by
    // takeAnimDirty().
    bool animDirty_ = false;
    // Advance the p2 spread and the walk animation to nowMs.
    void tickAnimations(std::uint32_t nowMs);
    std::vector<int> targets_;  // target-select unit indices
    int targetSel_ = 0;    // position in targets_

    MapView& view_;
    const FontTable& font_;
    const IconSet* icons_;
    std::vector<BattleUnit> units_;
    // --- T5 members ---------------------------------------------------
    BattleResult result_ = BattleResult::InProgress;
    bool hudVisible_ = true;   // HUD delay override (opening battle)
    int initCamX_ = 96, initCamY_ = 240;  // phase-reset camera (X3)
    int heroX_ = 10, heroY_ = 16;         // phase-reset cursor (X3)
    // March formation + post-march camera (X3 defaults; the opening
    // battle overrides via setMarchFormation).
    std::vector<std::pair<int, int>> marchPos_;
    int marchCamX_ = 96, marchCamY_ = 216;
    // Hero MenuA gate (T5): true = X3 behaviour (Return on the
    // un-acted hero opens MenuA); false = the hero uses the status
    // window route like other friendlies (opening battle).
    bool heroMenuA_ = true;
    // R2 auto-enemy-phase after a march (see setMarchAutoPhaseDelayMs
    // above): delay 0 = disabled; pending + marchEndMs_ armed by
    // doMarch(); lastTickMs_ fed by the main loop via noteTick().
    std::uint32_t marchAutoPhaseDelayMs_ = 0;
    bool marchAutoPhasePending_ = false;
    std::uint32_t marchEndMs_ = 0;
    std::uint32_t lastTickMs_ = 0;
    // T17 blob cycle step (0-19), free-running, fed by noteTick.
    int blobStep_ = 0;
    // MapUnit mirror of units_ (positions/numbers only), installed
    // on the view so the sprites + HUD follow a redeployment.
    // Updated in place (never reallocated) so the view's pointer
    // stays valid.
    std::vector<MapUnit> mapUnits_;
    // fd2-4 task 12: s3 story event (opening battle only). NPC map
    // sprites (father/son) that are NOT battle units; allSprites_ is
    // mapUnits_ + npcUnits_, the list actually installed on the view
    // (rebuilt by rebuildSprites(), which re-installs the pointer).
    std::vector<MapUnit> npcUnits_;
    std::vector<MapUnit> allSprites_;
    // fd2-4 task 12: s3 trigger state. Armed only by
    // loadOpeningBattle; fired once at the T3 END confirm when the
    // 3 original soldiers are dead; pending until the caller has
    // played the dialogue and spawned the reinforcements.
    bool openingStoryEvents_ = false;
    bool s3EventFired_ = false;
    bool s3EventPending_ = false;
    // --- fd2-4 task 13: s5/s6 event state ---------------------------
    // saveIdx values of the 4 soldiers spawned by the s3 event
    // (recorded in spawnS3Reinforcements; the s5 trigger checks the
    // attacked unit against this list, so it works wherever the
    // soldiers have moved to).
    std::vector<int> s3ReinforcementSaveIdx_;
    bool s5EventFired_ = false;
    bool s5EventPending_ = false;
    bool s6EventArmed_ = false;
    bool s6EventFired_ = false;
    bool s6EventPending_ = false;
    // --- fd2-4 task 20: s4 event state ------------------------------
    // s4EventFired_/s4EventPending_: armed at the T4 END confirm
    // (or the T4 march auto-enemy-phase), cleared by the caller
    // after the s4 dialogue plays. Fixed schedule, no condition.
    bool s4EventFired_ = false;
    bool s4EventPending_ = false;
    // --- fd2-4 task 15: post-battle s7/s8/s9 state ------------------
    // s7EventPending_: true from Victory (armed by checkBattleEnd)
    // until the caller plays s7 in the next enemy phase.
    // s7Played_/s8Played_: true after the caller plays s7/s8
    // (success, rc 0). s8 triggers in confirmYes EndTurn only
    // after s7 has played. s9Played_: true after s9 plays.
    // sonJoined_: true after joinSon() (s9 played). postBattleDone_:
    // true after s9 + join + town cut; the caller exits then.
    bool s7EventPending_ = false;
    bool s7Played_ = false;
    bool s8EventPending_ = false;
    bool s8Played_ = false;
    bool s9Played_ = false;
    bool sonJoined_ = false;
    bool postBattleDone_ = false;
    // Set by render() when it draws the ENEMY PHASE banner for the
    // current enemy phase; cleared on entering the phase. The s5
    // dialogue plays only after the banner.
    mutable bool enemyPhaseBannerShown_ = false;
    // --- fd2-4 task 14: wave schedule + boss departure -------------
    // Fixed waves (A-lane T14-WAVE-SCHEDULE.md §1): the southeast
    // wave spawns in the T4 enemy phase, the north wave in the T6
    // enemy phase, both 4 soldiers at fixed tiles. The final wave
    // (dragon + soldiers + A-group) spawns in the enemy phase of
    // the first turn >= 7 that STARTED with 0 living faction-0
    // enemies (turnStartFaction0_ == 0); the trigger in the original
    // is the tile-event schedule, not the 0-soldier count itself
    // (A-lane §1.6: 104 spawns with 1 soldier left, 58 does not
    // spawn at T9 with 0 -- the schedule, not the count, decides),
    // so this is an approximation, marked as such in the record.
    // Waves are exhausted once all three have spawned; only then
    // does killing the last faction-0 enemy end the battle
    // (checkBattleEnd). Armed only by loadOpeningBattle.
    bool seWaveSpawned_ = false;
    bool northWaveSpawned_ = false;
    bool finalWaveSpawned_ = false;
    // Living faction-0 enemies when the current turn started
    // (recorded in advancePhase when turn_ increments, and in
    // loadOpeningBattle / applyScenarioOpeningS3). Drives the
    // final-wave spawn (see above).
    int turnStartFaction0_ = 0;
    BattleState state_ = BattleState::Map;
    ConfirmKind confirm_ = ConfirmKind::March;
    int turn_ = 1;
    // The unit index whose menu/status is open (-1 = none).
    int selectedUnit_ = -1;
    // The unit index whose status window is open (-1 = none).
    int statusUnit_ = -1;
    std::vector<std::pair<int, int>> statusRange_;
    // Last direction key pressed while a menu is open (the direct-
    // select hotkey model: the LAST direction wins).
    std::string lastDir_;
    // After a march the cursor ring is hidden until the next arrow
    // key (verified: only 12 HUD rivet pixels of idx 187 remain).
    // Whether the confirm dialog's YES is selected (default YES).
    // (Left/Right do not move the selection in the original -- the
    // selection is fixed at YES unless the player presses Down;
    // this is UNVERIFIED and the selection is kept at YES.)
    bool confirmYes_ = true;
};
