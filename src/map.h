#pragma once
// F4 map / movement (verified 2026-12-02, see
// verification/f4-map/F4-ANALYSIS.md):
//   FDFIELD map entry: u16 w, u16 h, then w*h u32 cells; the low 16 bits
//   of a cell are the tile-frame index into the map's FDSHAP tileset
//   (map g <-> FDSHAP entry 2g). The high 16 bits are mostly 0 and
//   their meaning is UNCONFIRMED (suspected object/event markers).
//   Tileset entry: u16 w=24, u16 h=24, u16 count, count u32 offsets;
//   each frame is a bare F2 token stream (no per-frame header).
//   Map palette: FDOTHER.DAT entry 0 (NOT the title palette entry 8).
//   Viewport: 312x192 (13x8 tiles of 24px) at screen offset (4,4),
//   with a 4px black border on all sides.
//   Cursor: 24x24 outline box, 3px thick, palette index 187; moves
//   exactly 1 tile per arrow key. Camera (ox,oy) moves in 24px steps
//   and keeps the cursor's viewport row in [1,6] and column in [1,11]
//   (1-tile margins), clamped to the map edges.
//   HUD: 63x28 box (index 73) at x8..70 / x249..311, y164..191;
//   thumbnail = cursor tile 1:1 at (11,166)/(252,166), overlaid
//   (F5) with the portrait sprite of the unit ON the cursor tile
//   (S coordinates; current animation phase) and that unit's 3-digit
//   number at the cell bottom (rows 16-23, cols 3-20). HUD side is
//   STATE (verified 2026-12-02, see hudOnRight() and
//   verification/f4-map/HUD-FIX.md): starts LEFT, flips only when
//   the cursor tile overlaps the rect where the HUD currently is
//   (left x5-73 / right x246-314, y161-194) -- i.e. only at vrow 6-7,
//   vcol<=2 flips to R, vcol>=10 flips to L, otherwise it stays.
//   The F4 rule ("R iff vrow==6 and vcol<=9") is REFUTED and removed.
//   Terrain A/D: empirically verified for 36 frames of tileset 6
//   (road 0-15 -> (0,0); grass -> (+5,0); tree 128-134 -> (-5,+10));
//   other frames are UNVERIFIED and fall back to (0,0) -- see
//   kTerrainTileset6. Sprites (F5): FDICON.B24 24x24 icons, idle
//   cycle [A,B,A,C] at 5 DOS ticks per frame (see src/sprite.h).
//   Unit selection / move range (F7) are NOT rendered here: the
//   framebuffer holds map + cursor + sprites + HUD only.
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#include "dat.h"
#include "image.h"
#include "sprite.h"

struct TileFrame {
    Image image;  // 24x24 decoded tile (written mask honoured on blit)
};

class Tileset {
public:
    // Loads an FDSHAP tileset entry (even entry index). Frames that
    // fail the strict token decode are left blank (index 0, unwritten)
    // and counted in failedFrames(); FDSHAP 50 has 2 such frames.
    bool load(const DatArchive& shap, std::size_t entry, std::string& error);
    int tileSize() const { return 24; }
    std::size_t count() const { return frames_.size(); }
    int failedFrames() const { return failed_; }
    const Image& frame(std::size_t i) const {
        static const Image kBlank;
        return i < frames_.size() ? frames_[i].image : kBlank;
    }

private:
    std::vector<TileFrame> frames_;
    int failed_ = 0;
};

class FieldMap {
public:
    bool load(const DatArchive& field, std::size_t entry,
              std::string& error);
    int width() const { return w_; }   // tiles
    int height() const { return h_; }  // tiles
    // Low 16 bits of the cell: tile-frame index. High 16 bits:
    // see header note (unconfirmed semantics).
    std::uint32_t cell(int x, int y) const {
        return cells_[static_cast<std::size_t>(y) * w_ + x];
    }
    std::uint16_t tileIndex(int x, int y) const {
        return static_cast<std::uint16_t>(cell(x, y) & 0xFFFF);
    }

private:
    int w_ = 0, h_ = 0;
    std::vector<std::uint32_t> cells_;
};

// Terrain attack/defence modifiers for one tile frame, as observed
// in the original (F4-ANALYSIS.md section 4.4).
struct TerrainMod {
    int attack;
    int defence;
};

// Verified (A,D) table for tileset 6 (map 3). Frames not listed here
// are UNVERIFIED; terrainMod() returns (0,0) for them as an explicit
// placeholder (never exercised by the F4 acceptance sequences).
TerrainMod terrainModTileset6(std::uint16_t frame);

// Cursor + camera state for one map view.
class MapView {
public:
    static constexpr int kTilePx = 24;
    static constexpr int kViewW = 312;  // 13 tiles
    static constexpr int kViewH = 192;  // 8 tiles
    static constexpr int kOriginX = 4;  // screen offset of the viewport
    static constexpr int kOriginY = 4;
    static constexpr int kCursorColour = 187;
    static constexpr int kHudColour = 73;

    MapView(const FieldMap& map, const Tileset& tiles, int tilesetIndex)
        : map_(map), tiles_(tiles), tilesetIndex_(tilesetIndex) {}

