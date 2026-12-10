#include "map.h"

#include <algorithm>

#include "hud_glyphs.inc"
#include "hud_frame.inc"
#include "cursor_frame.inc"

namespace {

std::uint16_t readU16LE(const std::uint8_t* p) {
    return static_cast<std::uint16_t>(p[0] |
                                      (static_cast<std::uint16_t>(p[1]) << 8));
}

std::uint32_t readU32LE(const std::uint8_t* p) {
    return static_cast<std::uint32_t>(p[0]) |
           (static_cast<std::uint32_t>(p[1]) << 8) |
           (static_cast<std::uint32_t>(p[2]) << 16) |
           (static_cast<std::uint32_t>(p[3]) << 24);
}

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

void blitGlyph(Framebuffer& fb, const HudGlyph& g, int x0, int y0) {
    for (int y = 0; y < g.h; ++y) {
        int dy = y0 + y;
        if (dy < 0 || dy >= Framebuffer::kHeight) continue;
        for (int x = 0; x < g.w; ++x) {
            int dx = x0 + x;
            if (dx < 0 || dx >= Framebuffer::kWidth) continue;
            std::uint8_t v =
                g.pixels[static_cast<std::size_t>(y) * g.w + x];
            if (v == MapView::kHudColour) continue;  // background: skip
            fb.data()[static_cast<std::size_t>(dy) * Framebuffer::kWidth +
                      dx] = v;
        }
    }
}

const HudGlyph* digitGlyph(int d) {
    switch (d) {
        case 0: return &kGlyph_0;
        case 1: return &kGlyph_1;
        case 2: return &kGlyph_2;
        case 4: return &kGlyph_4;  // extracted 2026-12-09, see hud_glyphs.inc
        case 5: return &kGlyph_5;
        case 6: return &kGlyph_6;
        case 8: return &kGlyph_8;
        case 9: return &kGlyph_9;
        default: return nullptr;  // 3, 7 unobserved (no bitmap)
    }
}

// F7 acted-unit ("grey statue") remap. The original draws an acted
// unit's sprite in greys only (verified: L's blue cap pixels 85 -> 0
// after acting, X3 c5 frame; the statue silhouette matches the normal
// icon). The exact per-pixel statue values are phase-dependent and
// were NOT extracted exactly (see F7-IMPLEMENT-2026-12-03.md §5);
// this table is the principled approximation: each FDOTHER palette-0
// index maps to the grey-ramp index (24..31, RGB 142/125/113/101/
// 85/73/60/48) nearest in luminance (0.299R+0.587G+0.114B). Grey
// indices map to themselves. Acceptance compares the post-combat
// frame with the statue region masked for exact pixels but asserts
// it is grey-only (no blue 72-77, no black 254).
const std::uint8_t kGreyRemap[256] = {
    31, 24, 24, 24, 24, 24, 24, 24, 28, 25, 29, 31, 31, 31, 31, 31,
    24, 24, 25, 26, 27, 28, 29, 31, 24, 25, 26, 27, 28, 29, 30, 31,
    30, 30, 31, 31, 31, 31, 31, 31, 24, 24, 24, 24, 24, 25, 26, 27,
    24, 24, 24, 25, 26, 27, 28, 29, 28, 29, 30, 31, 31, 31, 31, 31,
    24, 24, 24, 24, 25, 26, 28, 29, 27, 28, 29, 31, 31, 31, 31, 31,
    24, 24, 24, 25, 25, 26, 27, 28, 28, 29, 30, 31, 31, 31, 31, 31,
    26, 27, 28, 29, 30, 31, 31, 31, 24, 24, 25, 26, 27, 28, 30, 31,
    25, 27, 28, 29, 30, 31, 31, 31, 24, 24, 24, 24, 24, 25, 26, 26,
    24, 24, 25, 26, 28, 29, 30, 31, 27, 27, 28, 29, 30, 31, 31, 31,
    24, 24, 24, 24, 24, 24, 25, 29, 24, 24, 24, 24, 24, 25, 27, 28,
    24, 25, 25, 27, 28, 29, 30, 31, 24, 24, 24, 24, 24, 24, 24, 24,
    24, 24, 24, 24, 25, 25, 26, 26, 31, 24, 24, 24, 24, 24, 24, 25,
    24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 24, 25, 26,
    24, 24, 24, 25, 26, 27, 28, 29, 24, 24, 24, 24, 24, 26, 26, 27,
    28, 29, 29, 29, 29, 29, 29, 29, 29, 29, 29, 29, 29, 28, 28, 28,
    24, 24, 24, 24, 31, 31, 31, 31, 24, 24, 24, 24, 31, 24, 31, 24,
};

// Like Framebuffer::blitClipped, but every written pixel is remapped
// through kGreyRemap (F7 acted-unit statue rendering).
void blitClippedGrey(Framebuffer& fb, const Image& img, int x, int y,
                     int cx0, int cy0, int cx1, int cy1) {
    for (int sy = 0; sy < img.h; ++sy) {
        int dy = y + sy;
        if (dy < cy0 || dy > cy1 || dy < 0 || dy >= Framebuffer::kHeight)
            continue;
        for (int sx = 0; sx < img.w; ++sx) {
            int dx = x + sx;
            if (dx < cx0 || dx > cx1 || dx < 0 || dx >= Framebuffer::kWidth)
                continue;
            std::size_t s = static_cast<std::size_t>(sy) * img.w + sx;
            if (!img.written[s]) continue;
            fb.data()[static_cast<std::size_t>(dy) * Framebuffer::kWidth +
                      dx] = kGreyRemap[img.pixels[s]];
        }
    }
}

}  // namespace

