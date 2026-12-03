// dat-inspect: F1 inspection tool. Prints per-DAT entry counts (and a
// short per-entry table) using the same DatArchive loader as the game,
// so its output cross-checks the independent Python verifier.
// Usage: dat-inspect <DAT path> [<DAT path> ...]
// Exit 0 iff every file loads and validates; else 1.
#include <cstdio>

#include "dat.h"

int main(int argc, char** argv) {
    if (argc < 2) {
        std::fprintf(stderr, "usage: dat-inspect <DAT path> [...]\n");
        return 1;
    }
    int rc = 0;
    for (int a = 1; a < argc; ++a) {
        DatArchive arc;
        if (!arc.load(argv[a])) {
            std::fprintf(stderr, "%s: ERROR: %s\n", argv[a],
                         arc.error().c_str());
            rc = 1;
            continue;
        }
        std::printf("== %s (%zu bytes, %zu entries)\n", argv[a],
                    arc.fileSize(), arc.count());
        for (std::size_t i = 0; i < arc.count(); ++i) {
            const std::uint8_t* p = arc.entryData(i);
            std::size_t n = arc.length(i);
            std::printf("   [%3zu] off=%8u len=%8zu head=", i, arc.offset(i), n);
            for (std::size_t k = 0; k < 8 && k < n; ++k) {
                std::printf("%02X ", p[k]);
            }
            std::printf("\n");
        }
    }
    return rc;
}
