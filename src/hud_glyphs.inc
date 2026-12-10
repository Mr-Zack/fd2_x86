// HUD A/D glyphs extracted from original DOSBox screenshots
// (verification/f4-map/extract_glyphs.py; bitmaps verified identical
// between the A row and the D row). Values are FDOTHER palette-0
// indices; 73 is the HUD background (a glyph pixel equal to 73 is
// skipped when blitting, so the box shows through).
// Layout (left HUD, box x8..70, y164..191; right HUD: x += 241):
//   A/D row: letter/digits y0 = 169 (A) / 180 (D); '+' y0 = row+1;
//   '-' y0 = row+3. x: letter 40, sign 48, tens 56, ones 62.
// Only the glyphs observed in the baseline are present (A, D, +, -,
// 0, 1, 5); other digits are unobserved and have no bitmap.
#pragma once
#include <cstdint>

struct HudGlyph {
    int w;
    int h;
    const std::uint8_t* pixels;  // w*h palette-0 indices, row-major
};

static const std::uint8_t kGlyphPixels_A[48] = {
    73, 73, 73, 169, 73, 73,
    73, 73, 177, 173, 169, 73,
    73, 177, 169, 75, 173, 169,
    75, 173, 169, 75, 173, 169,
    75, 173, 173, 177, 173, 169,
    75, 173, 169, 75, 173, 169,
    75, 173, 169, 75, 173, 169,
    75, 75, 73, 75, 75, 73,
};
static const HudGlyph kGlyph_A = {6, 8, kGlyphPixels_A};

static const std::uint8_t kGlyphPixels_D[48] = {
    73, 177, 173, 173, 169, 73,
    75, 173, 169, 75, 173, 169,
    75, 173, 169, 75, 173, 169,
    75, 173, 169, 75, 173, 169,
    75, 173, 169, 75, 173, 169,
    75, 173, 169, 75, 173, 169,
    75, 177, 173, 173, 169, 73,
    75, 75, 75, 75, 73, 73,
};
static const HudGlyph kGlyph_D = {6, 8, kGlyphPixels_D};

static const std::uint8_t kGlyphPixels_plus[36] = {
    73, 73, 73, 169, 73, 73,
    73, 73, 75, 169, 73, 73,
    73, 177, 173, 173, 169, 169,
    75, 75, 75, 173, 75, 73,
    73, 73, 75, 177, 73, 73,
    73, 73, 75, 73, 73, 73,
};
static const HudGlyph kGlyph_plus = {6, 6, kGlyphPixels_plus};

static const std::uint8_t kGlyphPixels_minus[12] = {
    73, 177, 173, 173, 169, 169,
    75, 75, 75, 75, 75, 73,
};
static const HudGlyph kGlyph_minus = {6, 2, kGlyphPixels_minus};

static const std::uint8_t kGlyphPixels_0[48] = {
    73, 73, 177, 173, 169, 73,
    73, 173, 169, 75, 173, 169,
    75, 169, 73, 75, 75, 169,
    75, 169, 73, 73, 75, 169,
    75, 169, 73, 73, 75, 169,
    75, 173, 169, 73, 173, 169,
    75, 75, 177, 173, 169, 73,
    73, 75, 75, 75, 73, 73,
};
static const HudGlyph kGlyph_0 = {6, 8, kGlyphPixels_0};

static const std::uint8_t kGlyphPixels_1[40] = {
    73, 73, 173, 169, 73,
    73, 177, 173, 169, 73,
    75, 75, 173, 169, 73,
    73, 75, 173, 169, 73,
    73, 75, 173, 169, 73,
    73, 75, 173, 169, 73,
    73, 177, 173, 173, 169,
    75, 75, 75, 75, 73,
};
static const HudGlyph kGlyph_1 = {5, 8, kGlyphPixels_1};

static const std::uint8_t kGlyphPixels_5[48] = {
    73, 177, 173, 173, 173, 169,
    75, 173, 169, 75, 75, 73,
    75, 173, 169, 73, 73, 73,
    75, 177, 173, 173, 169, 73,
    75, 75, 75, 75, 173, 169,
    73, 73, 73, 75, 173, 169,
    73, 177, 177, 173, 169, 73,
    75, 75, 75, 75, 73, 73,
};
static const HudGlyph kGlyph_5 = {6, 8, kGlyphPixels_5};

