// Battle small font, extracted from the original war report frame
// (verification/f7-battle/f7E-menu-space-ret.png, TURN 002).
// Blue letters: ink 169/173/177, shadow 76. Gold digits: ink 16/18/19,
// shadow 75. Background 233 = skip. Neighbour shadows removed by the
// down-left rule (see gen script). M/N/P/0/dot verified by exact
// template match across the title and bottom bar; E/R/I/D/F/C/Y/1/7
// pinned by the same anchors. Gold 5/6/9 are UNOBSERVED in the war
// report and are NOT present here (see battle.cpp).
#pragma once
#include <cstdint>

struct BattleGlyph { int w; int h; const std::uint8_t* pixels; };

// gold digits d3/d8 extracted below
// M: 8x8 palette indices (background 233 = skip)
static const std::uint8_t kBattle_M[64] = {
    233, 173, 169, 233, 233, 233, 177, 169, 76, 177, 173, 169,
    233, 177, 173, 169, 76, 177, 173, 173, 173, 173, 173, 169,
    76, 173, 169, 76, 169, 76, 173, 169, 76, 173, 169, 76,
    233, 76, 173, 169, 76, 173, 169, 233, 233, 76, 173, 169,
    76, 173, 169, 233, 233, 76, 173, 169, 76, 76, 233, 233,
    233, 76, 76, 233,
};
static const BattleGlyph kBattleGlyph_M = {8, 8, kBattle_M};

// A: 6x8 palette indices (background 233 = skip)
static const std::uint8_t kBattle_A[48] = {
    233, 233, 233, 169, 233, 233, 233, 233, 173, 173, 169, 233,
    233, 173, 169, 76, 173, 169, 76, 173, 169, 76, 173, 169,
    76, 173, 173, 173, 173, 169, 76, 173, 169, 76, 173, 169,
    76, 173, 169, 76, 173, 169, 76, 76, 233, 76, 76, 233,
};
static const BattleGlyph kBattleGlyph_A = {6, 8, kBattle_A};

// P: 6x8 palette indices (background 233 = skip)
static const std::uint8_t kBattle_P[48] = {
    233, 177, 173, 173, 169, 233, 76, 173, 169, 76, 173, 169,
    76, 173, 169, 76, 173, 169, 76, 177, 173, 173, 169, 233,
    76, 173, 169, 76, 233, 233, 76, 173, 169, 233, 233, 233,
    76, 173, 169, 233, 233, 233, 76, 76, 233, 233, 233, 233,
};
static const BattleGlyph kBattleGlyph_P = {6, 8, kBattle_P};

// T: 6x8 palette indices (background 233 = skip)
static const std::uint8_t kBattle_T[48] = {
    233, 177, 173, 173, 169, 233, 76, 76, 173, 169, 233, 233,
    233, 76, 173, 169, 233, 233, 233, 76, 173, 169, 233, 233,
    233, 76, 173, 169, 233, 233, 233, 76, 173, 169, 233, 233,
    233, 76, 173, 169, 233, 233, 233, 76, 76, 233, 233, 233,
};
static const BattleGlyph kBattleGlyph_T = {6, 8, kBattle_T};

// U: 6x8 palette indices (background 233 = skip)
static const std::uint8_t kBattle_U[56] = {
    233, 173, 169, 233, 173, 169, 233, 76, 173, 169, 76, 173, 169, 233, 76, 173,
    169, 76, 173, 169, 233, 76, 173, 169, 76, 173, 169, 233, 76, 173, 169, 76,
    173, 169, 233, 76, 177, 169, 76, 173, 169, 233, 76, 76, 177, 173, 169, 233,
    233, 233, 76, 76, 76, 233, 233, 233,
};
static const BattleGlyph kBattleGlyph_U = {7, 8, kBattle_U};

// R: 6x8 palette indices (background 233 = skip)
static const std::uint8_t kBattle_R[56] = {
    233, 173, 173, 173, 169, 233, 233, 76, 173, 169, 76, 173, 169, 233, 76, 173,
    169, 76, 173, 169, 233, 76, 173, 173, 173, 169, 233, 233, 76, 173, 173, 169,
    233, 233, 233, 76, 177, 173, 173, 169, 233, 233, 76, 173, 169, 76, 173, 169,
    233, 76, 76, 233, 76, 76, 233, 233,
};
static const BattleGlyph kBattleGlyph_R = {7, 8, kBattle_R};

// N: 5x8 palette indices (background 233 = skip)
static const std::uint8_t kBattle_N[48] = {
    233, 169, 233, 233, 173, 169, 76, 173, 169, 76, 173, 169, 76, 173, 173, 173,
    173, 169, 76, 173, 173, 177, 173, 169, 76, 173, 169, 76, 173, 169, 76, 173,
    169, 76, 173, 169, 76, 173, 169, 76, 76, 169, 76, 76, 233, 233, 76, 233,
};
static const BattleGlyph kBattleGlyph_N = {6, 8, kBattle_N};

