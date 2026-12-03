#include "image.h"

#include <algorithm>

#include "cycler_table.inc"

namespace {
std::uint16_t readU16LE(const std::uint8_t* p) {
    return static_cast<std::uint16_t>(p[0] |
                                      (static_cast<std::uint16_t>(p[1]) << 8));
}

std::uint8_t dacToRgb8(std::uint8_t v) {
    return static_cast<std::uint8_t>((v << 2) | (v >> 4));
}
}  // namespace

bool loadPalette(const std::uint8_t* data, std::size_t len, Palette& out,
                 std::string& error) {
    if (len != 768) {
        error = "palette entry length is " + std::to_string(len) +
                ", expected 768";
        return false;
    }
    for (int i = 0; i < 256; ++i) {
        for (int c = 0; c < 3; ++c) {
            out.rgb[i][c] = dacToRgb8(data[i * 3 + c]);
        }
    }
    return true;
}

bool decodeTokenStream(const std::uint8_t* data, std::size_t len,
                       std::uint16_t w, std::uint16_t h, Image& out,
                       std::string& error) {
    if (w == 0 || h == 0) {
        error = "token stream has zero width or height";
        return false;
    }
    if (static_cast<std::size_t>(w) * h > 1024u * 1024u) {
        error = "token stream dimensions unreasonably large";
        return false;
    }
    out.w = w;
    out.h = h;
    out.pixels.assign(static_cast<std::size_t>(w) * h, 0);
    out.written.assign(static_cast<std::size_t>(w) * h, 0);

    std::size_t src = 0;  // consumed source bytes
    std::size_t pos = 0;  // written dest pixels
    for (int y = 0; y < h; ++y) {
        int bx = w;  // pixels remaining in this row
        while (bx > 0) {
            if (src >= len) {
                error = "token stream ran out at row " + std::to_string(y);
                return false;
            }
            std::uint8_t ctrl = data[src++];
            int cnt = (ctrl & 0x3F) + 1;
            int op = ctrl >> 6;
            if (op == 0) {
                // RLE run: count copies of the next byte.
                if (src >= len) {
                    error = "RLE run missing value byte at row " +
                            std::to_string(y);
                    return false;
                }
                if (cnt > bx) {
                    error = "RLE run overruns row " + std::to_string(y);
                    return false;
                }
                std::uint8_t v = data[src++];
                std::fill(out.pixels.begin() + static_cast<long>(pos),
                          out.pixels.begin() + static_cast<long>(pos + cnt),
                          v);
                std::fill(out.written.begin() + static_cast<long>(pos),
                          out.written.begin() + static_cast<long>(pos + cnt),
                          1);
                pos += static_cast<std::size_t>(cnt);
                bx -= cnt;
            } else if (op == 1) {
                // Skip-1-copy-1, cnt times: dest advances 2*cnt.
                if (2 * cnt > bx) {
                    error = "skip-1-copy-1 overruns row " +
                            std::to_string(y);
                    return false;
                }
                if (src + static_cast<std::size_t>(cnt) > len) {
                    error = "skip-1-copy-1 missing source bytes at row " +
                            std::to_string(y);
                    return false;
                }
                for (int i = 0; i < cnt; ++i) {
                    pos += 1;  // skipped pixel: NOT written, stays 0
                    out.pixels[pos] = data[src++];
                    out.written[pos] = 1;
                    pos += 1;
                }
                bx -= 2 * cnt;
            } else if (op == 2) {
                // Literal copy.
                if (cnt > bx) {
                    error = "literal copy overruns row " +
                            std::to_string(y);
                    return false;
                }
                if (src + static_cast<std::size_t>(cnt) > len) {
                    error = "literal copy missing source bytes at row " +
                            std::to_string(y);
                    return false;
                }
                for (int i = 0; i < cnt; ++i) {
                    out.pixels[pos] = data[src++];
                    out.written[pos] = 1;
                    ++pos;
                }
                bx -= cnt;
            } else {
                // Transparent skip: dest advances count, no source bytes.
                if (cnt > bx) {
                    error = "transparent skip overruns row " +
                            std::to_string(y);
                    return false;
                }
                pos += static_cast<std::size_t>(cnt);
                bx -= cnt;
            }
        }
        if (pos != static_cast<std::size_t>(y + 1) * w) {
            error = "row " + std::to_string(y) + " width mismatch";
            return false;
        }
    }
    if (src != len) {
        error = "consumed " + std::to_string(src) + " of " +
                std::to_string(len) + " bytes";
        return false;
    }
    return true;
}

