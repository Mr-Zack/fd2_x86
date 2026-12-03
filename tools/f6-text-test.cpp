// f6-text-test: F6 acceptance tool for the FDTXT decoder + dialog
// renderer. Loads FDTXT.DAT + FDOTHER.DAT (entry 4 font table, entry 0
// palette) from the read-only original data dir and:
//   --decode E S [--map TSV]  : parse entry E sub S; print every block
//     (header, speaker, display lines) as UTF-8 using the glyph map
//     (unknown glyphs print as U+FFFD, with the index in brackets).
//   --render E S B --dump PATH [--side top|bottom] [--state N]
//     : render block B of entry E sub S into a 320x200 RGB PPM.
//     --state N: 0 = block fully typed (final state, last 3 lines);
//     N > 0 = the state after N typewriter steps (for mid-type
//     frames). The background is black (index 0); the portrait area
//     is dialog fill (DATO decode pending).
//   --check-opening [--map TSV]
//     : decode the whole opening scene (entry 33 subs 0-1, all blocks)
//     and print each block's UTF-8 text; used by the acceptance
//     script to compare against the screenshot-verified sentences.
// Usage: f6-text-test [--data-dir DIR] [--map TSV] <command> ...
//   --data-dir defaults to <project-root>/data (resolved from the
//     executable location), so it no longer depends on ~/workspace/fd2.
//   --map defaults to verification/f6-text/font/glyph-map.tsv under
//     the current working directory, else $HOME/workspace/fd2_x86/...
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <map>
#include <sstream>
#include <string>
#include <vector>

#include "dat.h"
#include "image.h"
#include "text.h"

namespace {

std::string joinPath(const std::string& dir, const std::string& file) {
    if (dir.empty()) return file;
    if (dir.back() == '/') return dir + file;
    return dir + "/" + file;
}

bool writePpm(const std::string& path, const std::uint8_t* rgb, int w,
              int h) {
    FILE* f = std::fopen(path.c_str(), "wb");
    if (!f) {
        std::fprintf(stderr, "f6-text-test: cannot open %s\n", path.c_str());
        return false;
    }
    std::fprintf(f, "P6\n%d %d\n255\n", w, h);
    std::size_t n =
        std::fwrite(rgb, 1, static_cast<std::size_t>(w) * h * 3, f);
    std::fclose(f);
    return n == static_cast<std::size_t>(w) * h * 3;
}

// --- Glyph map (index -> UTF-8 char) --------------------------------
// Loaded from verification/f6-text/font/glyph-map.tsv: lines are
// "<hex index> <char> <evidence...>". Only the first two fields are
// read. Unknown indices render as U+FFFD.
class GlyphMap {
public:
    bool load(const std::string& path, std::string& error) {
        std::ifstream in(path);
        if (!in) {
            error = "cannot open glyph map " + path;
            return false;
        }
        std::string line;
        while (std::getline(in, line)) {
            if (line.empty() || line[0] == '#') continue;
            std::istringstream ss(line);
            std::string hex, ch;
            if (!(ss >> hex >> ch)) continue;
            try {
                int idx = std::stoi(hex, nullptr, 16);
                map_[static_cast<std::uint16_t>(idx)] = ch;
            } catch (...) {
                continue;
            }
        }
        return true;
    }
    std::size_t size() const { return map_.size(); }
    bool known(std::uint16_t idx) const { return map_.count(idx) != 0; }
    // Renders one glyph index as UTF-8; unknown -> U+FFFD + [idx].
    std::string render(std::uint16_t idx, bool verbose) const {
        auto it = map_.find(idx);
        if (it != map_.end()) return it->second;
        if (verbose) {
            char buf[16];
            std::snprintf(buf, sizeof(buf), "\xEF\xBF\xBD[%04x]", idx);
            return buf;
        }
        return "\xEF\xBF\xBD";
    }
    std::string renderLine(const std::vector<std::uint16_t>& glyphs,
                           bool verbose) const {
        std::string out;
        for (std::uint16_t g : glyphs) out += render(g, verbose);
        return out;
    }

private:
    std::map<std::uint16_t, std::string> map_;
};

void usage(const char* prog) {
    std::fprintf(stderr,
                 "usage: %s [--data-dir DIR] [--map TSV]\n"
                 "       %s --decode E S\n"
                 "       %s --render E S B --dump PATH [--side top|bottom] "
                 "[--state N]\n"
                 "       %s --check-opening\n",
                 prog, prog, prog, prog);
}

}  // namespace