// dot: 3x8 palette indices (background 233 = skip)
static const std::uint8_t kBattle_dot[24] = {
    233, 233, 233, 233, 233, 233, 233, 233, 233, 233, 169, 169,
    76, 177, 169, 76, 76, 233, 233, 233, 233, 233, 233, 233,
};
static const BattleGlyph kBattleGlyph_dot = {3, 8, kBattle_dot};

// E: 6x8 palette indices (background 233 = skip)
static const std::uint8_t kBattle_E[48] = {
    233, 177, 173, 173, 173, 169, 76, 173, 169, 76, 76, 233,
    76, 173, 169, 233, 233, 233, 76, 177, 173, 173, 169, 233,
    76, 173, 169, 76, 233, 233, 76, 173, 169, 233, 233, 233,
    76, 177, 173, 173, 173, 169, 76, 76, 76, 76, 76, 233,
};
static const BattleGlyph kBattleGlyph_E = {6, 8, kBattle_E};

// Y: 6x8 palette indices (background 233 = skip)
static const std::uint8_t kBattle_Y[48] = {
    233, 169, 233, 233, 233, 169, 76, 173, 233, 233, 76, 173,
    76, 177, 169, 233, 169, 177, 76, 76, 173, 169, 173, 233,
    233, 76, 76, 173, 233, 233, 233, 233, 76, 173, 233, 233,
    233, 233, 76, 177, 233, 233, 233, 233, 76, 233, 233, 233,
};
static const BattleGlyph kBattleGlyph_Y = {6, 8, kBattle_Y};

// F: 6x8 palette indices (background 233 = skip)
static const std::uint8_t kBattle_F[48] = {
    233, 177, 173, 173, 173, 169, 76, 173, 169, 76, 76, 233,
    76, 173, 169, 233, 233, 233, 76, 177, 173, 173, 169, 233,
    76, 173, 169, 76, 233, 233, 76, 173, 169, 233, 233, 233,
    76, 177, 169, 233, 233, 233, 76, 76, 233, 233, 233, 233,
};
static const BattleGlyph kBattleGlyph_F = {6, 8, kBattle_F};

// I: 4x8 palette indices (background 233 = skip)
static const std::uint8_t kBattle_I[40] = {
    233, 177, 173, 173, 169, 76, 76, 173, 169, 233, 233, 76, 173, 169, 233, 233,
    76, 173, 169, 233, 233, 76, 173, 169, 233, 233, 76, 173, 169, 233, 233, 177,
    173, 173, 169, 76, 76, 76, 76, 233,
};
static const BattleGlyph kBattleGlyph_I = {5, 8, kBattle_I};

// D: 6x8 palette indices (background 233 = skip)
static const std::uint8_t kBattle_D[48] = {
    233, 177, 173, 173, 169, 233, 76, 173, 169, 76, 173, 169,
    76, 173, 169, 76, 173, 169, 76, 173, 169, 76, 173, 169,
    76, 173, 169, 76, 173, 169, 76, 173, 169, 76, 173, 169,
    76, 177, 173, 173, 169, 233, 76, 76, 76, 76, 233, 233,
};
static const BattleGlyph kBattleGlyph_D = {6, 8, kBattle_D};

// C: 6x8 palette indices (background 233 = skip)
static const std::uint8_t kBattle_C[48] = {
    233, 233, 177, 173, 173, 169, 233, 173, 169, 76, 76, 233,
    76, 173, 169, 233, 233, 233, 76, 173, 169, 233, 233, 233,
    76, 173, 169, 233, 233, 233, 76, 173, 169, 233, 233, 233,
    76, 76, 177, 173, 173, 169, 233, 76, 76, 76, 76, 233,
};
static const BattleGlyph kBattleGlyph_C = {6, 8, kBattle_C};

// colon: 3x8 palette indices (background 233 = skip)
static const std::uint8_t kBattle_colon[24] = {
    233, 233, 233, 233, 233, 233, 233, 233, 233, 233, 169, 169,
    76, 177, 169, 76, 76, 233, 233, 233, 233, 233, 233, 233,
};
static const BattleGlyph kBattleGlyph_colon = {3, 8, kBattle_colon};

// d0: 6x8 palette indices (background 233 = skip)
static const std::uint8_t kBattle_d0[48] = {
    233, 233, 19, 18, 16, 233, 233, 18, 16, 75, 18, 16,
    75, 16, 233, 75, 75, 16, 75, 16, 233, 233, 75, 16,
    75, 16, 233, 233, 75, 16, 75, 18, 16, 233, 18, 16,
    75, 75, 19, 18, 16, 233, 233, 75, 75, 75, 233, 233,
};
static const BattleGlyph kBattleGlyph_d0 = {6, 8, kBattle_d0};