bool Tileset::load(const DatArchive& shap, std::size_t entry,
                   std::string& error) {
    if (entry >= shap.count()) {
        error = "FDSHAP entry out of range";
        return false;
    }
    const std::uint8_t* d = shap.entryData(entry);
    std::size_t len = shap.length(entry);
    if (len < 6) {
        error = "tileset entry too short";
        return false;
    }
    int w = readU16LE(d);
    int h = readU16LE(d + 2);
    int count = readU16LE(d + 4);
    if (w != 24 || h != 24 || count <= 0) {
        error = "tileset header is not 24x24 (w=" + std::to_string(w) +
                " h=" + std::to_string(h) +
                " count=" + std::to_string(count) + ")";
        return false;
    }
    if (len < 6 + 4 * static_cast<std::size_t>(count)) {
        error = "tileset offset table overruns entry";
        return false;
    }
    std::vector<std::uint32_t> offs(count);
    for (int i = 0; i < count; ++i)
        offs[i] = readU32LE(d + 6 + 4 * i);
    if (offs[0] != 6 + 4 * static_cast<std::size_t>(count)) {
        error = "tileset first frame offset mismatch";
        return false;
    }
    frames_.assign(static_cast<std::size_t>(count), TileFrame());
    failed_ = 0;
    for (int i = 0; i < count; ++i) {
        std::uint32_t start = offs[i];
        std::uint32_t end =
            (i + 1 < count) ? offs[i + 1] : static_cast<std::uint32_t>(len);
        if (start > len || end > len || start > end) {
            ++failed_;
            continue;
        }
        std::string err;
        if (!decodeTokenStream(d + start, end - start, 24, 24,
                               frames_[i].image, err)) {
            // Tolerant: leave the frame blank (FDSHAP 50 has 2 such
            // frames); the failure is counted, not fatal.
            ++failed_;
            frames_[i].image = Image();
        }
    }
    return true;
}

