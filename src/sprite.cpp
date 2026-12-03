#include "sprite.h"

#include <algorithm>
#include <cstdio>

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

}  // namespace

bool IconSet::load(const std::string& path, std::string& error) {
    std::FILE* f = std::fopen(path.c_str(), "rb");
    if (!f) {
        error = "cannot open " + path;
        return false;
    }
    std::fseek(f, 0, SEEK_END);
    long size = std::ftell(f);
    std::fseek(f, 0, SEEK_SET);
    if (size < 6) {
        std::fclose(f);
        error = "FDICON file too small";
        return false;
    }
    std::vector<std::uint8_t> data(static_cast<std::size_t>(size));
    if (std::fread(data.data(), 1, data.size(), f) != data.size()) {
        std::fclose(f);
        error = "cannot read " + path;
        return false;
    }
    std::fclose(f);
    int w = readU16LE(data.data());
    int h = readU16LE(data.data() + 2);
    int count = readU16LE(data.data() + 4);
    if (w != 24 || h != 24 || count <= 0) {
        error = "FDICON header is not 24x24 (w=" + std::to_string(w) +
                " h=" + std::to_string(h) +
                " count=" + std::to_string(count) + ")";
        return false;
    }
    if (data.size() < 6 + 4 * static_cast<std::size_t>(count + 1)) {
        error = "FDICON offset table overruns file";
        return false;
    }
    // Offset table has count+1 entries: the last is the file-size
    // sentinel (same convention as the DAT archives).
    std::vector<std::uint32_t> offs(static_cast<std::size_t>(count) + 1);
    for (int i = 0; i <= count; ++i)
        offs[static_cast<std::size_t>(i)] =
            readU32LE(data.data() + 6 + 4 * i);
    if (offs[0] != 6 + 4 * static_cast<std::size_t>(count + 1)) {
        error = "FDICON first icon offset mismatch";
        return false;
    }
    icons_.assign(static_cast<std::size_t>(count), Image());
    failed_ = 0;
    for (int i = 0; i < count; ++i) {
        std::uint32_t start = offs[static_cast<std::size_t>(i)];
        std::uint32_t end = offs[static_cast<std::size_t>(i) + 1];
        if (start > data.size() || end > data.size() || start > end) {
            ++failed_;
            continue;
        }
        std::string err;
        if (!decodeTokenStream(data.data() + start, end - start, 24, 24,
                               icons_[static_cast<std::size_t>(i)], err)) {
            ++failed_;
            icons_[static_cast<std::size_t>(i)] = Image();
        }
    }
    return true;
}

bool SpriteAnimator::tick(std::uint32_t dosTicks) {
    if (!started_) {
        started_ = true;
        lastAdvanceTick_ = dosTicks;
        return false;
    }
    if (dosTicks - lastAdvanceTick_ >=
        static_cast<std::uint32_t>(kTicksPerPhase)) {
        lastAdvanceTick_ = dosTicks;
        phase_ = (phase_ + 1) % kPhases;
        return true;
    }
    return false;
}

const MapUnit kMap3Units[] = {
    // x, y, iconBase, number -- S coordinates (save/logic coords).
    // South: 7 friendlies (save-decrypted, F7-IMPLEMENT-PLAN §2.1).
    // North: all 17 save enemies (F7, 2026-12-03). 13 were
    // template-confirmed at 1.0 in enemy-phase frames
    // (IMPLEMENT-PLAN §3.1); the remaining 4 cls96 soldiers
    // (12,2),(9,1),(10,2),(5,2) are drawn from the save
    // (positions authoritative) -- their sprites were not
    // template-confirmed only because they had already moved in
    // the captured frames. The cls-102 records are NOT drawn
    // (no save unit). Enemy numbers are taken as HP (see
    // battle.cpp kInitialUnits note). iconBase = cls*12+1.
    {10, 16, 1, 29},      // u0 hero, cls 0
    {9, 17, 49, 86},      // u2, cls 4
    {10, 17, 109, 51},    // u1, cls 9 (mage)
    {11, 17, 13, 52},     // u4, cls 1
    {9, 18, 361, -1},     // u3, cls 30
    {10, 18, 25, -1},     // u6, cls 2
    {11, 18, 97, -1},     // u5, cls 8
    // North, confirmed (cls 96 -> base 1153; 97 -> 1165; 93 -> 1117; 90 -> 1081)
    {8, 4, 1153, 70},     // soldier, cls 96 (save u11)
    {14, 2, 1153, 70},    // soldier, cls 96 (save u12)
    {12, 4, 1153, 70},    // soldier, cls 96 (save u13)
    {6, 4, 1153, 70},     // soldier, cls 96 (save u14)
    {7, 3, 1153, 70},     // soldier, cls 96 (save u15)
    {11, 3, 1153, 70},    // soldier, cls 96 (save u16)
    {13, 3, 1153, 70},    // soldier, cls 96 (save u17)
    {8, 2, 1153, 70},     // soldier, cls 96 (save u18)
    {9, 3, 1165, 144},    // captain, cls 97 (save u19)
    {10, 4, 1117, 36},    // mage A, cls 93 (save u20)
    {13, 5, 1117, 36},    // mage A, cls 93 (save u21)
    {9, 5, 1081, 30},     // mage B, cls 90 (save u22)
    {7, 5, 1081, 30},     // mage B, cls 90 (save u23)
    // North, in the save but sprite-unconfirmed (IMPLEMENT-PLAN §3.2):
    // the 4 remaining cls96 soldiers. Drawn from 2026-12-03 (F7):
    // the save (24 live records) is authoritative for positions;
    // their sprites were not template-confirmed only because they
    // had already moved in the captured enemy-phase frames.
    // Enemy HUD numbers are taken as HP (X3 p1 probes show 070/030
    // for soldiers/mages, equal to their HP; whether the HUD number
    // is HP or a separate field is UNVERIFIED, see
    // F7-IMPLEMENT-2026-12-03.md §5). HUD digits 3/4/7 have no
    // bitmap yet, so "144"/"036" render with blanks (known residual).
    {12, 2, 1153, 70},    // soldier, cls 96 (save u7)
    {9, 1, 1153, 70},     // soldier, cls 96 (save u8)
    {10, 2, 1153, 70},    // soldier, cls 96 (save u9)
    {5, 2, 1153, 70},     // soldier, cls 96 (save u10)
};
const std::size_t kMap3UnitCount =
    sizeof(kMap3Units) / sizeof(kMap3Units[0]);