    // Initial state. For map 3 this is the observed CONTINUE load
    // state: cursor (10,15) -- one tile NORTH of the hero (10,16),
    // NOT on the hero tile -- camera (96,240).
    // Other maps default to cursor (0,0), camera (0,0).
    void setCursor(int x, int y);
    void setCamera(int ox, int oy);
    int cursorX() const { return cx_; }
    int cursorY() const { return cy_; }
    int cameraX() const { return ox_; }
    int cameraY() const { return oy_; }
    // Viewport (screen) tile column/row of the cursor.
    int screenCol() const { return cx_ - ox_ / kTilePx; }
    int screenRow() const { return cy_ - oy_ / kTilePx; }
    // HUD side (verified 2026-12-02, HUD-FIX probe: 448 original
    // screenshots, 0 mismatches; see verification/f4-map/HUD-FIX.md).
    // The side is STATE, not a function of the cursor position: it
    // starts LEFT at the CONTINUE load and flips only when the cursor
    // tile's screen rect overlaps the rect where the HUD currently
    // is. Cursor tile: x=4+vcol*24..+23, y=4+vrow*24..+23; HUD rects:
    // left x5-73, right x246-314, both y161-194. So a flip can only
    // happen at vrow 6-7: vcol<=2 overlaps the left rect (flip to R),
    // vcol>=10 overlaps the right rect (flip to L); vcol 3-9 and
    // vrow<=5 keep the previous side. The old F4 rule ("R iff vrow==6
    // and vcol<=9") is REFUTED: e.g. (13,16) vcol 9 is L when reached
    // with the side L, and R when reached with the side R; (6,16) at
    // the identical (cursor,camera) state is R from the left and L
    // from above. The side is updated by applyKey() on every move.
    // NOTE: --cursor/--camera jumps do not update the side (a jump
    // has no path in the original); the initial side is L, matching
    // the CONTINUE load.
    bool hudOnRight() const { return hudRight_; }
    TerrainMod cursorTerrain() const {
        if (tilesetIndex_ == 6)
            return terrainModTileset6(map_.tileIndex(cx_, cy_));
        return TerrainMod{0, 0};  // other tilesets: unverified
    }

    // Applies one named arrow key ("Up"/"Down"/"Left"/"Right"); other
    // keys are no-ops in map mode (Return = unit selection, F7).
    // Returns false if the key is not an arrow key.
    bool applyKey(const std::string& key);

    // Renders map + cursor + sprites (F5) + HUD into the 320x200
    // indexed framebuffer.
    void render(Framebuffer& fb) const;

    // F7: after a march the original hides the cursor ring until
    // the next arrow key (verified: only HUD rivet pixels of idx
    // 187 remain). setCursorVisible(false) suppresses the ring
    // (the HUD thumbnail still follows the cursor tile).
    void setCursorVisible(bool v) { cursorVisible_ = v; }
    bool cursorVisible() const { return cursorVisible_; }
    // F7: the HUD is hidden in the war-report state (verified:
    // the original war-report frame shows plain map where the
    // left HUD would be). Default visible.
    void setHudVisible(bool v) { hudVisible_ = v; }
    bool hudVisible() const { return hudVisible_; }
    // unit table for this map (kMap3Units for map 3); without it no
    // sprites are drawn (F4 behaviour). The animator holds the
    // shared idle phase for all units.
    void setSprites(const IconSet* icons, const MapUnit* units,
                    std::size_t unitCount);
    // Cutscene hero override (START opening walk, 2026-12-03): when
    // set, the hero unit (units_[0], kMap3Units[0]) is drawn at the
    // given screen position (icon top-left, 320x200 frame coords)
    // with the given FDICON index, instead of its tile position and
    // the shared animator icon. Other units are unaffected; tile
    // state, cursor, HUD and camera are unchanged. Used by the
    // opening walk (hero walks up the scene) and the opening
    // dialogue backdrop (hero frozen where the walk left him).
    void setHeroOverride(int screenX, int screenY, int iconIndex) {
        heroOverride_ = true;
        heroX_ = screenX;
        heroY_ = screenY;
        heroIcon_ = iconIndex;
    }
    void clearHeroOverride() { heroOverride_ = false; }
    void setSpritePhase(int phase) { animator_.setPhase(phase); }
    bool tickSprites(std::uint32_t dosTicks) {
        return animator_.tick(dosTicks);
    }
    int spritePhase() const { return animator_.phase(); }
    int spriteIconIndex(int iconBase) const {
        return animator_.iconIndex(iconBase);
    }
    // Unit at (x,y), or nullptr. Used for the HUD thumbnail rule:
    // the portrait shown is the unit ON the cursor tile
    // (S coordinates; the old "one row above" wording was an
    // artefact of F unit coordinates -- see map.cpp).
    const MapUnit* unitAt(int x, int y) const;
    // F7: tile-frame index at (x,y) (FDFIELD low 16 bits), or -1
    // outside the map. Used by the battle BFS / damage terrain
    // lookup (src/battle.cpp); rendering itself is unchanged.
    int tileFrame(int x, int y) const;

private:
    void clampCamera();
    // HUD side state (see hudOnRight()): flips iff the cursor tile
    // overlaps the rect where the HUD currently is.
    void updateHudSide();
    const FieldMap& map_;
    const Tileset& tiles_;
    int tilesetIndex_;
    int cx_ = 0, cy_ = 0;  // cursor tile
    int ox_ = 0, oy_ = 0;  // camera offset in pixels
    bool hudRight_ = false;  // HUD side: false = left (CONTINUE start)
    const IconSet* icons_ = nullptr;
    const MapUnit* units_ = nullptr;
    std::size_t unitCount_ = 0;
    bool heroOverride_ = false;  // cutscene hero pose override
    int heroX_ = 0, heroY_ = 0;  // override icon top-left (frame px)
    int heroIcon_ = 0;           // override FDICON index
    bool cursorVisible_ = true;  // F7: hidden after a march
    bool hudVisible_ = true;     // F7: hidden in the war report
    SpriteAnimator animator_;
};