bool FieldMap::load(const DatArchive& field, std::size_t entry,
                    std::string& error) {
    if (entry >= field.count()) {
        error = "FDFIELD entry out of range";
        return false;
    }
    const std::uint8_t* d = field.entryData(entry);
    std::size_t len = field.length(entry);
    if (len < 4) {
        error = "map entry too short";
        return false;
    }
    w_ = readU16LE(d);
    h_ = readU16LE(d + 2);
    if (w_ <= 0 || h_ <= 0 ||
        len != 4 + 4 * static_cast<std::size_t>(w_) * h_) {
        error = "map size formula mismatch (w=" + std::to_string(w_) +
                " h=" + std::to_string(h_) +
                " len=" + std::to_string(len) + ")";
        return false;
    }
    cells_.resize(static_cast<std::size_t>(w_) * h_);
    for (std::size_t i = 0; i < cells_.size(); ++i)
        cells_[i] = readU32LE(d + 4 + 4 * i);
    return true;
}

TerrainMod terrainModTileset6(std::uint16_t frame) {
    // Verified 2026-12-02 against the original (36 frames, 0
    // inconsistencies; F4-ANALYSIS.md section 4.4). Road frames
    // 0-15 (observed subset) -> (0,0); grass -> (+5,0); tree
    // 128-134 -> (-5,+10). Frames not listed are UNVERIFIED and
    // return (0,0) as an explicit placeholder.
    switch (frame) {
        case 0: case 1: case 2: case 3: case 5: case 10: case 11:
        case 12: case 14: case 15:
            return TerrainMod{0, 0};
        case 16: case 20: case 37: case 38: case 41: case 42: case 54:
        case 55: case 108: case 109: case 112: case 113: case 115:
        case 116: case 117: case 124: case 125: case 126: case 127:
        case 148:
            return TerrainMod{5, 0};
        case 128: case 129: case 130: case 131: case 133: case 134:
            return TerrainMod{-5, 10};
        default:
            return TerrainMod{0, 0};  // UNVERIFIED placeholder
    }
}

void MapView::setCursor(int x, int y) {
    cx_ = std::max(0, std::min(x, map_.width() - 1));
    cy_ = std::max(0, std::min(y, map_.height() - 1));
    clampCamera();
}

void MapView::setCamera(int ox, int oy) {
    ox_ = ox;
    oy_ = oy;
    clampCamera();
}

void MapView::clampCamera() {
    int maxOx = std::max(0, map_.width() * kTilePx - kViewW);
    int maxOy = std::max(0, map_.height() * kTilePx - kViewH);
    ox_ = std::max(0, std::min(ox_, maxOx));
    oy_ = std::max(0, std::min(oy_, maxOy));
}

bool MapView::applyKey(const std::string& key) {
    int nx = cx_, ny = cy_;
    if (key == "Up") {
        ny -= 1;
    } else if (key == "Down") {
        ny += 1;
    } else if (key == "Left") {
        nx -= 1;
    } else if (key == "Right") {
        nx += 1;
    } else {
        return false;  // Return/Escape/letters: no-op in map mode (F7)
    }
    // Cursor is clamped to the map edges. (Whether the original lets
    // the cursor sit on the outermost row/column is UNCONFIRMED: the
    // baseline reached col 1 / row 1 but never col 0 / row 0.)
    nx = std::max(0, std::min(nx, map_.width() - 1));
    ny = std::max(0, std::min(ny, map_.height() - 1));
    cx_ = nx;
    cy_ = ny;
    // Camera: keep the cursor's viewport row in [1,6] and column in
    // [1,11], moving in 24px steps.
    while (screenCol() < 1) ox_ -= kTilePx;
    while (screenCol() > 11) ox_ += kTilePx;
    while (screenRow() < 1) oy_ -= kTilePx;
    while (screenRow() > 6) oy_ += kTilePx;
    clampCamera();
    // HUD side (verified rule, see hudOnRight() in map.h): flip iff
    // the cursor tile now overlaps the rect where the HUD is.
    updateHudSide();
    return true;
}