// Digits 2, 8, 9 (F5): extracted from the original HUD thumbnails
// (verification/f5-sprite; member/enemy/enemyR/enemyL shots).
// Same 6x8 font as 0/1/5 (light blue 169/173/177, shadow 75 down-left
// of each light-blue pixel, 73 = skip). 2 from the hero's "029"
// (member shot, phase A); 8 from memL's "089" (enemyL shot);
// 9 from the hero's "029" (member shot, phase A). Verified by
// re-rendering the thumbnails pixel-exact (RGB) against the
// originals: member/enemy/enemyR 0 diffs; enemyL residual 27 diffs
// in the 9 area of one shot (suspected torn frame, see
// F5-ANALYSIS.md).
static const std::uint8_t kGlyphPixels_2[48] = {
    73, 177, 177, 173, 173, 169,
    75, 75, 75, 75, 173, 169,
    73, 73, 73, 75, 173, 169,
    73, 73, 73, 173, 169, 73,
    73, 73, 173, 169, 73, 73,
    73, 177, 169, 73, 73, 73,
    75, 173, 169, 73, 73, 73,
    75, 75, 73, 73, 73, 73,
};
static const HudGlyph kGlyph_2 = {6, 8, kGlyphPixels_2};

// Digit 4: extracted 2026-12-09 from the original p2 frame
// (verification/opening-script/t17-orig-controls/D-after-confirm.png,
// the hero's HUD number "042", slot x20..26, y182..190). Same 6x8
// font (light blue 169/173/177, shadow 75, 73 = skip). Method
// validated by exact reproduction of kGlyphPixels_0 from the
// adjacent "0" slot (48/48) with the same RGB->index map
// (75=(28,52,117), 169=(211,227,251), 173=(166,195,239),
// 177=(121,162,227)). digitGlyph(4) used to return nullptr, so the
// "4" slot showed the portrait's red torso through it; that cost
// ~30px in the fix-driver HUD check (329px at an unlucky cycler
// phase, min 88px across blink phases).
static const std::uint8_t kGlyphPixels_4[48] = {
    73, 73, 73, 73, 169, 73,
    73, 73, 73, 173, 169, 73,
    73, 73, 173, 173, 169, 73,
    73, 173, 169, 75, 169, 73,
    75, 177, 173, 173, 173, 169,
    75, 75, 75, 75, 169, 73,
    73, 73, 73, 75, 169, 73,
    73, 73, 73, 75, 73, 73,
};
static const HudGlyph kGlyph_4 = {6, 8, kGlyphPixels_4};

static const std::uint8_t kGlyphPixels_8[48] = {
    73, 73, 173, 173, 169, 73,
    73, 173, 169, 75, 173, 169,
    75, 177, 169, 75, 173, 169,
    75, 75, 173, 173, 169, 74,
    73, 173, 169, 75, 173, 169,
    75, 173, 169, 75, 173, 169,
    75, 75, 177, 173, 169, 73,
    73, 75, 75, 75, 73, 73,
};
static const HudGlyph kGlyph_8 = {6, 8, kGlyphPixels_8};

static const std::uint8_t kGlyphPixels_9[48] = {
    73, 73, 177, 173, 169, 73,
    73, 177, 169, 75, 173, 169,
    75, 173, 169, 75, 173, 169,
    75, 75, 177, 173, 173, 169,
    73, 75, 75, 75, 173, 169,
    73, 73, 73, 75, 173, 169,
    73, 73, 177, 173, 169, 73,
    73, 75, 75, 75, 73, 73,
};
static const HudGlyph kGlyph_9 = {6, 8, kGlyphPixels_9};

// Digit 6 (F5): extracted from the memL "086" thumbnails (enemyL
// D1c shot + the memL-a/b/c re-run). The extraction is identical
// across all three idle phases (icons 48/49/50), so it is free of
// portrait-coincidence false negatives. Note the third digit of
// memL's number is a 6, not a 9 (the earlier "089" read was wrong:
// the glyph is a diagonal-top + loop-bottom 6).
static const std::uint8_t kGlyphPixels_6[48] = {
    73, 73, 73, 173, 173, 169,
    73, 73, 173, 169, 75, 73,
    73, 177, 169, 73, 73, 73,
    75, 173, 173, 173, 169, 73,
    75, 173, 169, 75, 173, 169,
    75, 177, 169, 75, 173, 169,
    75, 75, 173, 173, 169, 73,
    73, 75, 75, 75, 73, 73,
};
static const HudGlyph kGlyph_6 = {6, 8, kGlyphPixels_6};
