// f9-save-test: F9 acceptance tool for the FD2.SAV reader/writer.
//   --save-info <file>
//     : decrypt, verify the checksum, print head singles, the 4 slots
//       (empty/chapter/count/u32), and every live + roster unit
//       (position, class, faction, LV, HP/MP, AP/DP/HIT/EV, equipped
//       weapon/armor, carried item count). Exit 0 if the checksum is
//       valid, 2 if it is not (info is still printed), 1 on load error.
//   --save-write <in> <out>
//     : load + recompute checksum + write. A byte-identical round-trip
//       (sha256(in) == sha256(out)) proves encrypt/decrypt symmetry.
//       Refuses to write when the input checksum is bad. Exit 0/1/2
//       as above.
//   --save-set-cursor <in> <out> <x> <y> [camX camY]
//     : load, set the head cursor (and camera/viewport; camera defaults
//       to the current camera, viewport = cursor - camera), recompute
//       the checksum, write. The written file must load in the original
//       (DOSBox-X) with the cursor at (x,y). Exit 0/1/2 as above.
// Usage: f9-save-test <command> ...
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

#include "save.h"

namespace {

void printUnit(const char* tag, std::size_t i, const SaveUnit& u) {
    int w = u.equippedWeapon();
    int a = u.equippedArmor();
    std::printf("%s u%-2zu (%2d,%2d) cls=%3d fac=%d lv=%2d hp=%3d/%-3d "
                "mp=%3d/%-3d ap=%3d dp=%3d hit=%3d ev=%2d mv=%d ex=%3d "
                "weap=%s arm=%s carried=%d\n",
                tag, i, u.x(), u.y(), u.cls(), u.faction(), u.lv(), u.hp(),
                u.maxHp(), u.mp(), u.maxMp(), u.ap(), u.dp(), u.hit(),
                u.ev(), u.mv(), u.ex(),
                w < 0 ? "-" : std::to_string(w).c_str(),
                a < 0 ? "-" : std::to_string(a).c_str(), u.carriedCount());
}

int cmdInfo(const char* path) {
    SaveFile s;
    if (!s.load(path)) {
        std::fprintf(stderr, "f9-save-test: %s\n", s.error().c_str());
        return 1;
    }
    std::printf("file: %s size=%zu\n", path, s.size());
    std::printf("checksum: stored=0x%08x computed=0x%08x %s\n",
                s.storedChecksum(), s.computedChecksum(),
                s.checksumOk() ? "OK" : "MISMATCH");
    std::printf("head: chapter=%d live=%d roster=%d field3bf3=0x%08x\n",
                s.chapter(), s.liveCount(), s.rosterCount(), s.field3bf3());
    std::printf("head: camera=(%d,%d) cursor=(%d,%d) view=(%d,%d) "
                "options=%02x %02x %02x %02x\n",
                s.cameraX(), s.cameraY(), s.cursorX(), s.cursorY(),
                s.cursorViewX(), s.cursorViewY(), s.option(0), s.option(1),
                s.option(2), s.option(3));
    for (std::size_t k = 0; k < SaveFile::kSlotCount; ++k) {
        if (s.slotEmpty(k)) {
            std::printf("slot %zu: EMPTY (chapter=0xff)\n", k + 1);
        } else {
            std::printf("slot %zu: chapter=%d count=%d field3bf3=0x%08x "
                        "options=%02x %02x %02x %02x\n",
                        k + 1, s.slotChapter(k), s.slotCount(k),
                        s.slotField3bf3(k), s.slotOption(k, 0),
                        s.slotOption(k, 1), s.slotOption(k, 2),
                        s.slotOption(k, 3));
        }
    }
    for (std::size_t i = 0; i < s.liveCount() && i < SaveFile::kMaxUnits;
         ++i) {
        SaveUnit u{s.liveUnitRaw(i)};
        printUnit("live", i, u);
    }
    for (std::size_t k = 0; k < SaveFile::kSlotCount; ++k) {
        if (s.slotEmpty(k)) continue;
        std::printf("slot %zu roster (count=%d):\n", k + 1, s.slotCount(k));
        for (std::size_t i = 0; i < s.slotCount(k) &&
                               i < SaveFile::kMaxUnits;
             ++i) {
            SaveUnit u{s.slotRosterRaw(k, i)};
            printUnit("  roster", i, u);
        }
    }
    return s.checksumOk() ? 0 : 2;
}

int cmdWrite(const char* in, const char* out) {
    SaveFile s;
    if (!s.load(in)) {
        std::fprintf(stderr, "f9-save-test: %s\n", s.error().c_str());
        return 1;
    }
    if (!s.checksumOk()) {
        std::fprintf(stderr,
                     "f9-save-test: refusing to write: input checksum "
                     "mismatch (stored=0x%08x computed=0x%08x)\n",
                     s.storedChecksum(), s.computedChecksum());
        return 2;
    }
    if (!s.save(out)) {
        std::fprintf(stderr, "f9-save-test: %s\n", s.error().c_str());
        return 1;
    }
    std::printf("wrote %s (%zu bytes, checksum 0x%08x)\n", out, s.size(),
                s.storedChecksum());
    return 0;
}

int cmdSetCursor(const char* in, const char* out, int x, int y, int camX,
                 int camY) {
    SaveFile s;
    if (!s.load(in)) {
        std::fprintf(stderr, "f9-save-test: %s\n", s.error().c_str());
        return 1;
    }
    if (!s.checksumOk()) {
        std::fprintf(stderr,
                     "f9-save-test: refusing to write: input checksum "
                     "mismatch (stored=0x%08x computed=0x%08x)\n",
                     s.storedChecksum(), s.computedChecksum());
        return 2;
    }
    s.setCursor(static_cast<std::uint8_t>(x), static_cast<std::uint8_t>(y),
                camX, camY);
    s.recomputeChecksum();
    if (!s.save(out)) {
        std::fprintf(stderr, "f9-save-test: %s\n", s.error().c_str());
        return 1;
    }
    std::printf("wrote %s cursor=(%d,%d) camera=(%d,%d) view=(%d,%d) "
                "checksum 0x%08x\n",
                out, s.cursorX(), s.cursorY(), s.cameraX(), s.cameraY(),
                s.cursorViewX(), s.cursorViewY(), s.storedChecksum());
    return 0;
}

void usage() {
    std::fprintf(stderr,
                 "usage: f9-save-test --save-info <file>\n"
                 "       f9-save-test --save-write <in> <out>\n"
                 "       f9-save-test --save-set-cursor <in> <out> <x> "
                 "<y> [camX camY]\n");
}

}  // namespace

int main(int argc, char** argv) {
    if (argc >= 3 && std::strcmp(argv[1], "--save-info") == 0)
        return cmdInfo(argv[2]);
    if (argc >= 4 && std::strcmp(argv[1], "--save-write") == 0)
        return cmdWrite(argv[2], argv[3]);
    if (argc >= 6 && std::strcmp(argv[1], "--save-set-cursor") == 0) {
        int camX = -1, camY = -1;
        if (argc >= 8) {
            camX = std::atoi(argv[6]);
            camY = std::atoi(argv[7]);
        }
        return cmdSetCursor(argv[2], argv[3], std::atoi(argv[4]),
                            std::atoi(argv[5]), camX, camY);
    }
    usage();
    return 1;
}