// d1: 5x8 palette indices (background 233 = skip)
static const std::uint8_t kBattle_d1[40] = {
    233, 233, 18, 16, 233, 233, 19, 18, 16, 233, 75, 75,
    18, 16, 233, 233, 75, 18, 16, 233, 233, 75, 18, 16,
    233, 233, 75, 18, 16, 233, 233, 19, 18, 18, 16, 75,
    75, 75, 75, 233,
};
static const BattleGlyph kBattleGlyph_d1 = {5, 8, kBattle_d1};

// d2: 6x8 palette indices (background 233 = skip)
static const std::uint8_t kBattle_d2[48] = {
    233, 19, 18, 18, 16, 233, 75, 75, 75, 75, 18, 16,
    233, 233, 233, 75, 18, 16, 233, 233, 233, 18, 16, 233,
    233, 233, 18, 16, 233, 233, 233, 18, 16, 233, 233, 233,
    75, 19, 18, 18, 18, 16, 75, 75, 75, 75, 75, 233,
};
static const BattleGlyph kBattleGlyph_d2 = {6, 8, kBattle_d2};

// d4: 6x8 palette indices (background 233 = skip)
static const std::uint8_t kBattle_d4[48] = {
    233, 233, 233, 233, 16, 233, 233, 233, 233, 18, 16, 233,
    233, 233, 18, 18, 16, 233, 233, 18, 16, 75, 16, 233,
    75, 19, 18, 18, 18, 16, 75, 75, 75, 75, 16, 233,
    233, 233, 233, 75, 16, 233, 233, 233, 233, 75, 233, 233,
};
static const BattleGlyph kBattleGlyph_d4 = {6, 8, kBattle_d4};

// d7: 6x8 palette indices (background 233 = skip)
static const std::uint8_t kBattle_d7[48] = {
    233, 19, 19, 18, 18, 16, 75, 75, 75, 75, 18, 16,
    233, 233, 233, 75, 18, 16, 233, 233, 233, 18, 16, 233,
    233, 233, 18, 16, 233, 233, 233, 19, 16, 233, 233, 233,
    75, 18, 16, 233, 233, 233, 75, 75, 233, 233, 233, 233,
};
static const BattleGlyph kBattleGlyph_d7 = {6, 8, kBattle_d7};

// b0: 6x8 palette indices (background 233 = skip)
static const std::uint8_t kBattle_b0[48] = {
    233, 233, 177, 173, 169, 233, 233, 173, 169, 75, 173, 169,
    75, 169, 233, 75, 75, 169, 75, 169, 233, 233, 75, 169,
    75, 169, 233, 233, 75, 169, 75, 173, 169, 233, 173, 169,
    75, 75, 177, 173, 169, 233, 233, 75, 75, 75, 233, 233,
};
static const BattleGlyph kBattleGlyph_b0 = {6, 8, kBattle_b0};

// b1: 6x8 palette indices (background 233 = skip)
static const std::uint8_t kBattle_b1[48] = {
    233, 233, 233, 169, 233, 233, 233, 233, 173, 173, 169, 233,
    233, 177, 76, 173, 233, 233, 76, 233, 177, 173, 169, 233,
    233, 76, 76, 173, 233, 169, 233, 233, 173, 173, 169, 233,
    233, 76, 76, 177, 233, 233, 233, 233, 76, 233, 233, 233,
};
static const BattleGlyph kBattleGlyph_b1 = {6, 8, kBattle_b1};

// b3: 6x8 palette indices (background 233 = skip)
static const std::uint8_t kBattle_b3[48] = {
    233, 177, 173, 173, 169, 233, 75, 75, 75, 75, 173, 169,
    233, 233, 233, 75, 173, 169, 233, 233, 177, 173, 169, 233,
    233, 75, 75, 75, 173, 169, 233, 233, 233, 75, 173, 169,
    233, 177, 173, 173, 169, 233, 75, 75, 75, 75, 233, 233,
};
static const BattleGlyph kBattleGlyph_b3 = {6, 8, kBattle_b3};

// b8: 6x8 palette indices (background 233 = skip)
// T18 re-audit NC-2 (2026-12-10): row 3 col 5 is 74, not 233.
// The glyph was extracted from the war report frame, where the
// number-box background is ALSO 74, so the 74 ink pixel there was
// misread as background/transparent during extraction. The status
// window proves it is ink: its background is 73, and the original
// mage frame shows 74 at the "8" row 3 col 5 (x152 y33/y42). The
// war report pixel (181,179) in the original frame
// (f7E-menu-space-ret.png) is likewise 74. Changing the shared
// glyph is safe for the war report: 74 ink over the 74 box fill
// renders identically to transparent over the same fill.
static const std::uint8_t kBattle_b8[48] = {
    233, 233, 173, 173, 169, 233, 233, 173, 169, 75, 173, 169,
    75, 177, 169, 75, 173, 169, 75, 75, 173, 173, 169, 74,
    233, 173, 169, 75, 173, 169, 75, 173, 169, 75, 173, 169,
    75, 75, 177, 173, 169, 233, 233, 75, 75, 75, 233, 233,
};
static const BattleGlyph kBattleGlyph_b8 = {6, 8, kBattle_b8};


