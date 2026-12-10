#pragma once
// F5 map sprites / idle animation (verified 2026-12-02, see
// verification/f5-sprite/F5-ANALYSIS.md):
//   FDICON.B24: [u16 w=24][u16 h=24][u16 count=1680] + count u32
//   offsets (first offset 6+4*count, last = file size sentinel).
//   Each entry is a bare F2 token stream (24x24), decoded with
//   decodeTokenStream; all 1680 entries decode exactly (consumed
//   bytes == entry length). Palette: FDOTHER entry 0 (map palette).
//   Each map unit occupies 12 consecutive icons (4 directions x 3
//   frames); the down-facing idle triplet is [base-1, base, base+1]
//   with base == 1 (mod 12). Idle cycle [A,B,A,C] =
//   [base, base-1, base, base+1], one shared phase for all units,
//   5 DOS timer ticks (5/18.2 s = 0.2747 s) per frame.
//   Sprite draw: icon row 0 at tile screen top + 18 (the 24x24 icon
//   spans tile rows 18..41, i.e. 6px into the tile below). Sprites
//   are drawn after the cursor ring (they cover it) and before the
//   HUD. Frame A is the "low" frame (icon row 0 transparent);
//   B/C are "high" frames (content from row 0) -- the idle bob is
//   entirely in the icon data; the screen draw position is constant.
//   HUD thumbnail: tile + portrait sprite of the unit ONE ROW ABOVE
//   the cursor tile (if any), in the CURRENT animation phase, plus
//   that unit's 3-digit number at the cell bottom (rows 16-23,
//   cols 3-20; digits 0/1/2/5/8/9 in src/hud_glyphs.inc).
//   Numbers (observed 2026-12-02, meaning UNCONFIRMED -- suspected
//   unit level): hero 029, memC 051, memR 052, memL 086.
//   (memL's third digit is a 6, verified across all three idle
//   phases; the earlier "089" read was wrong.)
//   Enemy numbers are UNVERIFIED (their portraits never appear in
//   a thumbnail while the cursor stays on rows 15-17) and are
//   recorded as -1 (no number rendered).
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#include "image.h"

// One decoded FDICON icon (24x24, written mask honours transparency).
class IconSet {
public:
    // Loads FDICON.B24. Returns false (with error) unless the header
    // is [24, 24, count>0] and the offset table is well-formed
    // (first offset 6+4*count, non-decreasing, last entry ends at
    // EOF). Entries that fail the strict token decode are left blank
    // and counted in failedIcons() (none fail for the shipped file).
    bool load(const std::string& path, std::string& error);
    std::size_t count() const { return icons_.size(); }
    int failedIcons() const { return failed_; }
    const Image& icon(std::size_t i) const {
        static const Image kBlank;
        return i < icons_.size() ? icons_[i] : kBlank;
    }

private:
    std::vector<Image> icons_;
    int failed_ = 0;
};

// Idle-animation phase. phase 0 = A (base), 1 = B (base-1),
// 2 = C (base+1), 3 = B (base-1). Advances one phase per 5 DOS
// timer ticks (5/18.2 s). All units share one phase.
// (T9 REA: the original maps phase 3 back to frame 1, so the
// cycle is [A,B,C,B], not [A,B,A,C].)
class SpriteAnimator {
public:
    static constexpr int kTicksPerPhase = 5;  // 5/18.2 s = 0.2747 s
    static constexpr int kPhases = 4;

    // Advances the phase from a DOS-timer tick count (18.2 Hz).
    // Returns true if the phase changed.
    bool tick(std::uint32_t dosTicks);
    int phase() const { return phase_; }
    void setPhase(int phase) { phase_ = ((phase % kPhases) + kPhases) % kPhases; }
    // Icon index for a unit with the given idle base at the current
    // phase. Offsets: A=0, B=-1, C=+1, B=-1 (cycle [A,B,C,B]).
    int iconIndex(int iconBase) const {
        static const int kOffset[kPhases] = {0, -1, 1, -1};
        return iconBase + kOffset[phase_];
    }

private:
    int phase_ = 0;
    std::uint32_t lastAdvanceTick_ = 0;
    bool started_ = false;
};

// One map unit (observed data for map 3, CONTINUE load state).
// The general unit-placement source (save file / EXE table) is
// UNLOCATED; this table is the verified map-3 state (F7 scope).
struct MapUnit {
    int x;         // map tile column
    int y;         // map tile row
    int iconBase;  // FDICON base (down-facing idle A frame)
    int number;    // HUD 3-digit number, or -1 if unverified
    // F7: true once the unit has acted this turn. Acted units render
    // as a grey "statue" (see map.cpp kGreyRemap) and their HUD
    // thumbnail shows terrain only (verified 2026-12-03, X2/X3).
    bool acted = false;
    // T17-fix (audit NC 2): pixel offset of the sprite from its tile
    // position, for the step-by-step walk animation. 0 normally;
    // during a walk step it interpolates 0..+/-24 px toward the
    // next tile. Set by Battle; MapView adds it when drawing.
    int px = 0;
    int py = 0;
};

// Map 3 (CONTINUE wild map) units, in map order. Bases verified
// 2026-12-02 by pixel-exact icon matching against the original:
// hero (10,15) base 1; memL (9,16) base 49; memC (10,16) base 109;
// memR (11,16) base 13; enemyL (9,17) base 361; enemyC (10,17)
// base 25; enemyR (11,17) base 97.
extern const MapUnit kMap3Units[];
extern const std::size_t kMap3UnitCount;