// Flips hudRight_ iff the cursor tile's screen rect intersects the
// HUD rect on the side where the HUD currently is. HUD rects are
// x5-73 (left) / x246-314 (right), y161-194 (frame incl.); the
// cursor tile is 24x24 at (4+vcol*24, 4+vrow*24). A flip can only
// happen at vrow 6-7 (tile y 148-171 / 172-195 vs HUD y 161-194):
// vcol<=2 overlaps the left rect, vcol>=10 the right rect.
void MapView::updateHudSide() {
    int bx = kOriginX + cx_ * kTilePx - ox_;
    int by = kOriginY + cy_ * kTilePx - oy_;
    int hx0 = hudRight_ ? 246 : 5;
    int hx1 = hudRight_ ? 314 : 73;
    bool overlap = bx <= hx1 && bx + kTilePx - 1 >= hx0 && by <= 194 &&
                   by + kTilePx - 1 >= 161;
    if (overlap) hudRight_ = !hudRight_;
}

void MapView::setSprites(const IconSet* icons, const MapUnit* units,
                         std::size_t unitCount) {
    icons_ = icons;
    units_ = units;
    unitCount_ = unitCount;
}

const MapUnit* MapView::unitAt(int x, int y) const {
    for (std::size_t i = 0; i < unitCount_; ++i) {
        if (units_[i].x == x && units_[i].y == y) return &units_[i];
    }
    return nullptr;
}

int MapView::tileFrame(int x, int y) const {
    if (x < 0 || y < 0 || x >= map_.width() || y >= map_.height())
        return -1;
    return map_.tileIndex(x, y);
}

void MapView::render(Framebuffer& fb) const {
    renderTiles(fb);
    renderOverlays(fb);
}

void MapView::renderTiles(Framebuffer& fb) const {
    fb.clear(0);  // black border (index 0)
    // Map tiles (viewport 312x192 at screen offset (4,4)).
    int firstTx = ox_ / kTilePx;
    int firstTy = oy_ / kTilePx;
    int lastTx = (ox_ + kViewW - 1) / kTilePx;
    int lastTy = (oy_ + kViewH - 1) / kTilePx;
    for (int ty = firstTy; ty <= lastTy; ++ty) {
        for (int tx = firstTx; tx <= lastTx; ++tx) {
            if (tx < 0 || tx >= map_.width() || ty < 0 ||
                ty >= map_.height())
                continue;
            const Image& img = tiles_.frame(map_.tileIndex(tx, ty));
            fb.blit(img, kOriginX + tx * kTilePx - ox_,
                    kOriginY + ty * kTilePx - oy_);
        }
    }
}