int main(int argc, char** argv) {
    std::string dataDir;
    {
        // Default: <project-root>/data, resolved from the executable
        // location (build-final/f6-text-test -> ../data).
        std::error_code ec;
        std::filesystem::path exe =
            std::filesystem::canonical("/proc/self/exe", ec);
        if (!ec && exe.has_parent_path()) {
            dataDir = (exe.parent_path().parent_path() / "data").string();
        } else {
            const char* home = std::getenv("HOME");
            dataDir = home ? std::string(home) + "/workspace/fd2_x86/data"
                           : "/home/hatch/workspace/fd2_x86/data";
        }
    }
    std::string mapPath;
    {
        const char* home = std::getenv("HOME");
        std::string def1 = "verification/f6-text/font/glyph-map.tsv";
        std::string def2 = home
                               ? std::string(home) +
                                     "/workspace/fd2_x86/verification/f6-text/"
                                     "font/glyph-map.tsv"
                               : "";
        if (std::filesystem::exists(def1)) {
            mapPath = def1;
        } else {
            mapPath = def2;
        }
    }
    std::string command;
    int entry = -1, sub = -1, block = -1;
    std::string dumpPath;
    std::string side = "auto";
    int state = 0;

    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a == "--help" || a == "-h") {
            usage(argv[0]);
            return 0;
        } else if (a == "--data-dir" && i + 1 < argc) {
            dataDir = argv[++i];
        } else if (a == "--map" && i + 1 < argc) {
            mapPath = argv[++i];
        } else if (a == "--decode" && i + 2 < argc) {
            command = "decode";
            entry = std::atoi(argv[++i]);
            sub = std::atoi(argv[++i]);
        } else if (a == "--render" && i + 3 < argc) {
            command = "render";
            entry = std::atoi(argv[++i]);
            sub = std::atoi(argv[++i]);
            block = std::atoi(argv[++i]);
        } else if (a == "--check-opening") {
            command = "check-opening";
        } else if (a == "--dump" && i + 1 < argc) {
            dumpPath = argv[++i];
        } else if (a == "--side" && i + 1 < argc) {
            side = argv[++i];
        } else if (a == "--state" && i + 1 < argc) {
            state = std::atoi(argv[++i]);
        } else {
            std::fprintf(stderr, "f6-text-test: unknown argument: %s\n",
                         a.c_str());
            usage(argv[0]);
            return 2;
        }
    }
    if (command.empty()) {
        usage(argv[0]);
        return 2;
    }
    if (command == "render" && dumpPath.empty()) {
        std::fprintf(stderr, "f6-text-test: --render needs --dump PATH\n");
        return 2;
    }

    // --- Load archives (read-only).
    DatArchive fdtext, fdother;
    if (!fdtext.load(joinPath(dataDir, "FDTXT.DAT"))) {
        std::fprintf(stderr, "f6-text-test: cannot load FDTXT.DAT: %s\n",
                     fdtext.error().c_str());
        return 1;
    }
    if (!fdother.load(joinPath(dataDir, "FDOTHER.DAT"))) {
        std::fprintf(stderr, "f6-text-test: cannot load FDOTHER.DAT: %s\n",
                     fdother.error().c_str());
        return 1;
    }
    FdText text;
    {
        std::string err;
        if (!text.load(fdtext, err)) {
            std::fprintf(stderr, "f6-text-test: FDTXT load failed: %s\n",
                         err.c_str());
            return 1;
        }
    }
    std::printf("f6-text-test: FDTXT: %zu entries, %zu sub-strings\n",
                text.entryCount(), text.totalSubs());
    FontTable font;
    {
        std::string err;
        if (!font.load(fdother.entryData(4), fdother.length(4), err)) {
            std::fprintf(stderr, "f6-text-test: font load failed: %s\n",
                         err.c_str());
            return 1;
        }
    }
    std::printf("f6-text-test: font table FDOTHER entry 4: %zu bytes, "
                "%d glyphs\n",
                fdother.length(4), FontTable::kGlyphCount);
    Palette palette;
    {
        std::string err;
        if (!loadPalette(fdother.entryData(0), fdother.length(0), palette,
                         err)) {
            std::fprintf(stderr, "f6-text-test: palette load failed: %s\n",
                         err.c_str());
            return 1;
        }
    }
    GlyphMap gmap;
    {
        std::string err;
        if (!gmap.load(mapPath, err)) {
            std::fprintf(stderr, "f6-text-test: glyph map failed: %s\n",
                         err.c_str());
            return 1;
        }
    }
    std::printf("f6-text-test: glyph map: %zu known indices\n",
                gmap.size());

    auto decodeOne = [&](int e, int s) {
        std::vector<TextBlock> blocks;
        std::string err;
        if (!text.parseSub(static_cast<std::size_t>(e),
                           static_cast<std::size_t>(s), blocks, err)) {
            std::fprintf(stderr, "f6-text-test: parse e%d s%d failed: %s\n",
                         e, s, err.c_str());
            return false;
        }
        std::printf("== e%d s%d: %zu blocks ==\n", e, s, blocks.size());
        for (std::size_t bi = 0; bi < blocks.size(); ++bi) {
            const TextBlock& b = blocks[bi];
            std::printf(" block %zu: header=0x%04x speaker=%u lines=%zu\n",
                        bi, b.header, b.speaker, b.lines.size());
            std::string full;
            for (std::size_t li = 0; li < b.lines.size(); ++li) {
                std::string t =
                    gmap.renderLine(b.lines[li].glyphs, false);
                std::printf("   L%zu%s: %s\n", li,
                            b.lines[li].pauseBefore ? " [pause]" : "",
                            t.c_str());
                full += t;
            }
            std::printf("   FULL: %s\n", full.c_str());
        }
        return true;
    };

    if (command == "decode") {
        return decodeOne(entry, sub) ? 0 : 1;
    }
    if (command == "check-opening") {
        bool ok = true;
        for (int s = 0; s < 2; ++s) ok = decodeOne(33, s) && ok;
        return ok ? 0 : 1;
    }

    // --- render ---
    std::vector<TextBlock> blocks;
    {
        std::string err;
        if (!text.parseSub(static_cast<std::size_t>(entry),
                           static_cast<std::size_t>(sub), blocks, err)) {
            std::fprintf(stderr, "f6-text-test: parse failed: %s\n",
                         err.c_str());
            return 1;
        }
    }
    if (block < 0 || static_cast<std::size_t>(block) >= blocks.size()) {
        std::fprintf(stderr, "f6-text-test: no block %d in e%d s%d\n", block,
                     entry, sub);
        return 1;
    }
    const TextBlock& blk = blocks[static_cast<std::size_t>(block)];
    DialogSide dside;
    if (side == "top") {
        dside = DialogSide::Top;
    } else if (side == "bottom") {
        dside = DialogSide::Bottom;
    } else if (side == "auto") {
        // Hero (0xFFEE header) speaks from the bottom box; everyone
        // else from the top box (verified on the opening scene).
        dside = (blk.header == 0xFFEE) ? DialogSide::Bottom
                                       : DialogSide::Top;
    } else {
        std::fprintf(stderr, "f6-text-test: --side must be top|bottom|auto\n");
        return 2;
    }
    DialogPlayer player;
    player.startBlock(blk);
    if (state == 0) {
        // Fully typed (final state): type everything, honouring
        // pauses by clearing them as the original would on Return.
        // (typeStep returns false when it hits a pause, so do not
        // break on that -- clear the pause and keep going.)
        while (!player.complete()) {
            if (player.paused()) {
                player.keyAdvance();
                continue;
            }
            if (!player.typeStep() && !player.paused()) break;
        }
    } else {
        for (int i = 0; i < state; ++i) {
            if (player.paused()) player.keyAdvance();
            if (!player.typeStep() && !player.paused()) break;
        }
    }
    Framebuffer fb;
    fb.clear(0);
    DialogRenderer renderer(font, dside);
    renderer.setPaletteIndices(205, 76, 74, 189, 99, 253);
    renderer.render(fb, player);
    std::vector<std::uint8_t> rgb(
        static_cast<std::size_t>(Framebuffer::kWidth) *
        Framebuffer::kHeight * 3);
    fb.toRgb(palette, rgb.data());
    if (!writePpm(dumpPath, rgb.data(), Framebuffer::kWidth,
                  Framebuffer::kHeight))
        return 1;
    std::printf("f6-text-test: rendered e%d s%d block %d (%s box, "
                "state=%d, typed=%d/%d glyphs) to %s\n",
                entry, sub, block,
                dside == DialogSide::Top ? "top" : "bottom", state,
                player.typedGlyphs(), player.totalGlyphs(),
                dumpPath.c_str());
    return 0;
}
