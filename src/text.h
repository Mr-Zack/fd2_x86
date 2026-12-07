#pragma once
// F6 text: FDTXT decoder + 16x16 font-table glyph blitter + dialog box
// renderer (verified 2026-12-03, see verification/f6-text/F6-ANALYSIS.md
// and docs/PLAN.md F6).
//
// FDTXT format (cracked 2026-12-03, verified against 19 screenshot-read
// opening sentences, character-identical):
//   34 entries; each entry = u16 LE sub-offset table (first value =
//   2*subCount) + sub-strings; 1016 sub-strings total.
//   A sub-string = a sequence of blocks; each block:
//     [0xFFEC|0xFFED|0xFFEE|0xFFEF, speakerByte, ...u16 stream...]
//     0xFFFE = line break (usually followed by 0x00B5, a control
//       parameter; the 0x00B5 is OPTIONAL -- e1 s0 has an 0xFFFE
//       followed directly by a glyph)
//     0xFFFD = pause + line break (usually followed by 0x00B5)
//     0xFFFF = end of sub-string.
//   Sub-strings that do not start with a block header are plain
//   glyph strings (labels, names, quoted lines, no speaker): a
//   single glyph-index stream ending with 0xFFFF. Found in e26
//   s2/s3, e27 s17..s23, e29 s0, e31 s2..s45, and all of entry 0
//   (a glyph-index reference table, indices 0..660 in order).
//   Text is u16 glyph indices (1 per character, quotes included) into
//   the FDOTHER.DAT entry 4 font table (32 bytes/glyph, 16x16 1bpp
//   MSB-first, 2 bytes/row, 1824 glyphs, index 0..1823).
//   0x00B5 as a glyph index is blank (0 ink); it is a control
//   parameter after 0xFFFE/0xFFFD and a genuine (blank) glyph index
//   anywhere else (entry 0's index table).
//
// Dialog layout (measured from the original's 320x200 frames):
//   Top box (non-hero speaker):    outer x 4..315, y 4..87;
//     fill interior x 8..311, y 5..85; text lines y 9, 28, 47;
//     first line cells x0 15, continuation lines x0 31; right edge 223.
//   Bottom box (hero):             outer x 4..315, y 100..187;
//     fill interior x 8..311, y 101..185; text lines y 119, 138, 157;
//     first line cells x0 95, continuation lines x0 111; right edge 303.
//   A display line holds 13 glyphs on the block's first line, 12 on
//   every later line (consequence of the x0 / right-edge geometry).
//   The box shows the most recent 3 lines (scrolling window); the
//   typewriter types char by char; 0xFFFD pauses typing until
//   Return/Space; at the block end it waits for Return/Space.
//   A small downward triangle (the "more" indicator) is drawn centred
//   on the text area just below the 3rd line (top: x 112..124,
//   y 72..80) whenever more text follows in the same block.
//   The portrait is drawn on the opposite side of the box from the
//   text (top box: right, x ~230..319; bottom box: left, x 0..99).
//   Portrait bitmaps live in DATO.DAT, whose image format is NOT yet
//   decoded (see F6-ANALYSIS.md); the renderer draws the portrait
//   area as dialog fill until a DATO decoder exists (portrait hook:
//   DialogRenderer::setPortrait).
//
// Palette (FDOTHER.DAT entry 0, the map palette, which is active
// during dialog): text main 205, text shadow 76 (the glyph blitted
// at (+1,-1) and (+1,0) in this colour; verified pixel-exact),
// dialog fill 74, border light 189, border dark 99, indicator/white
// 253.

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#include "dat.h"
#include "image.h"

// --- FDTXT parsing -------------------------------------------------

struct TextBlock {
    std::uint16_t header = 0;   // 0xFFEC..0xFFEF
    std::uint16_t speaker = 0;  // byte after the header
    // Raw u16 body (glyph indices + 0xFFFE/0xFFFD/0x00B5 controls),
    // excluding the header/speaker and the trailing 0xFFFF.
    std::vector<std::uint16_t> body;