bool decodeImage(const std::uint8_t* data, std::size_t len, Image& out,
                 std::string& error) {
    if (len < 4) {
        error = "image entry too short (< 4 bytes header)";
        return false;
    }
    std::uint16_t w = readU16LE(data);
    std::uint16_t h = readU16LE(data + 2);
    if (w == 0 || h == 0) {
        error = "image has zero width or height";
        return false;
    }
    // Guard against absurd dimensions overflowing the pixel buffer.
    if (static_cast<std::size_t>(w) * h > 1024u * 1024u) {
        error = "image dimensions unreasonably large";
        return false;
    }
    return decodeTokenStream(data + 4, len - 4, w, h, out, error);
}

void Framebuffer::blit(const Image& img, int x, int y) {
    for (int sy = 0; sy < img.h; ++sy) {
        int dy = y + sy;
        if (dy < 0 || dy >= kHeight) continue;
        for (int sx = 0; sx < img.w; ++sx) {
            int dx = x + sx;
            if (dx < 0 || dx >= kWidth) continue;
            std::size_t s = static_cast<std::size_t>(sy) * img.w + sx;
            if (!img.written[s]) continue;
            pixels_[static_cast<std::size_t>(dy) * kWidth + dx] =
                img.pixels[s];
        }
    }
}

void Framebuffer::blitClipped(const Image& img, int x, int y, int cx0,
                              int cy0, int cx1, int cy1) {
    for (int sy = 0; sy < img.h; ++sy) {
        int dy = y + sy;
        if (dy < cy0 || dy > cy1 || dy < 0 || dy >= kHeight) continue;
        for (int sx = 0; sx < img.w; ++sx) {
            int dx = x + sx;
            if (dx < cx0 || dx > cx1 || dx < 0 || dx >= kWidth) continue;
            std::size_t s = static_cast<std::size_t>(sy) * img.w + sx;
            if (!img.written[s]) continue;
            pixels_[static_cast<std::size_t>(dy) * kWidth + dx] =
                img.pixels[s];
        }
    }
}

void Framebuffer::toRgb(const Palette& pal, std::uint8_t* rgbOut) const {
    for (std::size_t i = 0; i < pixels_.size(); ++i) {
        const std::uint8_t* c = pal.rgb[pixels_[i]];
        rgbOut[i * 3 + 0] = c[0];
        rgbOut[i * 3 + 1] = c[1];
        rgbOut[i * 3 + 2] = c[2];
    }
}

bool PaletteCycler::tick(std::uint32_t tick, Palette& pal) {
    if (!started_) {
        // First call: record the tick, do not advance (matches the
        // original's stored-tick initialisation; no window is written
        // until the gate first opens).
        storedTick_ = tick;
        started_ = true;
        return false;
    }
    if (tick - storedTick_ < 2) return false;
    counter_ = (counter_ + 1) % 16;
    storedTick_ = tick;
    for (int i = 0; i < 16; ++i) {
        int srcIdx = (counter_ + i) % 32;
        for (int c = 0; c < 3; ++c) {
            pal.rgb[0xE0 + i][c] =
                dacToRgb8(kPaletteCycleTable[srcIdx * 3 + c]);
        }
    }
    return true;
}
