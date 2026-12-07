// DATO.DAT portrait decoder (T3). See dato.h for the format.
#include "dato.h"

#include <cstdio>

namespace {

// Reads a little-endian u16 / u32.
std::uint16_t readU16(const std::uint8_t* p) {
    return static_cast<std::uint16_t>(p[0] |
                                      (static_cast<std::uint16_t>(p[1]) << 8));
}
std::uint32_t readU32(const std::uint8_t* p) {
    return static_cast<std::uint32_t>(p[0]) |
           (static_cast<std::uint32_t>(p[1]) << 8) |
           (static_cast<std::uint32_t>(p[2]) << 16) |
           (static_cast<std::uint32_t>(p[3]) << 24);
}

}  // namespace

bool decodeDatoChunk(const std::uint8_t* data, std::size_t len, Image& out,
                     std::string& error) {
    if (len < 4) {
        error = "DATO chunk too short for a w/h header";
        return false;
    }
    std::uint16_t w = readU16(data);
    std::uint16_t h = readU16(data + 2);
    if (w == 0 || h == 0 || static_cast<std::size_t>(w) * h > 65536) {
        char buf[128];
        std::snprintf(buf, sizeof(buf), "DATO chunk bad dimensions %ux%u",
                      w, h);
        error = buf;
        return false;
    }
    std::size_t total = static_cast<std::size_t>(w) * h;
    std::size_t src = 4;
    std::uint8_t ah = 0;  // remaining run copies after the current pixel
    std::uint8_t al = 0;  // current run value (or last literal)
    std::vector<std::uint8_t> px(total);
    for (std::size_t i = 0; i < total; ++i) {
        if (ah != 0) {
            --ah;
        } else {
            if (src >= len) {
                error = "DATO RLE stream truncated";
                return false;
            }
            al = data[src++];
            if (al > 0xC0) {
                ah = static_cast<std::uint8_t>(al - 0xC1);
                if (src >= len) {
                    error = "DATO RLE run value missing";
                    return false;
                }
                al = data[src++];
            } else {
                ah = 0;
            }
        }
        px[i] = al;
    }
    if (src != len) {
        char buf[160];
        std::snprintf(buf, sizeof(buf),
                      "DATO RLE consumed %zu of %zu bytes", src, len);
        error = buf;
        return false;
    }
    out.w = w;
    out.h = h;
    out.pixels = std::move(px);
    out.written.assign(total, 1);  // portraits are opaque
    return true;
}

bool DatoPortraits::load(const std::string& path, std::string& error) {
    if (!archive_.load(path)) {
        error = archive_.error();
        return false;
    }
    if (archive_.count() != 136) {
        char buf[128];
        std::snprintf(buf, sizeof(buf),
                      "DATO.DAT: expected 136 entries, got %zu",
                      archive_.count());
        error = buf;
        return false;
    }
    cache_.assign(136, Image());
    cacheFlipped_.assign(136, Image());
    have_.assign(136, false);
    haveFlipped_.assign(136, false);
    return true;
}

bool DatoPortraits::portrait(std::size_t entry, const Image*& out,
                             std::string& error) {
    if (entry >= archive_.count()) {
        char buf[128];
        std::snprintf(buf, sizeof(buf), "DATO entry %zu out of range",
                      entry);
        error = buf;
        return false;
    }
    if (have_[entry]) {
        out = &cache_[entry];
        return true;
    }
    const std::uint8_t* e = archive_.entryData(entry);
    std::size_t elen = archive_.length(entry);
    if (elen < 16) {
        error = "DATO entry too short for its header";
        return false;
    }
    std::uint32_t count = readU32(e);
    std::uint32_t off1 = readU32(e + 4);
    std::uint32_t off2 = readU32(e + 8);
    std::uint32_t off3 = readU32(e + 12);
    if (count != 16 || off1 <= 16 || off1 > off2 || off2 > off3 ||
        off3 > elen) {
        char buf[192];
        std::snprintf(buf, sizeof(buf),
                      "DATO entry %zu bad chunk table (count=%u "
                      "off=%u,%u,%u len=%zu)",
                      entry, count, off1, off2, off3, elen);
        error = buf;
        return false;
    }
    // Chunk 0: [entry+16, entry+off1), w/h header then the RLE stream.
    Image img;
    if (!decodeDatoChunk(e + 16, off1 - 16, img, error)) {
        char buf[256];
        std::snprintf(buf, sizeof(buf), "DATO entry %zu chunk 0: %s",
                      entry, error.c_str());
        error = buf;
        return false;
    }
    if (img.w != 80 || img.h != 80) {
        char buf[128];
        std::snprintf(buf, sizeof(buf),
                      "DATO entry %zu chunk 0 is %ux%u, expected 80x80",
                      entry, img.w, img.h);
        error = buf;
        return false;
    }
    cache_[entry] = std::move(img);
    have_[entry] = true;
    out = &cache_[entry];
    return true;
}

bool DatoPortraits::portraitFlipped(std::size_t entry, const Image*& out,
                                    std::string& error) {
    if (haveFlipped_[entry]) {
        out = &cacheFlipped_[entry];
        return true;
    }
    const Image* src = nullptr;
    if (!portrait(entry, src, error)) return false;
    Image flipped;
    flipped.w = src->w;
    flipped.h = src->h;
    flipped.pixels.resize(src->pixels.size());
    flipped.written.assign(src->pixels.size(), 1);
    for (int y = 0; y < src->h; ++y) {
        for (int x = 0; x < src->w; ++x) {
            flipped.pixels[static_cast<std::size_t>(y) * src->w + x] =
                src->pixels[static_cast<std::size_t>(y) * src->w +
                            (src->w - 1 - x)];
        }
    }
    cacheFlipped_[entry] = std::move(flipped);
    haveFlipped_[entry] = true;
    out = &cacheFlipped_[entry];
    return true;
}