    // One display line, produced by flowLines(): glyphs in order, and
    // pauseBefore = true when an 0xFFFD precedes this line (the
    // typewriter pauses before typing it).
    struct Line {
        std::vector<std::uint16_t> glyphs;
        bool pauseBefore = false;
    };
    // All display lines of the block, in order. Filled by flowLines().
    std::vector<Line> lines;
};

// Flows a block body into display lines (greedy; the block's first
// line holds 13 glyphs, every later line 12; 0xFFFE and 0xFFFD both
// end the current line; 0xFFFD additionally marks the next line as
// pauseBefore; 0x00B5 is skipped as a control parameter).
// Fills block.lines. Returns false (with error) on a stray 0x00B5 or
// an unknown control (>= 0xFFEC other than the documented ones).
bool flowBlockLines(TextBlock& block, std::string& error);

class FdText {
public:
    bool load(const DatArchive& fdtext, std::string& error);
    std::size_t entryCount() const { return subs_.size(); }
    std::size_t subCount(std::size_t entry) const {
        return entry < subs_.size() ? subs_[entry].size() : 0;
    }
    // Parses entry/sub into blocks (with lines flowed). Returns false
    // on malformed data (bad sub-offset table, a block that does not
    // start with a header, a missing 0xFFFF, or a flow error).
    bool parseSub(std::size_t entry, std::size_t sub,
                  std::vector<TextBlock>& out, std::string& error) const;
    // Total number of sub-strings across all entries (1016).
    std::size_t totalSubs() const;

private:
    // entry -> per-sub (offset, length) within the entry, plus each
    // entry's file offset (so parseSub can locate the sub bytes).
    std::vector<std::vector<std::pair<std::uint32_t, std::uint32_t>>> subs_;
    std::vector<std::uint32_t> entryOffsets_;
    const std::uint8_t* data_ = nullptr;  // archive base (entry 0)
    std::size_t len_ = 0;
};

// --- Font table ----------------------------------------------------

// FDOTHER.DAT entry 4: 1824 glyphs x 32 bytes, 16x16 1bpp MSB-first
// (2 bytes/row). Glyph i is at entry offset i*32. Verified exactly
// for indices 0x22E, 0x25E, 0x244 (stride 26 glyphs = 832 bytes).
class FontTable {
public:
    static constexpr int kGlyphCount = 1824;
    static constexpr int kGlyphBytes = 32;
    static constexpr int kGlyphWidth = 16;
    static constexpr int kGlyphHeight = 16;

    bool load(const std::uint8_t* data, std::size_t len,
              std::string& error);
    bool valid(std::uint16_t index) const { return index < kGlyphCount; }
    // Writes the 16x16 1bpp bitmap (row-major, 1 = ink) into out[256].
    void glyphBitmap(std::uint16_t index, std::uint8_t* out) const;

private:
    const std::uint8_t* data_ = nullptr;
};

// --- Dialog rendering ----------------------------------------------

// Which side of the box the portrait is on (and hence which box the
// text uses). The original puts the hero (speaker byte 0 with an
// 0xFFEE header) in the bottom box and everyone else in the top box;
// see DialogBox::boxFor.
enum class DialogSide { Top, Bottom };

struct DialogGeometry {
    int boxX0 = 4, boxY0 = 4, boxX1 = 315, boxY1 = 87;
    int fillX0 = 8, fillY0 = 5, fillX1 = 311, fillY1 = 85;
    // Text line slots, 19 px apart. The box fits 4 lines: the 4th
    // slot (y=66 top / y=176 bottom) is used when a no-pause block's
    // lines were formed by explicit 0xFFFE breaks (T3: e1 s1 b1 shows
    // all 4 lines; capacity-wrapped blocks scroll to the last 3).
    int lineY[4] = {9, 28, 47, 66};
    int firstLineX0 = 15, contLineX0 = 31, rightEdge = 223;
    int portraitX0 = 230, portraitY0 = 5, portraitX1 = 319,
        portraitY1 = 99;
    int moreX0 = 112, moreY0 = 72, moreX1 = 124, moreY1 = 80;
};