// H: extracted from the original enemy-C status window.
static const std::uint8_t kBattle_H[64] = {
    233, 173, 169, 233, 233, 233, 173, 169, 75, 173, 169, 233, 233, 75, 173, 169,
    75, 173, 169, 233, 233, 75, 173, 169, 75, 177, 173, 173, 173, 177, 173, 169,
    75, 173, 169, 75, 75, 75, 173, 169, 75, 173, 169, 233, 233, 75, 173, 169,
    75, 173, 169, 233, 233, 75, 173, 169, 75, 75, 233, 233, 233, 75, 75, 233,
};
static const BattleGlyph kBattleGlyph_H = {8, 8, kBattle_H};

// L: extracted from the original enemy-C status window.
static const std::uint8_t kBattle_L[56] = {
    233, 173, 169, 233, 233, 233, 173, 75, 173, 169, 233, 233, 75, 173, 75, 173,
    169, 233, 233, 75, 173, 75, 173, 169, 233, 233, 75, 173, 75, 173, 169, 233,
    233, 75, 177, 75, 173, 169, 233, 233, 75, 75, 75, 177, 173, 169, 169, 169,
    75, 75, 75, 75, 75, 75, 233, 233,
};
static const BattleGlyph kBattleGlyph_L = {7, 8, kBattle_L};

// V: extracted from the original enemy-C status window.
static const std::uint8_t kBattle_V[48] = {
    173, 169, 233, 173, 169, 233, 173, 169, 75, 173, 169, 233, 173, 169, 75, 173,
    169, 233, 173, 169, 75, 173, 169, 233, 177, 169, 75, 173, 169, 233, 75, 173,
    173, 169, 233, 233, 75, 75, 169, 233, 233, 233, 233, 75, 233, 233, 233, 233,
};
static const BattleGlyph kBattleGlyph_V = {6, 8, kBattle_V};

// b5: extracted from the original enemy-C status window.
static const std::uint8_t kBattle_b5[48] = {
    233, 177, 173, 173, 173, 169, 75, 173, 169, 75, 75, 233, 75, 173, 169, 233,
    233, 233, 75, 177, 173, 173, 169, 233, 75, 75, 75, 75, 173, 169, 233, 233,
    233, 75, 173, 169, 233, 177, 177, 173, 169, 233, 75, 75, 75, 75, 233, 233,
};
static const BattleGlyph kBattleGlyph_b5 = {6, 8, kBattle_b5};

// b2: extracted from the original enemy-C status window.
static const std::uint8_t kBattle_b2[48] = {
    233, 177, 173, 173, 169, 233, 75, 75, 75, 75, 173, 169, 233, 233, 233, 75,
    173, 169, 233, 233, 233, 173, 169, 233, 233, 233, 173, 169, 233, 233, 233, 173,
    169, 233, 233, 233, 75, 177, 173, 173, 173, 169, 75, 75, 75, 75, 75, 233,
};
static const BattleGlyph kBattleGlyph_b2 = {6, 8, kBattle_b2};

// b4: extracted from the original enemy-C status window.
static const std::uint8_t kBattle_b4[48] = {
    233, 233, 233, 233, 169, 233, 233, 233, 233, 173, 169, 233, 233, 233, 173, 173,
    169, 233, 233, 173, 169, 75, 169, 233, 75, 177, 173, 173, 173, 169, 75, 75,
    75, 75, 169, 233, 233, 233, 233, 75, 169, 233, 233, 233, 233, 75, 233, 233,
};
static const BattleGlyph kBattleGlyph_b4 = {6, 8, kBattle_b4};

// Status-window "1" (from the enemy-C HP value "051").
// Narrower than the war-report "1" (kBattleGlyph_b1).
static const std::uint8_t kBattle_b1s[48] = {
    233, 233, 173, 169, 233, 233, 233, 177, 173, 169, 233, 233, 75, 75, 173, 169,
    233, 233, 233, 75, 173, 169, 233, 233, 233, 75, 173, 169, 233, 233, 233, 75,
    173, 169, 233, 233, 233, 177, 173, 173, 169, 233, 75, 75, 75, 75, 233, 233,
};
static const BattleGlyph kBattleGlyph_b1s = {6, 8, kBattle_b1s};