void MapView::renderOverlays(Framebuffer& fb) const {
    // Cursor: four corner brackets (24x24 ring, 3px thick beveled
    // frame with 4px gaps at the edge midpoints), extracted from the
    // original (src/cursor_frame.inc; 255 = bare tile). Drawn over
    // the map, under the sprites (F5). Suppressed when the cursor
    // is hidden (F7, after a march).
    if (cursorVisible_) {
    int bx = kOriginX + cx_ * kTilePx - ox_;
    int by = kOriginY + cy_ * kTilePx - oy_;
    for (int r = 0; r < kTilePx; ++r) {
        int dy = by + r;
        if (dy < 0 || dy >= Framebuffer::kHeight) continue;
        for (int c = 0; c < kTilePx; ++c) {
            std::uint8_t v = kCursorRing[r][c];
            if (v == 255) continue;
            int dx = bx + c;
            if (dx < 0 || dx >= Framebuffer::kWidth) continue;
            fb.data()[static_cast<std::size_t>(dy) * Framebuffer::kWidth +
                      dx] = v;
        }
    }
    }
    // F5 sprites: one 24x24 icon per unit, drawn after the cursor
    // ring (sprites cover the ring where they overlap) and before
    // the HUD. The icon's top-left is (4 + x*24 - ox,
    // 4 + (y-1)*24 - oy + 18): icon rows 0..5 sit in tile (x, y-1)
    // and rows 6..23 in tile (x, y) (S coordinates). Clipped to
    // the viewport (312x192 at (4,4)). F7: an acted unit's icon is
    // drawn grey-remapped (blitClippedGrey, kGreyRemap) -- the
    // "grey statue" of X2/X3.
    if (icons_ != nullptr) {
        for (std::size_t i = 0; i < unitCount_; ++i) {
            const MapUnit& u = units_[i];
            // T17-fix (audit NC 2): the walk animation offsets the
            // walking unit's sprite pixel-by-pixel (u.px/u.py).
            int sx = kOriginX + u.x * kTilePx - ox_ + u.px;
            int sy = kOriginY + (u.y - 1) * kTilePx - oy_ + 18 + u.py;
            int iconIdx = animator_.iconIndex(u.iconBase);
            if (heroOverride_ && i == 0) {
                // Cutscene hero: fixed screen pose, not the tile
                // position / animator icon (see setHeroOverride).
                sx = heroX_;
                sy = heroY_;
                iconIdx = heroIcon_;
            }
            const Image& icon = icons_->icon(iconIdx);
            if (u.acted) {
                blitClippedGrey(fb, icon, sx, sy, kOriginX, kOriginY,
                                kOriginX + kViewW - 1,
                                kOriginY + kViewH - 1);
            } else {
                fb.blitClipped(icon, sx, sy, kOriginX, kOriginY,
                               kOriginX + kViewW - 1,
                               kOriginY + kViewH - 1);
            }
        }
    }
    // HUD: 69x34 beveled frame (ring from src/hud_frame.inc) around
    // the 63x28 box (index 73); thumbnail = cursor tile 1:1.
    // Suppressed in the war-report state (F7).
    if (!hudVisible_) return;
    int hudX = hudOnRight() ? 249 : 8;
    int frameX = hudX - 3;
    for (int r = 0; r < 34; ++r) {
        int dy = 161 + r;
        if (dy < 0 || dy >= Framebuffer::kHeight) continue;
        for (int c = 0; c < 69; ++c) {
            int dx = frameX + c;
            if (dx < 0 || dx >= Framebuffer::kWidth) continue;
            fb.data()[static_cast<std::size_t>(dy) * Framebuffer::kWidth +
                      dx] = kHudFrameRing[r][c];
        }
    }
    fillRect(fb, hudX, 164, hudX + 62, 191, kHudColour);
    // Thumbnail border: 1px bevel around the 24x24 tile — top row
    // and right column dark (index 75), left column and bottom row
    // light (index 207). (Measured on the left and right HUDs.)
    fillRect(fb, hudX + 2, 165, hudX + 27, 165, 75);
    fillRect(fb, hudX + 27, 165, hudX + 27, 190, 75);
    fillRect(fb, hudX + 2, 166, hudX + 2, 190, 207);
    fillRect(fb, hudX + 2, 190, hudX + 26, 190, 207);
    fb.blit(tiles_.frame(map_.tileIndex(cx_, cy_)), hudX + 3, 166);
    // F5 thumbnail portrait + number: if a unit sits ON the cursor
    // tile (S coordinates), its portrait sprite (current animation
    // phase) is drawn over the cursor tile, and its 3-digit number
    // is drawn at the cell bottom (rows 16-23, cols 3-20; digits
    // 6px wide, left-aligned in each 6px slot). Units with an
    // unverified number (enemies, -1) show the portrait only.
    // (The F4/F5 wording "the unit one row ABOVE the cursor tile"
    // was an artefact of the old F unit coordinates, where units
    // were stored one row above their S tile; in S coordinates the
    // portrait unit is the unit on the cursor tile itself.
    // See F7-IMPLEMENT-PLAN §1 and F7-BFS-NORTH-2026-12-03.md.)
    if (icons_ != nullptr) {
        const MapUnit* onCursor = unitAt(cx_, cy_);
        // F7: an acted unit's HUD thumbnail shows terrain only
        // (verified X2/X3: the grey-statue unit has no portrait/HP
        // in the HUD); only un-acted units show portrait + number.
        if (onCursor != nullptr && !onCursor->acted) {
            fb.blit(icons_->icon(animator_.iconIndex(onCursor->iconBase)),
                    hudX + 3, 166);
            if (onCursor->number >= 0) {
                int digits[3] = {onCursor->number / 100,
                                 (onCursor->number / 10) % 10,
                                 onCursor->number % 10};
                for (int di = 0; di < 3; ++di) {
                    const HudGlyph* g = digitGlyph(digits[di]);
                    if (g != nullptr)
                        blitGlyph(fb, *g, hudX + 6 + di * 6, 182);
                }
            }
        }
    }
    // HUD text: "A sNN" at y169, "D sNN" at y180 (left-HUD coords;
    // right HUD shifts x by +241). Glyphs are blitted skipping index
    // 73 so the box shows through.
    TerrainMod t = cursorTerrain();
    auto drawRow = [&](const HudGlyph& letter, int value, int rowY) {
        int dx = hudX == 8 ? 0 : 241;
        blitGlyph(fb, letter, 40 + dx, rowY);
        const HudGlyph* sign =
            value < 0 ? &kGlyph_minus : &kGlyph_plus;
        blitGlyph(fb, *sign, 48 + dx, rowY + (value < 0 ? 3 : 1));
        int mag = value < 0 ? -value : value;
        const HudGlyph* tens = digitGlyph((mag / 10) % 10);
        const HudGlyph* ones = digitGlyph(mag % 10);
        if (tens) blitGlyph(fb, *tens, 56 + dx, rowY);
        if (ones) blitGlyph(fb, *ones, 62 + dx, rowY);
    };
    drawRow(kGlyph_A, t.attack, 169);
    drawRow(kGlyph_D, t.defence, 180);
}

