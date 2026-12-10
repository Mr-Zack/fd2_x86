#pragma once
// F2 rendering: image decoder, palette, framebuffer, palette cycler.
// Format (verified 2026-12-02, see analysis/F2-RENDER-ANALYSIS.md §5,
// reverse-engineered from FUN_0004e98d, arg5 == -1 opaque path):
//   entry header: u16 LE width, u16 LE height, then a token stream.
//   Per scanline, tokens until width pixels are produced:
//     ctrl byte: op = ctrl >> 6, count = (ctrl & 0x3F) + 1  (1..64)
//     op 0 (00): RLE run: count copies of the next byte.
//     op 1 (01): skip-1-copy-1, count times: dest advances 2*count,
//                count source bytes copied to every 2nd dest pixel
//                (the skipped dest pixels are NOT written).
//     op 2 (10): literal: count source bytes copied directly.
//     op 3 (11): transparent skip: dest advances count, no source bytes.
//   Decoding must consume exactly the entry length and produce exactly
//   width pixels per row; anything else is an error, not a warning.
// Palette: FDOTHER.DAT entry 8 (768 bytes, 256 x RGB 6-bit DAC);
//   RGB8 = (v << 2) | (v >> 4)  (DOSBox-X DAC expansion, 159/159 match).

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

struct Palette {
    // RGB8 values, index 0..255.
    std::uint8_t rgb[256][3] = {};
};

struct Image {
    std::uint16_t w = 0;
    std::uint16_t h = 0;
    // Decoded palette indices, w*h bytes, row-major.
    std::vector<std::uint8_t> pixels;
    // Written mask: 1 where a token actually wrote a pixel, 0 where the
    // pixel was left untouched (op 1 skipped slots, op 3 transparent
    // skips). Blitting must honour this mask so transparent sprite
    // pixels never overwrite the background.
    std::vector<std::uint8_t> written;
};

// Loads a 768-byte DAC palette entry (256 x RGB, 6-bit values).
// Returns false (with error) unless len == 768.
bool loadPalette(const std::uint8_t* data, std::size_t len, Palette& out,
                 std::string& error);

// Faithful C++ port of verification/f2-render/f2_decode.py decode_image.
// Returns false (with error) on: entry too short, bad dimensions,
// token overrun past the entry end, row width mismatch, or consumed
// bytes != entry length.
bool decodeImage(const std::uint8_t* data, std::size_t len, Image& out,
                 std::string& error);

// Decodes a bare token stream (no u16 w/h header) into an image of the
// given size. This is the same token loop as decodeImage, factored out
// so FDSHAP tile frames (F4) can reuse it: each tile frame is a token
// stream without its own header (w/h come from the tileset header).
// Same failure conditions as decodeImage, minus the header checks.
bool decodeTokenStream(const std::uint8_t* data, std::size_t len,
                       std::uint16_t w, std::uint16_t h, Image& out,
                       std::string& error);

// 320x200 8bpp linear framebuffer (equivalent to the original 0xA0000).
class Framebuffer {
public:
    static constexpr int kWidth = 320;
    static constexpr int kHeight = 200;

    Framebuffer() : pixels_(kWidth * kHeight, 0) {}

    std::uint8_t* data() { return pixels_.data(); }
    const std::uint8_t* data() const { return pixels_.data(); }
    std::uint8_t at(int x, int y) const {
        return pixels_[static_cast<std::size_t>(y) * kWidth + x];
    }
    void clear(std::uint8_t index = 0) {
        std::fill(pixels_.begin(), pixels_.end(), index);
    }
    // Blits an image at (x, y), copying only pixels whose written mask
    // is set. Pixels outside the framebuffer are clipped (not an error).
    void blit(const Image& img, int x, int y);
    // Like blit(), but additionally clipped to the given rectangle
    // (inclusive bounds). Used for map sprites (F5), which the
    // original clips to the viewport (312x192 at (4,4)) -- e.g. the
    // enemy row-17 sprites are cut off at the viewport bottom.
    void blitClipped(const Image& img, int x, int y, int cx0, int cy0,
                     int cx1, int cy1);
    // Expands the indexed framebuffer through a palette into RGB8.
    void toRgb(const Palette& pal, std::uint8_t* rgbOut) const;

private:
    std::vector<std::uint8_t> pixels_;
};

// Palette cycler (FUN_0004e31c): writes 16 DAC entries starting at
// index 0xE0 from a 32-colour source table, using a sliding window.
// Gate: only advances when (tick - storedTick) >= 2; the counter then
// increments (mod 16) and the new window is written. The source table
// is the 96 bytes at FD2.EXE file offset 0x79017 (see cycler_table.inc).
// Tick unit is NOT verified (original tick word [0x46c] location
// unconfirmed); the caller supplies a tick count and documents its
// unit. The title loop keeps the cycler OFF by default: the title
// static frame shows no cycling (title DAC 224-239 still equal
// FDOTHER entry 8), so static acceptance does not depend on it;
// enable there only with --palette-cycle. The opening battle loop
// runs it unconditionally (T17-fix, audit NC 7): the original
// advances it while the battle map is shown, and the overview
// freezes it -- verified against the original's overview water
// (counter 5) and map-view water (counters 3/5/7).
class PaletteCycler {
public:
    // tick: caller-supplied tick counter (see header note on units).
    // Returns true if the palette was modified.
    bool tick(std::uint32_t tick, Palette& pal);
    int counter() const { return counter_; }

private:
    int counter_ = 0;            // sliding-window start, 0..15
    std::uint32_t storedTick_ = 0;  // tick at last advance
    bool started_ = false;       // first call only records the tick
};