DialogGeometry dialogGeometry(DialogSide side);

// The dialog state machine: one block at a time. Feed it glyphs via
// advance() (one char per call = one typewriter step); Return/Space
// is keyAdvance(). The visible text is the most recent 3 display
// lines; lines already typed are kept in typedLines().
class DialogPlayer {
public:
    // Loads a block (lines already flowed). Resets the typewriter.
    void startBlock(const TextBlock& block);
    bool blockLoaded() const { return !lines_.empty(); }
    // One typewriter step: types the next glyph. Returns false when
    // there is nothing left to type in this block (block complete).
    // If the next glyph is behind a pause (0xFFFD), this call does
    // nothing and returns false until keyAdvance() clears the pause.
    bool typeStep();
    // Return/Space: if paused at an 0xFFFD, resume typing; if the
    // block is complete, returns true (caller advances to the next
    // block); if typing is in progress, instantly completes the rest
    // of the block (all remaining glyphs typed at once).
    // Returns true when the block is complete AND the key should
    // advance past it; false otherwise.
    bool keyAdvance();
    bool paused() const { return paused_; }
    bool complete() const;
    // Visible lines: the most recent 3 display lines, each as the
    // glyphs typed so far on that line (a partially typed line shows
    // only its typed prefix).
    struct VisibleLine {
        std::vector<std::uint16_t> glyphs;
        bool isFirstLine = false;  // the block's first line (x0 15/95)
        // Draw at the margin (firstLineX0) instead of the continuation
        // indent (contLineX0). True for the first line, for a line
        // overlong by merging (see flowBlockLines), and for the line
        // after an overlong line (T3: e1 s0 b2's lines all start at
        // the margin once its merged 13-glyph line shifts there).
        bool useMargin = false;
    };
    std::vector<VisibleLine> visibleLines() const;
    // True when more text follows in this block (the "more" triangle
    // is shown): the block is not complete, or a later line exists.
    bool moreFollows() const;
    int typedGlyphs() const { return typed_; }
    int totalGlyphs() const { return total_; }

private:
    std::vector<TextBlock::Line> lines_;
    std::size_t lineIdx_ = 0;   // line currently being typed
    std::size_t glyphIdx_ = 0;  // glyph within the current line
    bool paused_ = false;
    int typed_ = 0;
    int total_ = 0;
};

// Renders one dialog state into a 320x200 indexed framebuffer:
// dialog box + fill + border + typed text (with shadow) + the "more"
// triangle when moreFollows(). The background (map/scene) is left
// untouched outside the box; the portrait area is filled with the
// dialog fill colour unless a portrait image was supplied via
// setPortrait() (DATO decode pending; the hook takes a decoded
// palette-indexed image and its top-left position).
class DialogRenderer {
public:
    DialogRenderer(const FontTable& font, DialogSide side);
    void setPaletteIndices(std::uint8_t text, std::uint8_t shadow,
                           std::uint8_t fill, std::uint8_t borderLight,
                           std::uint8_t borderDark, std::uint8_t more);
    void setPortrait(const Image* portrait, int x, int y);
    // Renders the current player state into fb (only the box area is
    // written). The caller owns the framebuffer (background already
    // composed).
    void render(Framebuffer& fb, const DialogPlayer& player) const;
    const DialogGeometry& geometry() const { return geom_; }

private:
    const FontTable& font_;
    DialogGeometry geom_;
    std::uint8_t text_ = 205, shadow_ = 76, fill_ = 74, borderLight_ = 189,
                 borderDark_ = 99, more_ = 253;
    const Image* portrait_ = nullptr;
    int portraitX_ = 0, portraitY_ = 0;
};