// T2 cutscene (hall) rendering: the map full-screen (320x200, no
// border/cursor/HUD) at a pixel camera, then the cutscene sprites.
// The hall cutscene's cameras are non-negative, so plain integer
// division gives the first visible tile. Sprites are clipped to the
// full frame (the original clips hall sprites to the frame edge).
void MapView::renderCutscene(Framebuffer& fb, int cameraX, int cameraY,
                             const IconSet* icons,
                             const CutsceneSprite* sprites,
                             std::size_t spriteCount) const {
    fb.clear(0);
    // Map tiles, full-screen at the pixel camera.
    int firstTx = cameraX / kTilePx;
    int firstTy = cameraY / kTilePx;
    int lastTx = (cameraX + Framebuffer::kWidth - 1) / kTilePx;
    int lastTy = (cameraY + Framebuffer::kHeight - 1) / kTilePx;
    for (int ty = firstTy; ty <= lastTy; ++ty) {
        for (int tx = firstTx; tx <= lastTx; ++tx) {
            if (tx < 0 || tx >= map_.width() || ty < 0 ||
                ty >= map_.height())
                continue;
            const Image& img = tiles_.frame(map_.tileIndex(tx, ty));
            fb.blit(img, tx * kTilePx - cameraX, ty * kTilePx - cameraY);
        }
    }
    // Cutscene sprites (caller-resolved icons), clipped to the full
    // frame. No cursor, no HUD: the hall cutscene has neither.
    if (icons != nullptr) {
        for (std::size_t i = 0; i < spriteCount; ++i) {
            const CutsceneSprite& s = sprites[i];
            fb.blitClipped(icons->icon(static_cast<std::size_t>(s.icon)),
                           s.mapX - cameraX, s.mapY - cameraY, 0, 0,
                           Framebuffer::kWidth - 1,
                           Framebuffer::kHeight - 1);
        }
    }
}
