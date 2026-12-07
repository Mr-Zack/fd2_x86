#pragma once
// DATO.DAT portrait decoder (T3). Format verified 2026-12-03, see
// verification/opening-script/map_portraits.py and the T3 log:
//   DATO.DAT is an LLLLLL archive with 136 entries. Each entry:
//   u32 count (=16), then 3 u32 chunk offsets; chunk 0 starts at
//   entry+16 (after the 16-byte pre-header) with u16 w=80, u16 h=80
//   then a FUN_0004ec66 RLE stream. The dialogue blit always uses
//   chunk 0 (chunks 1-3 are talk/blink variants of the same portrait,
//   not drawn during dialogue -- no evidence of portrait animation).
//   Top portrait is blitted forward at VGA (232,5); bottom portrait
//   is blitted right-to-left from (87,115), i.e. horizontally
//   mirrored, spanning x8-87, y115-194.
// RLE (FUN_0004ec66, state in AH/AL, fresh per image): for each
// pixel, if AH != 0: AH--, output AL (repeat run). Else read byte B:
// if B <= 0xC0: literal palette index B, AH=0. If B >= 0xC1: run
// marker: AH = B-0xC1, read next byte V, output V (total copies of
// V = B-0xC1+1). Palette indices 193-255 only ever appear as run
// values, never as literals.

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#include "dat.h"
#include "image.h"

// Decodes a FUN_0004ec66 RLE stream (starting at the u16 w/h header)
// into an opaque Image. Returns false (with error) unless it
// produces exactly w*h pixels and consumes exactly len bytes.
bool decodeDatoChunk(const std::uint8_t* data, std::size_t len, Image& out,
                     std::string& error);

class DatoPortraits {
public:
    // Loads DATO.DAT. Returns false (with error) if the file is not
    // a valid archive or does not have 136 entries.
    bool load(const std::string& path, std::string& error);

    std::size_t count() const { return archive_.count(); }

    // Decodes chunk 0 of entry e to an 80x80 opaque Image (palette
    // indices). Returns false (with error) on a bad entry or a
    // truncated/overrunning RLE stream. Results are cached.
    bool portrait(std::size_t entry, const Image*& out, std::string& error);

    // Horizontally flipped copy of portrait(entry), for the bottom
    // dialogue box (the original blits it right-to-left). Cached.
    bool portraitFlipped(std::size_t entry, const Image*& out,
                         std::string& error);

private:
    DatArchive archive_;
    std::vector<Image> cache_;
    std::vector<Image> cacheFlipped_;
    std::vector<bool> have_;
    std::vector<bool> haveFlipped_;
};
