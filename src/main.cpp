// FD2 native port (F2 rendering + F3 title menu). Renders the title screen:
//   FDOTHER.DAT entry 8 palette + TITLE data (FDOTHER entry 7, a nested
//   whole TITLE.DAT file, preferred; TITLE.DAT on disk cross-checked,
//   byte-identical) decoded with the FUN_0004e98d token-stream decoder,
//   plus the F3 title menu state machine and SDL keyboard input.
//
// Menu behaviour (verified against the original 2026-12-02, see
// verification/f3-title/F3-ANALYSIS.md):
//   3 items: START / LOAD / CONTINUE, initial selection START.
//   Down: selection = (selection+1)%3; Up: (selection+2)%3 (wraps both ways).
//   Return/Space: confirm the selection. Escape, letters, Left/Right: no-op.
//   Original key codes (scan codes): Up 0x48, Down 0x50, Left 0x4B,
//   Right 0x4D, Enter 0x1C, Space 0x39, Esc 0x01.
//   Original input path (located, same report): BDA keyboard poll
//   (kbhit FUN_00010620) + INT 16h AH=0x10 read via the int N trampoline
//   (0x4698a); SDL input here is the observable equivalent.
//   F3 scope ends at the menu transition: on confirm the port prints the
//   chosen action ("menu action: START/LOAD/CONTINUE") and leaves the
//   title loop. START (new game) flows on into the opening walk
//   (hero walks up 76 px, ~1.02 s, then idles until the dialogue
//   starts at ~7.8 s -- see playOpeningWalk()), then the opening
//   dialogue (FDTXT entry 33 sub 0, 6 blocks) in the same window,
//   then into the map-3 live window (see playOpeningDialogue() /
//   runMapMode()).
//   LOAD and CONTINUE are still NOT wired and exit after printing.
//   The walk plays over the map-3 scene: the red-carpet hall
//   background itself is UNLOCATED (F4-ANALYSIS §5), so the hall
//   cannot be reproduced; displacement, speed and timing follow
//   the measured Run D2 values (F5-ACCEPTANCE §4.5).
//
// Usage:
//   fd2x86 [--data-dir DIR] [--load-selected] [--menu-state N]
//          [--menu-sequence Down,Down,Return] [--dump-steps DIR]
//          [--dump-frame PATH]
//          [--no-window] [--palette-cycle] [--title-source fdother|title]
//          [--quit-after-ms N] [--help]
//   --data-dir defaults to <project-root>/data (the copy of the
//     original data, resolved from the executable location), so the
//     port no longer depends on ~/workspace/fd2.
//   --menu-state N (0=START, 1=LOAD, 2=CONTINUE) sets the initial
//     selection; --load-selected is kept as an alias for --menu-state 1.
//   --menu-sequence applies scripted keys (Down, Up, Return, Enter,
//     Space, Escape, Left, Right, or any other key name = no-op) through
//     the same handlers as live SDL input, in order. With --dump-steps
//     DIR it writes step-00.ppm (initial frame) then one PPM per key.
//     A confirm key ends the sequence: the action is printed and the
//     program exits 0 (no window is opened in that case).
//   --dump-frame writes the 320x200 RGB frame as a binary PPM (P6).
//   --no-window loads/decodes/composes without opening a window
//   (headless smoke test; still honours --dump-frame/--menu-sequence).
//   --palette-cycle enables the FUN_0004e31c 0xE0-0xEF palette cycler
//   (off by default: the title static frame shows no cycling).
//   Window is 640x400 (2x integer scale) with vsync present.
#include <SDL.h>

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <functional>
#include <memory>
#include <string>
#include <vector>

#include "audio.h"
#include "battle.h"
#include "dat.h"
#include "image.h"
#include "map.h"
#include "sprite.h"
#include "text.h"

namespace {

void usage(const char* prog) {
    std::fprintf(stderr,
                 "usage: %s [--data-dir DIR] [--load-selected] "
                 "[--menu-state N] [--menu-sequence KEYS] [--dump-steps DIR] "
                 "[--dump-frame PATH] [--no-window] [--palette-cycle] "
                 "[--title-source fdother|title] [--quit-after-ms N]\n"
                 "       %s --map N [--cursor X Y] [--camera OX OY] "
                 "[--move-sequence KEYS] [--dump-steps DIR] [--dump-frame PATH] "
                 "[--no-window] [--quit-after-ms N] "
                 "[--sprites] [--sprite-phase P] [--animate]\n"
                 "       %s --map 3 --sprites --battle "
                 "[--battle-sequence KEYS] [--dump-steps DIR] [--dump-frame PATH] "
                 "[--no-window] [--battle-scenario x3-turn3] "
                 "[--battle-rng-seed N] [--battle-print-units]\n"
                 "         F7 battle mode: the map-3 battle state machine "
                 "(menu A/B, confirms, war report, march, phase banners, "
                 "p1/p2/target-select combat). --battle-sequence applies "
                 "scripted keys through the battle state machine "
                 "(Up/Down/Left/Right/Return/Enter/Space/Escape), one "
                 "dumped step per key. --battle-scenario x3-turn3 loads "
                 "the observed X3 turn-3 state (acceptance harness). "
                 "--battle-rng-seed N seeds the combat RNG (default 1).\n"
                 "       %s --music N [--music-loop] [--quit-after-ms N]\n"
                 "         F8 audio test: play FDMUS entry N (once, or "
                 "looped with --music-loop).\n"
                 "       %s --sfx N [--quit-after-ms N]\n"
                 "         F8 audio test: play FDOTHER entry-31 sample N "
                 "once.\n"
                 "       %s --no-audio\n"
                 "         F8: disable all audio (title/map music off).\n",
                 prog, prog, prog, prog, prog, prog);
}

std::string joinPath(const std::string& dir, const std::string& file) {
    if (dir.empty()) return file;
    if (dir.back() == '/') return dir + file;
    return dir + "/" + file;
}

bool loadArchive(const std::string& path, DatArchive& arc) {
    if (!arc.load(path)) {
        std::fprintf(stderr, "fd2x86: cannot load %s: %s\n", path.c_str(),
                     arc.error().c_str());
        return false;
    }
    return true;
}

bool decodeEntry(const DatArchive& arc, std::size_t idx, Image& img,
                 const char* what) {
    std::string err;
    if (!decodeImage(arc.entryData(idx), arc.length(idx), img, err)) {
        std::fprintf(stderr, "fd2x86: decode %s entry %zu failed: %s\n",
                     what, idx, err.c_str());
        return false;
    }
    std::printf("fd2x86: decoded %s entry %zu: %ux%u, %zu bytes\n", what,
                idx, img.w, img.h, arc.length(idx));
    return true;
}

bool writePpm(const std::string& path, const std::uint8_t* rgb, int w,
              int h) {
    FILE* f = std::fopen(path.c_str(), "wb");
    if (!f) {
        std::fprintf(stderr, "fd2x86: cannot open %s for writing\n",
                     path.c_str());
        return false;
    }
    std::fprintf(f, "P6\n%d %d\n255\n", w, h);
    std::size_t n = std::fwrite(rgb, 1, static_cast<std::size_t>(w) * h * 3, f);
    std::fclose(f);
    if (n != static_cast<std::size_t>(w) * h * 3) {
        std::fprintf(stderr, "fd2x86: short write to %s\n", path.c_str());
        return false;
    }
    return true;
}

// F8 audio: map index -> FDMUS entry (table at obj2+0x1e63 in FD2.EXE,
// read by main via FUN_00025e4f play_music(*(byte*)(table + map), 0)).
// Mostly 19; maps 4/8/14/19/21/24 = 3; maps 9/16/22/26 = 4;
// maps 29 = 8; maps 30/31 = 12; map 32 = 1.
const int kMapMusic[33] = {19, 19, 19, 19, 3, 19, 19, 19, 3, 4, 19, 19,
                           19, 19, 3,  19, 4, 19, 19, 3, 19, 3,  4,  19,
                           3,  19, 4,  19, 19, 8, 12, 12, 1};
// Title music: FDMUS entry 18 (0x12), play_music(0x12, 0) in main
// (FUN_00025bf4), loop forever.
const int kTitleMusicId = 18;

// --- F3 title menu state machine -------------------------------------
// Items: 0=START, 1=LOAD, 2=CONTINUE. Verified cyclic behaviour:
// Down = (sel+1)%3, Up = (sel+2)%3; Enter/Space confirms; everything
// else (Escape, letters, Left/Right) is a no-op.
enum class MenuAction { None, Start, Load, Continue };

const char* menuItemName(int selected) {
    switch (selected) {
        case 0: return "START";
        case 1: return "LOAD";
        default: return "CONTINUE";
    }
}

const char* menuActionName(MenuAction a) {
    switch (a) {
        case MenuAction::Start: return "START";
        case MenuAction::Load: return "LOAD";
        case MenuAction::Continue: return "CONTINUE";
        default: return "none";
    }
}

struct TitleMenu {
    int selected = 0;  // 0=START, 1=LOAD, 2=CONTINUE
    void down() { selected = (selected + 1) % 3; }
    void up() { selected = (selected + 2) % 3; }
    // Confirm: returns the chosen action (the live title loop ends
    // here; START flows into the opening dialogue + map 3, while
    // LOAD/CONTINUE still exit after printing).
    MenuAction confirm() const {
        switch (selected) {
            case 0: return MenuAction::Start;
            case 1: return MenuAction::Load;
            default: return MenuAction::Continue;
        }
    }
};

// Applies one named key through the menu. Returns the action if the key
// confirms, MenuAction::None otherwise (including no-op keys).
MenuAction applyMenuKey(TitleMenu& menu, const std::string& key) {
    if (key == "Down") {
        menu.down();
    } else if (key == "Up") {
        menu.up();
    } else if (key == "Return" || key == "Enter" || key == "Space") {
        return menu.confirm();
    }
    // Escape, Left, Right, letters, anything else: no-op (original).
    return MenuAction::None;
}

std::vector<std::string> splitKeys(const std::string& spec) {
    std::vector<std::string> out;
    std::size_t start = 0;
    while (start <= spec.size()) {
        std::size_t comma = spec.find(',', start);
        if (comma == std::string::npos) comma = spec.size();
        std::string tok = spec.substr(start, comma - start);
        // trim spaces
        std::size_t b = tok.find_first_not_of(" \t");
        std::size_t e = tok.find_last_not_of(" \t");
        if (b != std::string::npos) out.push_back(tok.substr(b, e - b + 1));
        start = comma + 1;
    }
    return out;
}

// Sprite indices in the title archive: odd = unselected (blue),
// even = selected (warm). START=e1/e2, LOAD=e3/e4, CONTINUE=e5/e6.
// Table holds 0-based indices into the decoded sprites[] array
// (sprites[0] = entry 1, ..., sprites[5] = entry 6).
constexpr std::size_t kMenuSpriteIdx[3][2] = {{0, 1}, {2, 3}, {4, 5}};
constexpr int kMenuSpritePos[3][2] = {{129, 164}, {129, 173}, {129, 182}};

// Composes the 320x200 indexed title frame for the given selection.
void composeTitleFrame(Framebuffer& fb, const Image& background,
                       const Image sprites[6], int selected) {
    fb.clear(0);
    fb.blit(background, 0, 0);
    for (int i = 0; i < 3; ++i) {
        std::size_t idx = kMenuSpriteIdx[i][i == selected ? 1 : 0];
        fb.blit(sprites[idx], kMenuSpritePos[i][0], kMenuSpritePos[i][1]);
    }
}

}  // namespace

// --- Opening dialogue (title START -> new game) -----------------
// Plays FDTXT entry 33 sub 0 (6 blocks, 19 lines) in the live title
// window, over the map-3 scene (CONTINUE load state, sprites, static
// phase 0), with the existing DialogPlayer typewriter: one glyph per
// 45 ms; Return/Space completes the current block instantly, or
// advances when the block is already complete; 0xFFFD pauses resume
// on Return/Space. The hero's opening walk is NOT reproduced here.
// Returns 0 = played through, 1 = data load error (message printed),
// 2 = user closed the window mid-dialogue.
// Cutscene hero pose: screen position (icon top-left in the 320x200
// frame) + fixed FDICON index. The opening walk hands its end pose
// to the opening dialogue, so the hero stays where the walk left
// him (top of the scene, back-facing icon 8) instead of teleporting
// back to his map tile when the dialogue starts -- the original
// also freezes the hero on icon 8 at dialogue start
// (F5-ACCEPTANCE §4.5).
struct HeroPose {
    int x = 0, y = 0;  // icon top-left, 320x200 frame coordinates
    int icon = 8;      // FDICON index
};

// START opening walk (verified 2026-12-02, F5-ACCEPTANCE §4.5,
// Run D2 burst): after START the hero walks up the red-carpet hall,
// y=98 -> 22 (76 px) in t=0 -> 1.02 s, 4 px per DOS tick
// (72.8 px/s), back-facing icons 6/7/8 cycling; then idles at the
// top, back-facing [7,6,7,8] at 5 ticks/phase, until the dialogue
// starts at ~t=7.8 s with the hero frozen on icon 8.
//
// The hall background itself is UNLOCATED (F4-ANALYSIS §5: it is in
// no FDFIELD map), so the walk plays on the map-3 scene, the hero
// starting at his map-3 tile position and walking up exactly 76 px.
// Displacement, speed and timing match the measured values; the
// absolute start Y differs because the scene differs.
// Between the end of the walk (1.02 s) and the dialogue (7.8 s)
// the original shows no other confirmed event (shot 92 is a
// transition tear frame), so the hero idles at the top until the
// 7.8 s mark: time-aligned, intermediate events UNCONFIRMED.
// Return/Space/Escape skip the walk (and the idle wait) straight
// to the dialogue, hero already at the top on icon 8.
// Returns 0 on completion/skip (poseOut filled), 1 on data load
// error, 2 if the window was closed.
int playOpeningWalk(const std::string& dataDir,
                    const DatArchive& fdother, SDL_Renderer* renderer,
                    SDL_Texture* texture, Framebuffer& fb,
                    Palette& palette,
                    const std::function<void()>& uploadTexture,
                    HeroPose& poseOut) {
    // Walk timing, all in DOS ticks (18.2 Hz; SDL ticks / 55).
    // 19 steps x 4 px = 76 px in 19/18.2 s = 1.044 s (measured
    // 1.02 s, within burst sampling error); dialogue at 7.8 s
    // = 142 ticks (7.8 x 18.2 = 141.96).
    constexpr int kWalkPxPerTick = 4;
    constexpr int kWalkSteps = 19;       // 19 x 4 px = 76 px
    constexpr int kDialogueAtTicks = 142;  // ~7.8 s after START
    // Walk icons cycle 6 -> 7 -> 8 per step (assumption: the record
    // only says the triplet cycles, not the per-step phase; the
    // first step shows icon 6).
    constexpr int kWalkIcons[3] = {6, 7, 8};
    constexpr int kIdleBase = 7;  // idle [7,6,7,8] via SpriteAnimator

    // Dialogue backdrop setup, shared with playOpeningDialogue:
    // map palette (FDOTHER entry 0), map 3, cursor (10,15),
    // camera (96,240), all 7 units. Cursor + HUD are hidden for
    // the cutscene (the original hall scene has neither).
    {
        std::string err;
        if (!loadPalette(fdother.entryData(0), fdother.length(0), palette,
                         err)) {
            std::fprintf(stderr, "fd2x86: map palette load failed: %s\n",
                         err.c_str());
            return 1;
        }
    }
    DatArchive field, shap;
    if (!loadArchive(joinPath(dataDir, "FDFIELD.DAT"), field)) return 1;
    if (!loadArchive(joinPath(dataDir, "FDSHAP.DAT"), shap)) return 1;
    FieldMap fmap;
    {
        std::string err;
        if (!fmap.load(field, 9, err)) {
            std::fprintf(stderr, "fd2x86: map load failed: %s\n",
                         err.c_str());
            return 1;
        }
    }
    Tileset tiles;
    {
        std::string err;
        if (!tiles.load(shap, 6, err)) {
            std::fprintf(stderr, "fd2x86: tileset load failed: %s\n",
                         err.c_str());
            return 1;
        }
    }
    MapView view(fmap, tiles, 6);
    view.setCursor(10, 15);
    view.setCamera(96, 240);
    view.setCursorVisible(false);
    view.setHudVisible(false);
    IconSet icons;
    {
        std::string err;
        if (!icons.load(joinPath(dataDir, "FDICON.B24"), err)) {
            std::fprintf(stderr, "fd2x86: FDICON load failed: %s\n",
                         err.c_str());
            return 1;
        }
    }
    view.setSprites(&icons, kMap3Units, kMap3UnitCount);

    // Hero start: his map-3 tile position, icon top-left in frame
    // coordinates (same anchor as MapView's sprite draw).
    const MapUnit& hero = kMap3Units[0];  // (10,15), base 1
    const int startX = MapView::kOriginX + hero.x * MapView::kTilePx -
                       view.cameraX();
    const int startY = MapView::kOriginY +
                       (hero.y - 1) * MapView::kTilePx - view.cameraY() +
                       18;
    const int topY = startY - kWalkSteps * kWalkPxPerTick;  // 76 px up
    // Test hook: FD2X86_WALK_DUMP_DIR -- writes each walk-phase frame
    // (initial + 19 steps) as step-NN.ppm, like --dump-steps for map
    // mode. Used by verification/start-flow/measure_walk.py to
    // measure the hero's pixel displacement and icon per step
    // exactly. Empty (default) = no dumps.
    const char* dumpEnv = std::getenv("FD2X86_WALK_DUMP_DIR");
    const std::string dumpDir = dumpEnv ? dumpEnv : "";
    int dumpCount = 0;
    std::vector<std::uint8_t> dumpRgb;
    if (!dumpDir.empty()) {
        std::error_code fec;
        std::filesystem::create_directories(dumpDir, fec);
        dumpRgb.resize(static_cast<std::size_t>(Framebuffer::kWidth) *
                       Framebuffer::kHeight * 3);
    }
    auto presentWalk = [&](int hx, int hy, int icon) {
        view.setHeroOverride(hx, hy, icon);
        view.render(fb);
        uploadTexture();
        SDL_RenderClear(renderer);
        SDL_RenderCopy(renderer, texture, nullptr, nullptr);
        SDL_RenderPresent(renderer);
        if (!dumpDir.empty() && dumpCount < 20) {
            // First 20 presents are exactly the walk frames
            // (initial + 19 steps); the idle wait is not dumped.
            fb.toRgb(palette, dumpRgb.data());
            std::string p = joinPath(
                dumpDir, "step-" + (dumpCount < 10
                                        ? "0" + std::to_string(dumpCount)
                                        : std::to_string(dumpCount)) +
                             ".ppm");
            writePpm(p, dumpRgb.data(), Framebuffer::kWidth,
                     Framebuffer::kHeight);
            ++dumpCount;
        }
    };

    const std::uint32_t t0ms = SDL_GetTicks();
    const std::uint32_t startTick = SDL_GetTicks() / 55;
    std::printf("fd2x86: opening walk: hero (%d,%d) -> (%d,%d), "
                "76 px, 4 px/tick, icons 6/7/8\n",
                startX, startY, startX, topY);
    presentWalk(startX, startY, kWalkIcons[0]);
    int stepsDone = 0;
    std::uint32_t lastTick = startTick;
    bool skipped = false;
    bool walkDone = false;
    while (!walkDone) {
        SDL_Event ev;
        while (SDL_PollEvent(&ev)) {
            if (ev.type == SDL_QUIT) {
                std::printf("fd2x86: opening walk aborted (window "
                            "closed)\n");
                return 2;
            }
            if (ev.type == SDL_KEYDOWN && !ev.key.repeat) {
                if (ev.key.keysym.sym == SDLK_RETURN ||
                    ev.key.keysym.sym == SDLK_KP_ENTER ||
                    ev.key.keysym.sym == SDLK_SPACE ||
                    ev.key.keysym.sym == SDLK_ESCAPE) {
                    skipped = true;
                    walkDone = true;
                }
            }
        }
        if (walkDone) break;
        std::uint32_t nowTick = SDL_GetTicks() / 55;
        while (lastTick < nowTick && stepsDone < kWalkSteps) {
            ++lastTick;
            ++stepsDone;
            presentWalk(startX, startY - stepsDone * kWalkPxPerTick,
                        kWalkIcons[stepsDone % 3]);
        }
        if (stepsDone >= kWalkSteps) walkDone = true;
        SDL_Delay(16);
    }
    const std::uint32_t walkMs = SDL_GetTicks() - t0ms;
    std::printf("fd2x86: opening walk complete: %d steps, 76 px, %u ms"
                "%s\n",
                stepsDone, walkMs, skipped ? " (skipped)" : "");
    poseOut = HeroPose{startX, topY, 8};
    if (skipped) {
        std::printf("fd2x86: opening walk skipped, entering dialogue\n");
        return 0;
    }
    // Idle at the top until the dialogue mark (~7.8 s after START).
    // Hero icon follows the shared animator with base 7, i.e.
    // [7,6,7,8] at 5 ticks/phase; the other units idle-animate too.
    bool idleDone = false;
    while (!idleDone) {
        SDL_Event ev;
        while (SDL_PollEvent(&ev)) {
            if (ev.type == SDL_QUIT) {
                std::printf("fd2x86: opening walk aborted (window "
                            "closed)\n");
                return 2;
            }
            if (ev.type == SDL_KEYDOWN && !ev.key.repeat) {
                if (ev.key.keysym.sym == SDLK_RETURN ||
                    ev.key.keysym.sym == SDLK_KP_ENTER ||
                    ev.key.keysym.sym == SDLK_SPACE ||
                    ev.key.keysym.sym == SDLK_ESCAPE) {
                    skipped = true;
                    idleDone = true;
                }
            }
        }
        if (idleDone) break;
        std::uint32_t nowTick = SDL_GetTicks() / 55;
        if (nowTick - startTick >=
            static_cast<std::uint32_t>(kDialogueAtTicks)) {
            idleDone = true;
            break;
        }
        view.tickSprites(nowTick);
        presentWalk(startX, topY, view.spriteIconIndex(kIdleBase));
        SDL_Delay(16);
    }
    const std::uint32_t totalMs = SDL_GetTicks() - t0ms;
    std::printf("fd2x86: opening walk: hero at top (%d,%d) on icon 8, "
                "dialogue at %u ms%s\n",
                startX, topY, totalMs, skipped ? " (skipped)" : "");
    return 0;
}

int playOpeningDialogue(const std::string& dataDir,
                        const DatArchive& fdother, SDL_Renderer* renderer,
                        SDL_Texture* texture, Framebuffer& fb,
                        Palette& palette,
                        const std::function<void()>& uploadTexture,
                        const HeroPose& heroPose) {
    DatArchive fdtext;
    if (!loadArchive(joinPath(dataDir, "FDTXT.DAT"), fdtext)) return 1;
    FdText text;
    {
        std::string err;
        if (!text.load(fdtext, err)) {
            std::fprintf(stderr, "fd2x86: FDTXT load failed: %s\n",
                         err.c_str());
            return 1;
        }
    }
    std::vector<TextBlock> blocks;
    {
        std::string err;
        if (!text.parseSub(33, 0, blocks, err)) {
            std::fprintf(stderr,
                         "fd2x86: opening dialogue parse failed: %s\n",
                         err.c_str());
            return 1;
        }
    }
    if (blocks.size() != 6) {
        std::fprintf(stderr,
                     "fd2x86: opening dialogue: expected 6 blocks in "
                     "FDTXT entry 33 sub 0, got %zu\n",
                     blocks.size());
        return 1;
    }
    FontTable font;
    {
        std::string err;
        if (!font.load(fdother.entryData(4), fdother.length(4), err)) {
            std::fprintf(stderr, "fd2x86: font load failed: %s\n",
                         err.c_str());
            return 1;
        }
    }
    // Dialogue uses the map palette (FDOTHER entry 0), not the title
    // palette (entry 8): switch the shared palette in place.
    {
        std::string err;
        if (!loadPalette(fdother.entryData(0), fdother.length(0), palette,
                         err)) {
            std::fprintf(stderr, "fd2x86: map palette load failed: %s\n",
                         err.c_str());
            return 1;
        }
    }
    std::printf("fd2x86: opening dialogue: FDTXT entry 33 sub 0, %zu "
                "blocks\n",
                blocks.size());
    // Backdrop: map 3 at the CONTINUE load state, with sprites.
    DatArchive field, shap;
    if (!loadArchive(joinPath(dataDir, "FDFIELD.DAT"), field)) return 1;
    if (!loadArchive(joinPath(dataDir, "FDSHAP.DAT"), shap)) return 1;
    FieldMap fmap;
    {
        std::string err;
        if (!fmap.load(field, 9, err)) {
            std::fprintf(stderr, "fd2x86: map load failed: %s\n",
                         err.c_str());
            return 1;
        }
    }
    Tileset tiles;
    {
        std::string err;
        if (!tiles.load(shap, 6, err)) {
            std::fprintf(stderr, "fd2x86: tileset load failed: %s\n",
                         err.c_str());
            return 1;
        }
    }
    MapView view(fmap, tiles, 6);
    view.setCursor(10, 15);
    view.setCamera(96, 240);
    IconSet icons;
    {
        std::string err;
        if (!icons.load(joinPath(dataDir, "FDICON.B24"), err)) {
            std::fprintf(stderr, "fd2x86: FDICON load failed: %s\n",
                         err.c_str());
            return 1;
        }
    }
    view.setSprites(&icons, kMap3Units, kMap3UnitCount);
    // Hero stays where the walk left him (top of the scene,
    // back-facing icon 8, frozen) for the whole dialogue -- the
    // original also freezes the hero on icon 8 at dialogue start
    // (F5-ACCEPTANCE §4.5). Other units stay at their tiles.
    view.setHeroOverride(heroPose.x, heroPose.y, heroPose.icon);

    for (std::size_t bi = 0; bi < blocks.size(); ++bi) {
        const TextBlock& blk = blocks[bi];
        DialogSide side =
            (blk.header == 0xFFEE) ? DialogSide::Bottom : DialogSide::Top;
        DialogPlayer player;
        player.startBlock(blk);
        if (blk.lines.empty() || player.totalGlyphs() == 0) {
            std::printf("fd2x86: opening dialogue block %zu/6: empty, "
                        "skipped\n",
                        bi + 1);
            continue;
        }
        DialogRenderer drenderer(font, side);
        drenderer.setPaletteIndices(205, 76, 74, 189, 99, 253);
        std::printf("fd2x86: opening dialogue block %zu/6 "
                    "(header=0x%04x speaker=%u, %zu lines, %d glyphs)\n",
                    bi + 1, blk.header, blk.speaker, blk.lines.size(),
                    player.totalGlyphs());
        auto present = [&]() {
            view.render(fb);
            drenderer.render(fb, player);
            uploadTexture();
            SDL_RenderClear(renderer);
            SDL_RenderCopy(renderer, texture, nullptr, nullptr);
            SDL_RenderPresent(renderer);
        };
        present();
        std::uint32_t lastType = SDL_GetTicks();
        bool blockDone = false;
        while (!blockDone) {
            SDL_Event ev;
            while (SDL_PollEvent(&ev)) {
                if (ev.type == SDL_QUIT) {
                    std::printf("fd2x86: opening dialogue aborted "
                                "(window closed)\n");
                    return 2;
                }
                if (ev.type == SDL_KEYDOWN && !ev.key.repeat) {
                    if (ev.key.keysym.sym == SDLK_RETURN ||
                        ev.key.keysym.sym == SDLK_KP_ENTER ||
                        ev.key.keysym.sym == SDLK_SPACE) {
                        if (player.keyAdvance()) blockDone = true;
                        present();
                    }
                }
            }
            if (!blockDone && !player.paused() && !player.complete()) {
                std::uint32_t now = SDL_GetTicks();
                if (now - lastType >= 45) {
                    lastType = now;
                    if (player.typeStep()) present();
                }
            }
            SDL_Delay(16);
        }
    }
    std::printf("fd2x86: opening dialogue complete (6 blocks), entering "
                "map 3\n");
    return 0;
}

// --- F4 map mode (extracted from main() 2026-12-03) ----------
// runMapMode() is the --map entry point AND the target of the
// title START flow (opening dialogue -> map 3 live window).
// Extracted verbatim from main(); behaviour unchanged.
struct MapModeArgs {
    std::string dataDir;
    int mapIndex = -1;
    int cursorX = -1, cursorY = -1;
    int cameraX = -1, cameraY = -1;
    bool spritesEnabled = false;
    int spritePhase = -1;
    bool animateSprites = false;
    bool battleEnabled = false;
    std::string battleSequence;
    std::string battleScenario;
    int battleRngSeed = -1;
    bool battlePrintUnits = false;
    std::string dumpStepsDir;
    std::string dumpPath;
    std::string mapSequence;
    bool noWindow = false;
    bool noAudio = false;
    long quitAfterMs = 0;
};

int runMapMode(const MapModeArgs& a) {
    // Aliases: the extracted body below is untouched.
    const std::string& dataDir = a.dataDir;
    const int mapIndex = a.mapIndex;
    const int cursorX = a.cursorX, cursorY = a.cursorY;
    const int cameraX = a.cameraX, cameraY = a.cameraY;
    const bool spritesEnabled = a.spritesEnabled;
    const int spritePhase = a.spritePhase;
    const bool animateSprites = a.animateSprites;
    const bool battleEnabled = a.battleEnabled;
    const std::string& battleSequence = a.battleSequence;
    const std::string& battleScenario = a.battleScenario;
    const int battleRngSeed = a.battleRngSeed;
    const bool battlePrintUnits = a.battlePrintUnits;
    const std::string& dumpStepsDir = a.dumpStepsDir;
    const std::string& dumpPath = a.dumpPath;
    const std::string& mapSequence = a.mapSequence;
    const bool noWindow = a.noWindow;
    const bool noAudio = a.noAudio;
    const long quitAfterMs = a.quitAfterMs;
    // --- F4 map mode (bypasses the title screen) --------------------
    // Renders FDFIELD map N (map entry 3N, tileset FDSHAP 2N) with the
    // map palette (FDOTHER entry 0), cursor, camera and HUD rules of
    // verification/f4-map/F4-ANALYSIS.md. F5 sprites (FDICON.B24,
    // --sprites) add the map units + idle animation + HUD thumbnail
    // portraits/numbers; unit selection / move range (F7) are NOT
    // rendered: the frame holds map + cursor + sprites + HUD only.
        if (mapIndex > 32) {
            std::fprintf(stderr, "fd2x86: --map must be 0..32\n");
            return 2;
        }
        std::printf("fd2x86: data dir: %s (read-only)\n", dataDir.c_str());
        DatArchive fdother;
        if (!loadArchive(joinPath(dataDir, "FDOTHER.DAT"), fdother))
            return 1;
        Palette palette;
        {
            std::string err;
            if (!loadPalette(fdother.entryData(0), fdother.length(0),
                             palette, err)) {
                std::fprintf(stderr,
                             "fd2x86: map palette load failed: %s\n",
                             err.c_str());
                return 1;
            }
        }
        std::printf("fd2x86: map palette FDOTHER entry 0 loaded\n");
        DatArchive field;
        if (!loadArchive(joinPath(dataDir, "FDFIELD.DAT"), field))
            return 1;
        DatArchive shap;
        if (!loadArchive(joinPath(dataDir, "FDSHAP.DAT"), shap))
            return 1;
        FieldMap fmap;
        {
            std::string err;
            if (!fmap.load(field, static_cast<std::size_t>(mapIndex) * 3,
                           err)) {
                std::fprintf(stderr, "fd2x86: map load failed: %s\n",
                             err.c_str());
                return 1;
            }
        }
        Tileset tiles;
        {
            std::string err;
            if (!tiles.load(shap, static_cast<std::size_t>(mapIndex) * 2,
                            err)) {
                std::fprintf(stderr, "fd2x86: tileset load failed: %s\n",
                             err.c_str());
                return 1;
            }
        }
        std::printf("fd2x86: map %d: %dx%d tiles, tileset %d: %zu frames "
                    "(%d failed decode, left blank)\n",
                    mapIndex, fmap.width(), fmap.height(), mapIndex * 2,
                    tiles.count(), tiles.failedFrames());
        MapView view(fmap, tiles, mapIndex * 2);
        // Initial state: map 3 = observed CONTINUE load state (cursor
        // (10,15), one tile north of the hero (10,16); camera (96,240));
        // other maps start at (0,0)/(0,0). --cursor overrides the cursor tile.
        if (mapIndex == 3) {
            view.setCursor(10, 15);
            view.setCamera(96, 240);
        } else {
            view.setCursor(0, 0);
        }
        if (cursorX >= 0 && cursorY >= 0) {
            view.setCursor(cursorX, cursorY);
        }
        if (cameraX >= 0 && cameraY >= 0) {
            view.setCamera(cameraX, cameraY);
        }
        // F5 sprites: FDICON.B24 icons + the map-3 unit table.
        // The IconSet must outlive the view (the view holds a
        // pointer to it). --sprite-phase forces one phase; --animate
        // advances it (see below).
        IconSet icons;
        if (spritesEnabled) {
            std::string err;
            if (!icons.load(joinPath(dataDir, "FDICON.B24"), err)) {
                std::fprintf(stderr, "fd2x86: FDICON load failed: %s\n",
                             err.c_str());
                return 1;
            }
            std::printf(
                "fd2x86: FDICON.B24 loaded: %zu icons (%d failed decode, "
                "left blank)\n",
                icons.count(), icons.failedIcons());
            if (mapIndex == 3) {
                view.setSprites(&icons, kMap3Units, kMap3UnitCount);
                std::printf("fd2x86: %zu map-3 units with sprites\n",
                            kMap3UnitCount);
            } else {
                std::printf(
                    "fd2x86: no verified unit table for map %d; sprites "
                    "not drawn\n",
                    mapIndex);
            }
            if (spritePhase >= 0) view.setSpritePhase(spritePhase);
        }
        Framebuffer fb;
        std::vector<std::uint8_t> rgb(
            static_cast<std::size_t>(Framebuffer::kWidth) *
            Framebuffer::kHeight * 3);
        // F7 battle mode (map 3 only): loads the FDOTHER entry-4
        // font table and wraps the view in the battle state machine.
        // The Battle installs its own mutable unit table on the view
        // (so a march redeployment updates the sprites).
        FontTable battleFont;
        std::unique_ptr<Battle> battle;
        if (battleEnabled) {
            if (mapIndex != 3) {
                std::fprintf(stderr,
                             "fd2x86: --battle requires --map 3\n");
                return 2;
            }
            std::string ferr;
            if (!battleFont.load(fdother.entryData(4), fdother.length(4),
                                 ferr)) {
                std::fprintf(stderr, "fd2x86: font load failed: %s\n",
                             ferr.c_str());
                return 1;
            }
            battle = std::make_unique<Battle>(
                view, battleFont,
                spritesEnabled ? &icons : nullptr);
            // F7 combat: terrain categories for the BFS / damage
            // lookup (FDSHAP.DAT entry 7, 1200 bytes = 300 x 4;
            // byte 1 of each record is the movement category).
            {
                const std::uint8_t* e7 = shap.entryData(7);
                std::size_t len7 = shap.length(7);
                if (e7 != nullptr && len7 >= 1200) {
                    std::vector<std::uint8_t> cats;
                    cats.reserve(300);
                    for (int i = 0; i < 300; ++i)
                        cats.push_back(e7[static_cast<std::size_t>(i) * 4 + 1]);
                    battle->setTerrainCategories(cats);
                    std::printf("fd2x86: terrain categories "
                                "(FDSHAP entry 7) loaded\n");
                } else {
                    std::fprintf(stderr,
                                 "fd2x86: warning: FDSHAP entry 7 "
                                 "missing/short; using frame-range "
                                 "fallback for terrain categories\n");
                }
            }
            if (battleRngSeed >= 0) {
                battle->setRngSeed(
                    static_cast<std::uint16_t>(battleRngSeed));
                std::printf("fd2x86: combat RNG seed %d\n",
                            battleRngSeed);
            }
            if (!battleScenario.empty()) {
                if (battleScenario == "x3-turn3") {
                    battle->applyScenarioX3Turn3();
                    std::printf("fd2x86: battle scenario x3-turn3 "
                                "(observed turn-3 state)\n");
                } else {
                    std::fprintf(stderr,
                                 "fd2x86: unknown --battle-scenario: %s\n",
                                 battleScenario.c_str());
                    return 2;
                }
            }
            std::printf("fd2x86: battle mode (map 3, turn %d)\n",
                        battle->turn());
        }
        auto renderFrame = [&]() {
            if (battle)
                battle->render(fb);
            else
                view.render(fb);
            fb.toRgb(palette, rgb.data());
        };
        auto traceState = [&](int step, const std::string& key) {
            TerrainMod t = view.cursorTerrain();
            std::printf(
                "fd2x86: map step %d: key=%s cursor=(%d,%d) cam=(%d,%d) "
                "hud=%s A=%+d D=%+d spritePhase=%d\n",
                step, key.c_str(), view.cursorX(), view.cursorY(),
                view.cameraX(), view.cameraY(),
                view.hudOnRight() ? "R" : "L", t.attack, t.defence,
                spritesEnabled ? view.spritePhase() : -1);
        };
        renderFrame();
        if (!dumpStepsDir.empty()) {
            std::error_code ec;
            std::filesystem::create_directories(dumpStepsDir, ec);
            if (ec) {
                std::fprintf(stderr, "fd2x86: cannot create %s: %s\n",
                             dumpStepsDir.c_str(), ec.message().c_str());
                return 1;
            }
        }
        auto dumpStep = [&](int step) {
            if (dumpStepsDir.empty()) return true;
            std::string p = joinPath(
                dumpStepsDir,
                "step-" + (step < 10 ? "0" + std::to_string(step)
                                     : std::to_string(step)) +
                    ".ppm");
            if (!writePpm(p, rgb.data(), Framebuffer::kWidth,
                          Framebuffer::kHeight))
                return false;
            std::printf("fd2x86: dumped step %d to %s\n", step, p.c_str());
            return true;
        };
        traceState(0, "-");
        if (!dumpStep(0)) return 1;
        if (battle) {
            if (!battleSequence.empty()) {
                std::vector<std::string> keys = splitKeys(battleSequence);
                for (std::size_t k = 0; k < keys.size(); ++k) {
                    std::string desc = battle->applyKey(keys[k]);
                    if (animateSprites && spritePhase < 0)
                        view.setSpritePhase(view.spritePhase() + 1);
                    renderFrame();
                    std::printf(
                        "fd2x86: battle step %zu: key=%s state=%d turn=%d "
                        "cursor=(%d,%d) cam=(%d,%d) %s\n",
                        k + 1, keys[k].c_str(),
                        static_cast<int>(battle->state()), battle->turn(),
                        view.cursorX(), view.cursorY(), view.cameraX(),
                        view.cameraY(), desc.c_str());
                    if (desc.rfind("combat:", 0) == 0 &&
                        battle->hasLastCombat()) {
                        const CombatResult& cr = battle->lastCombat();
                        std::printf(
                            "fd2x86: combat result: attacker=%d "
                            "target=%d hit=%d crit=%d double=%d "
                            "damage=%d killed=%d countered=%d "
                            "counterDamage=%d targetHp=%d attackerHp=%d "
                            "rngState=0x%04x\n",
                            cr.attackerIdx, cr.targetIdx, cr.hit ? 1 : 0,
                            cr.crit ? 1 : 0, cr.doubleAttack ? 1 : 0,
                            cr.damage, cr.killed ? 1 : 0,
                            cr.countered ? 1 : 0, cr.counterDamage,
                            cr.targetHpAfter, cr.attackerHpAfter,
                            cr.rngStateAfter);
                    }
                    if (!dumpStep(static_cast<int>(k) + 1)) return 1;
                }
            }
            if (battlePrintUnits) {
                for (const auto& u : battle->units()) {
                    std::printf("battle unit %d (%d,%d) cls=%d hp=%d "
                                "mp=%d acted=%d enemy=%d\n",
                                u.saveIdx, u.x, u.y, u.cls, u.hp,
                                u.mp, u.acted ? 1 : 0,
                                u.isEnemy ? 1 : 0);
                }
            }
        } else if (!mapSequence.empty()) {
            std::vector<std::string> keys = splitKeys(mapSequence);
            for (std::size_t k = 0; k < keys.size(); ++k) {
                bool moved = view.applyKey(keys[k]);
                if (!moved && keys[k] != "Up" && keys[k] != "Down" &&
                    keys[k] != "Left" && keys[k] != "Right") {
                    std::printf("fd2x86: map step %zu: key=%s ignored "
                                "(not an arrow key; Return/Escape are F7)\n",
                                k + 1, keys[k].c_str());
                }
                // --animate with --dump-steps: one idle phase per
                // dumped step (test convenience, not the real-time
                // rule; the live window uses DOS-timer ticks).
                if (animateSprites && spritePhase < 0)
                    view.setSpritePhase(view.spritePhase() + 1);
                renderFrame();
                traceState(static_cast<int>(k) + 1, keys[k]);
                if (!dumpStep(static_cast<int>(k) + 1)) return 1;
            }
        }
        if (!dumpPath.empty()) {
            if (!writePpm(dumpPath, rgb.data(), Framebuffer::kWidth,
                          Framebuffer::kHeight))
                return 1;
            std::printf("fd2x86: dumped 320x200 RGB frame to %s\n",
                        dumpPath.c_str());
        }
        if (noWindow) {
            std::printf("fd2x86: ok (--map %d%s)\n", mapIndex,
                        mapSequence.empty() ? "" : ", --move-sequence");
            return 0;
        }
        // Live window: 640x400 (2x), arrow keys move the cursor.
        if (SDL_Init(SDL_INIT_VIDEO) != 0) {
            std::fprintf(stderr, "fd2x86: SDL_Init failed: %s\n",
                         SDL_GetError());
            return 1;
        }
        SDL_SetHint(SDL_HINT_RENDER_SCALE_QUALITY, "nearest");
        SDL_Window* window = SDL_CreateWindow(
            "FD2 (native port) - map", SDL_WINDOWPOS_CENTERED,
            SDL_WINDOWPOS_CENTERED, 640, 400, SDL_WINDOW_SHOWN);
        if (!window) {
            std::fprintf(stderr, "fd2x86: SDL_CreateWindow failed: %s\n",
                         SDL_GetError());
            SDL_Quit();
            return 1;
        }
        SDL_Renderer* renderer = SDL_CreateRenderer(
            window, -1, SDL_RENDERER_ACCELERATED | SDL_RENDERER_PRESENTVSYNC);
        if (!renderer)
            renderer = SDL_CreateRenderer(window, -1, SDL_RENDERER_SOFTWARE);
        if (!renderer) {
            std::fprintf(stderr, "fd2x86: SDL_CreateRenderer failed: %s\n",
                         SDL_GetError());
            SDL_DestroyWindow(window);
            SDL_Quit();
            return 1;
        }
        SDL_Texture* texture = SDL_CreateTexture(
            renderer, SDL_PIXELFORMAT_RGBA32, SDL_TEXTUREACCESS_STREAMING,
            Framebuffer::kWidth, Framebuffer::kHeight);
        if (!texture) {
            std::fprintf(stderr, "fd2x86: SDL_CreateTexture failed: %s\n",
                         SDL_GetError());
            SDL_DestroyRenderer(renderer);
            SDL_DestroyWindow(window);
            SDL_Quit();
            return 1;
        }
        auto uploadTexture = [&]() {
            fb.toRgb(palette, rgb.data());
            void* pixels = nullptr;
            int pitch = 0;
            if (SDL_LockTexture(texture, nullptr, &pixels, &pitch) != 0)
                return;
            const std::uint8_t* src = rgb.data();
            for (int y = 0; y < Framebuffer::kHeight; ++y) {
                std::uint8_t* dst =
                    static_cast<std::uint8_t*>(pixels) + y * pitch;
                for (int x = 0; x < Framebuffer::kWidth; ++x) {
                    dst[x * 4 + 0] =
                        src[(y * Framebuffer::kWidth + x) * 3 + 0];
                    dst[x * 4 + 1] =
                        src[(y * Framebuffer::kWidth + x) * 3 + 1];
                    dst[x * 4 + 2] =
                        src[(y * Framebuffer::kWidth + x) * 3 + 2];
                    dst[x * 4 + 3] = 255;
                }
            }
            SDL_UnlockTexture(texture);
        };
        uploadTexture();
        std::printf("fd2x86: map window 640x400 open\n");
        // F8: map music from the 0x1e63 table (play_music(table[map], 0)).
        AudioEngine mapAudio;
        if (!noAudio) {
            std::string aerr;
            if (mapAudio.init(dataDir, aerr)) {
                if (!mapAudio.playMusic(kMapMusic[mapIndex], 0, aerr))
                    std::fprintf(stderr, "fd2x86: map music failed: %s\n",
                                 aerr.c_str());
            } else {
                std::fprintf(stderr, "fd2x86: audio init failed: %s\n",
                             aerr.c_str());
            }
        }
        std::uint32_t startTicks = SDL_GetTicks();
        bool running = true;
        int stepNo = static_cast<int>(splitKeys(mapSequence).size());
        while (running) {
            SDL_Event ev;
            while (SDL_PollEvent(&ev)) {
                if (ev.type == SDL_QUIT) running = false;
                if (ev.type == SDL_KEYDOWN && !ev.key.repeat) {
                    std::string key;
                    switch (ev.key.keysym.sym) {
                        case SDLK_UP: key = "Up"; break;
                        case SDLK_DOWN: key = "Down"; break;
                        case SDLK_LEFT: key = "Left"; break;
                        case SDLK_RIGHT: key = "Right"; break;
                        default: break;  // Return/Escape: no-op (F7)
                    }
                    if (!key.empty() && view.applyKey(key)) {
                        ++stepNo;
                        renderFrame();
                        traceState(stepNo, key);
                        uploadTexture();
                    }
                }
            }
            if (quitAfterMs > 0 &&
                SDL_GetTicks() - startTicks >=
                    static_cast<std::uint32_t>(quitAfterMs))
                running = false;
            // --animate: advance the shared idle phase by DOS-timer
            // ticks (SDL_GetTicks()/55, 5 ticks per phase) and
            // re-render on a phase change.
            if (animateSprites && spritePhase < 0 &&
                view.tickSprites(SDL_GetTicks() / 55)) {
                renderFrame();
                uploadTexture();
            }
            SDL_RenderClear(renderer);
            SDL_RenderCopy(renderer, texture, nullptr, nullptr);
            SDL_RenderPresent(renderer);
            SDL_Delay(16);
        }
        SDL_DestroyTexture(texture);
        SDL_DestroyRenderer(renderer);
        SDL_DestroyWindow(window);
        mapAudio.shutdown();
        SDL_Quit();
        std::printf("fd2x86: ok (--map %d)\n", mapIndex);
        return 0;
}

int main(int argc, char** argv) {
    std::string dataDir;
    {
        // Default: <project-root>/data, resolved from the executable
        // location (build-final/fd2x86 -> ../data). No dependency on
        // ~/workspace/fd2 anymore; --data-dir still overrides.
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
    int menuState = 0;
    bool menuStateGiven = false;
    bool loadSelected = false;
    bool noWindow = false;
    bool paletteCycle = false;
    std::string dumpPath;
    std::string dumpStepsDir;
    std::string menuSequence;
    std::string titleSource = "fdother";
    long quitAfterMs = 0;
    // F4 map mode: --map N (0..32) renders FDFIELD map N with the
    // cursor/camera/HUD rules of F4-ANALYSIS.md.
    int mapIndex = -1;
    int cursorX = -1, cursorY = -1;
    int cameraX = -1, cameraY = -1;
    std::string mapSequence;
    // F5 sprites: --sprites enables FDICON.B24 sprite rendering
    // (map 3 unit table only; other maps have no verified unit
    // table). --sprite-phase P (0-3) forces one idle phase for a
    // single dump. --animate advances the idle phase: in
    // --dump-steps mode one phase per dumped step (test
    // convenience), in a live window by real DOS-timer ticks
    // (SDL_GetTicks()/55, 5 ticks per phase).
    bool spritesEnabled = false;
    int spritePhase = -1;
    bool animateSprites = false;
    // F7 battle mode: --battle (map 3 only) drives the battle state
    // machine instead of the plain map cursor. --battle-sequence is
    // the scripted key list for it. --battle-scenario x3-turn3
    // loads the observed X3 turn-3 state (acceptance harness only);
    // --battle-rng-seed N seeds the combat RNG (default 1).
    bool battleEnabled = false;
    std::string battleSequence;
    std::string battleScenario;
    int battleRngSeed = -1;
    // --battle-print-units: after a --battle-sequence, print every
    // unit (saveIdx, tile, cls, HP/MP, acted, enemy) to stdout.
    // Acceptance-harness only (F7 enemy-AI distribution check).
    bool battlePrintUnits = false;
    // F8 audio: --music N plays FDMUS entry N (audio test mode);
    // --music-loop loops it; --sfx N plays FDOTHER entry-31 sample N;
    // --no-audio disables title/map music.
    int musicId = -1;
    bool musicLoop = false;
    int sfxId = -1;
    bool noAudio = false;

    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a == "--help" || a == "-h") {
            usage(argv[0]);
            return 0;
        } else if (a == "--no-window") {
            noWindow = true;
        } else if (a == "--load-selected") {
            loadSelected = true;
        } else if (a == "--palette-cycle") {
            paletteCycle = true;
        } else if (a == "--data-dir" && i + 1 < argc) {
            dataDir = argv[++i];
        } else if (a == "--menu-state" && i + 1 < argc) {
            menuState = std::atoi(argv[++i]);
            menuStateGiven = true;
        } else if (a == "--menu-sequence" && i + 1 < argc) {
            menuSequence = argv[++i];
        } else if (a == "--dump-steps" && i + 1 < argc) {
            dumpStepsDir = argv[++i];
        } else if (a == "--dump-frame" && i + 1 < argc) {
            dumpPath = argv[++i];
        } else if (a == "--title-source" && i + 1 < argc) {
            titleSource = argv[++i];
        } else if (a == "--quit-after-ms" && i + 1 < argc) {
            quitAfterMs = std::strtol(argv[++i], nullptr, 10);
        } else if (a == "--map" && i + 1 < argc) {
            mapIndex = std::atoi(argv[++i]);
        } else if (a == "--cursor" && i + 2 < argc) {
            cursorX = std::atoi(argv[++i]);
            cursorY = std::atoi(argv[++i]);
        } else if (a == "--camera" && i + 2 < argc) {
            cameraX = std::atoi(argv[++i]);
            cameraY = std::atoi(argv[++i]);
        } else if (a == "--move-sequence" && i + 1 < argc) {
            mapSequence = argv[++i];
        } else if (a == "--sprites") {
            spritesEnabled = true;
        } else if (a == "--battle") {
            battleEnabled = true;
        } else if (a == "--battle-sequence" && i + 1 < argc) {
            battleSequence = argv[++i];
        } else if (a == "--battle-scenario" && i + 1 < argc) {
            battleScenario = argv[++i];
        } else if (a == "--music" && i + 1 < argc) {
            musicId = std::atoi(argv[++i]);
        } else if (a == "--battle-rng-seed" && i + 1 < argc) {
            battleRngSeed = std::atoi(argv[++i]);
        } else if (a == "--battle-print-units") {
            battlePrintUnits = true;
        } else if (a == "--music-loop") {
            musicLoop = true;
        } else if (a == "--sfx" && i + 1 < argc) {
            sfxId = std::atoi(argv[++i]);
        } else if (a == "--no-audio") {
            noAudio = true;
        } else if (a == "--sprite-phase" && i + 1 < argc) {
            spritePhase = std::atoi(argv[++i]);
        } else if (a == "--animate") {
            animateSprites = true;
        } else {
            std::fprintf(stderr, "fd2x86: unknown argument: %s\n", a.c_str());
            usage(argv[0]);
            return 2;
        }
    }
    if (titleSource != "fdother" && titleSource != "title") {
        std::fprintf(stderr, "fd2x86: --title-source must be fdother|title\n");
        return 2;
    }
    if (loadSelected && !menuStateGiven) menuState = 1;
    if (menuState < 0 || menuState > 2) {
        std::fprintf(stderr, "fd2x86: --menu-state must be 0, 1 or 2\n");
        return 2;
    }

    if (spritePhase < -1 || spritePhase > 3) {
        std::fprintf(stderr, "fd2x86: --sprite-phase must be 0..3\n");
        return 2;
    }

    // --- F8 audio test mode (--music N / --sfx N) -------------------
    // Headless: no window, just the SDL audio device. Plays the
    // requested music/SFX for --quit-after-ms (default: one play of
    // the song / 2 s for a sample), then exits 0. Used for acceptance
    // recording (same PulseAudio null-sink capture as the original).
    if (musicId >= 0 || sfxId >= 0) {
        AudioEngine audio;
        std::string aerr;
        if (!audio.init(dataDir, aerr)) {
            std::fprintf(stderr, "fd2x86: audio init failed: %s\n",
                         aerr.c_str());
            return 1;
        }
        if (musicId >= 0) {
            if (!audio.playMusic(musicId, musicLoop ? 0 : 1, aerr)) {
                std::fprintf(stderr, "fd2x86: playMusic failed: %s\n",
                             aerr.c_str());
                return 1;
            }
            long waitMs = quitAfterMs;
            if (waitMs <= 0) {
                waitMs = musicLoop ? 10000 : 90000;
            }
            std::printf("fd2x86: playing FDMUS entry %d%s for %ld ms\n",
                        musicId, musicLoop ? " (loop)" : "", waitMs);
            SDL_Delay(static_cast<std::uint32_t>(waitMs));
            std::printf("fd2x86: peak simultaneous voices: %d / 96\n",
                        audio.maxActiveVoices());
        }
        if (sfxId >= 0) {
            if (!audio.playSfx(sfxId, 1)) {
                std::fprintf(stderr, "fd2x86: playSfx failed\n");
                return 1;
            }
            long waitMs = quitAfterMs > 0 ? quitAfterMs : 2000;
            std::printf("fd2x86: playing SFX sample %d for %ld ms\n",
                        sfxId, waitMs);
            SDL_Delay(static_cast<std::uint32_t>(waitMs));
        }
        audio.shutdown();
        std::printf("fd2x86: ok (--music/--sfx)\n");
        return 0;
    }

    // --- F4 map mode (bypasses the title screen) --------------------
    // See runMapMode() above (extracted 2026-12-03 for the title
    // START flow); the --map CLI entry point is unchanged.
    if (mapIndex >= 0) {
        MapModeArgs args;
        args.dataDir = dataDir;
        args.mapIndex = mapIndex;
        args.cursorX = cursorX;
        args.cursorY = cursorY;
        args.cameraX = cameraX;
        args.cameraY = cameraY;
        args.spritesEnabled = spritesEnabled;
        args.spritePhase = spritePhase;
        args.animateSprites = animateSprites;
        args.battleEnabled = battleEnabled;
        args.battleSequence = battleSequence;
        args.battleScenario = battleScenario;
        args.battleRngSeed = battleRngSeed;
        args.battlePrintUnits = battlePrintUnits;
        args.dumpStepsDir = dumpStepsDir;
        args.dumpPath = dumpPath;
        args.mapSequence = mapSequence;
        args.noWindow = noWindow;
        args.noAudio = noAudio;
        args.quitAfterMs = quitAfterMs;
        return runMapMode(args);
    }

    std::printf("fd2x86: data dir: %s (read-only)\n", dataDir.c_str());

    // --- Palette: FDOTHER.DAT entry 8 (768 bytes, 256xRGB 6-bit DAC).
    DatArchive fdother;
    if (!loadArchive(joinPath(dataDir, "FDOTHER.DAT"), fdother)) return 1;
    if (fdother.count() <= 8) {
        std::fprintf(stderr, "fd2x86: FDOTHER.DAT has only %zu entries\n",
                     fdother.count());
        return 1;
    }
    Palette palette;
    {
        std::string err;
        if (!loadPalette(fdother.entryData(8), fdother.length(8), palette,
                         err)) {
            std::fprintf(stderr, "fd2x86: palette load failed: %s\n",
                         err.c_str());
            return 1;
        }
    }
    std::printf("fd2x86: palette FDOTHER entry 8 loaded (%zu bytes)\n",
                fdother.length(8));

    // --- Title data: FDOTHER entry 7 IS a whole nested TITLE.DAT file
    // (starts with "LLLLLL", byte-identical to TITLE.DAT on disk), so
    // it must be parsed as a nested archive; its entries 0-6 are the
    // background + menu sprites. TITLE.DAT is the cross-check copy.
    DatArchive titleDat;
    if (!loadArchive(joinPath(dataDir, "TITLE.DAT"), titleDat)) return 1;
    DatArchive titleNested;
    if (!titleNested.loadMemory(fdother.entryData(7), fdother.length(7),
                                "FDOTHER.DAT entry 7 (nested TITLE.DAT)")) {
        std::fprintf(stderr, "fd2x86: nested title archive failed: %s\n",
                     titleNested.error().c_str());
        return 1;
    }
    bool fdotherTitleSame = titleNested.count() == titleDat.count();
    std::size_t firstDiffEntry = 0;
    if (fdotherTitleSame) {
        for (std::size_t i = 0; i < titleNested.count(); ++i) {
            if (titleNested.length(i) != titleDat.length(i) ||
                std::memcmp(titleNested.entryData(i), titleDat.entryData(i),
                            titleNested.length(i)) != 0) {
                fdotherTitleSame = false;
                firstDiffEntry = i;
                break;
            }
        }
    }
    std::printf(
        "fd2x86: title cross-check: FDOTHER entry 7 (nested, %zu entries) "
        "vs TITLE.DAT (%zu entries): %s\n",
        titleNested.count(), titleDat.count(),
        fdotherTitleSame
            ? "byte-identical, all entries"
            : ("DIFFERENT at entry " + std::to_string(firstDiffEntry)).c_str());
    const DatArchive* titleArc = nullptr;
    const char* titleArcName = nullptr;
    if (titleSource == "fdother") {
        titleArc = &titleNested;
        titleArcName = "FDOTHER.DAT entry 7 (nested TITLE.DAT)";
    } else {
        titleArc = &titleDat;
        titleArcName = "TITLE.DAT";
    }
    const std::size_t bgIndex = 0;
    std::printf("fd2x86: title source selected: %s\n", titleArcName);
    if (titleArc->count() < 7) {
        std::fprintf(stderr, "fd2x86: title archive has only %zu entries\n",
                     titleArc->count());
        return 1;
    }

    // --- Decode background + all 6 menu sprites (e1-e6).
    Image background;
    if (!decodeEntry(*titleArc, bgIndex, background, "title background"))
        return 1;
    if (background.w != Framebuffer::kWidth ||
        background.h != Framebuffer::kHeight) {
        std::fprintf(stderr,
                     "fd2x86: title background is %ux%u, expected 320x200\n",
                     background.w, background.h);
        return 1;
    }
    Image sprites[6];
    for (std::size_t i = 0; i < 6; ++i) {
        if (!decodeEntry(*titleArc, i + 1, sprites[i], "menu sprite"))
            return 1;
    }

    // --- Title menu state machine (F3).
    TitleMenu menu;
    menu.selected = menuState;

    // Framebuffer + RGB conversion, recomposed on every selection change.
    Framebuffer fb;
    std::vector<std::uint8_t> rgb(
        static_cast<std::size_t>(Framebuffer::kWidth) * Framebuffer::kHeight *
        3);
    auto recompose = [&]() {
        composeTitleFrame(fb, background, sprites, menu.selected);
        fb.toRgb(palette, rgb.data());
    };
    recompose();
    std::printf("fd2x86: title frame composed (%s selected)\n",
                menuItemName(menu.selected));

    // --- Scripted key sequence (deterministic replay, F3 acceptance).
    // Applies keys through the same handlers as live SDL input.
    if (!menuSequence.empty()) {
        std::vector<std::string> keys = splitKeys(menuSequence);
        if (!dumpStepsDir.empty()) {
            std::error_code ec;
            std::filesystem::create_directories(dumpStepsDir, ec);
            if (ec) {
                std::fprintf(stderr, "fd2x86: cannot create %s: %s\n",
                             dumpStepsDir.c_str(), ec.message().c_str());
                return 1;
            }
        }
        auto dumpStep = [&](int step) {
            if (dumpStepsDir.empty()) return true;
            std::string p = joinPath(
                dumpStepsDir,
                "step-" + (step < 10 ? "0" + std::to_string(step)
                                     : std::to_string(step)) +
                    ".ppm");
            if (!writePpm(p, rgb.data(), Framebuffer::kWidth,
                          Framebuffer::kHeight))
                return false;
            std::printf("fd2x86: dumped step %d to %s\n", step, p.c_str());
            return true;
        };
        std::printf("fd2x86: menu step 0: selected=%s action=none\n",
                    menuItemName(menu.selected));
        if (!dumpStep(0)) return 1;
        for (std::size_t k = 0; k < keys.size(); ++k) {
            MenuAction action = applyMenuKey(menu, keys[k]);
            recompose();
            std::printf("fd2x86: menu step %zu: key=%s selected=%s "
                        "action=%s\n",
                        k + 1, keys[k].c_str(), menuItemName(menu.selected),
                        menuActionName(action));
            if (!dumpStep(static_cast<int>(k) + 1)) return 1;
            if (action != MenuAction::None) {
                // F3 ends the title loop on confirm; the target flow
                // (new game / save list / load save) is F4/F9.
                std::printf("fd2x86: menu action: %s\n",
                            menuActionName(action));
                if (!dumpPath.empty()) {
                    if (!writePpm(dumpPath, rgb.data(), Framebuffer::kWidth,
                                  Framebuffer::kHeight))
                        return 1;
                    std::printf("fd2x86: dumped 320x200 RGB frame to %s\n",
                                dumpPath.c_str());
                }
                std::printf("fd2x86: ok (--menu-sequence)\n");
                return 0;
            }
        }
        // Sequence ended without a confirm: fall through to --dump-frame /
        // window with the final selection (unless --no-window).
        if (!dumpPath.empty()) {
            if (!writePpm(dumpPath, rgb.data(), Framebuffer::kWidth,
                          Framebuffer::kHeight))
                return 1;
            std::printf("fd2x86: dumped 320x200 RGB frame to %s\n",
                        dumpPath.c_str());
        }
        if (noWindow) {
            std::printf("fd2x86: ok (--menu-sequence, --no-window)\n");
            return 0;
        }
    } else if (!dumpPath.empty()) {
        if (!writePpm(dumpPath, rgb.data(), Framebuffer::kWidth,
                      Framebuffer::kHeight))
            return 1;
        std::printf("fd2x86: dumped 320x200 RGB frame to %s\n",
                    dumpPath.c_str());
    }

    if (noWindow) {
        std::printf("fd2x86: ok (--no-window)\n");
        return 0;
    }

    // --- SDL2 window: 640x400 (2x integer scale), vsync present.
    if (SDL_Init(SDL_INIT_VIDEO) != 0) {
        std::fprintf(stderr, "fd2x86: SDL_Init failed: %s\n", SDL_GetError());
        return 1;
    }
    std::printf("fd2x86: SDL %d.%d.%d initialised\n", SDL_MAJOR_VERSION,
                SDL_MINOR_VERSION, SDL_PATCHLEVEL);
    SDL_SetHint(SDL_HINT_RENDER_SCALE_QUALITY, "nearest");
    SDL_Window* window = SDL_CreateWindow(
        "FD2 (native port) - title", SDL_WINDOWPOS_CENTERED,
        SDL_WINDOWPOS_CENTERED, 640, 400, SDL_WINDOW_SHOWN);
    if (!window) {
        std::fprintf(stderr, "fd2x86: SDL_CreateWindow failed: %s\n",
                     SDL_GetError());
        SDL_Quit();
        return 1;
    }
    SDL_Renderer* renderer = SDL_CreateRenderer(
        window, -1, SDL_RENDERER_ACCELERATED | SDL_RENDERER_PRESENTVSYNC);
    if (!renderer) {
        // Fall back to a software renderer (still vsync if available).
        renderer = SDL_CreateRenderer(window, -1, SDL_RENDERER_SOFTWARE);
    }
    if (!renderer) {
        std::fprintf(stderr, "fd2x86: SDL_CreateRenderer failed: %s\n",
                     SDL_GetError());
        SDL_DestroyWindow(window);
        SDL_Quit();
        return 1;
    }
    SDL_Texture* texture = SDL_CreateTexture(
        renderer, SDL_PIXELFORMAT_RGBA32, SDL_TEXTUREACCESS_STREAMING,
        Framebuffer::kWidth, Framebuffer::kHeight);
    if (!texture) {
        std::fprintf(stderr, "fd2x86: SDL_CreateTexture failed: %s\n",
                     SDL_GetError());
        SDL_DestroyRenderer(renderer);
        SDL_DestroyWindow(window);
        SDL_Quit();
        return 1;
    }

    PaletteCycler cycler;
    auto uploadTexture = [&]() {
        fb.toRgb(palette, rgb.data());
        void* pixels = nullptr;
        int pitch = 0;
        if (SDL_LockTexture(texture, nullptr, &pixels, &pitch) != 0) return;
        // Convert RGB24 to RGBA32 row by row (pitch may exceed 320*4).
        const std::uint8_t* src = rgb.data();
        for (int y = 0; y < Framebuffer::kHeight; ++y) {
            std::uint8_t* dst =
                static_cast<std::uint8_t*>(pixels) + y * pitch;
            for (int x = 0; x < Framebuffer::kWidth; ++x) {
                dst[x * 4 + 0] = src[(y * Framebuffer::kWidth + x) * 3 + 0];
                dst[x * 4 + 1] = src[(y * Framebuffer::kWidth + x) * 3 + 1];
                dst[x * 4 + 2] = src[(y * Framebuffer::kWidth + x) * 3 + 2];
                dst[x * 4 + 3] = 255;
            }
        }
        SDL_UnlockTexture(texture);
    };
    uploadTexture();

    std::printf("fd2x86: window 640x400 open (palette cycle %s)\n",
                paletteCycle ? "enabled" : "disabled");
    // F8: title music, FDMUS entry 18, loop forever (play_music(0x12, 0)
    // in the original's main, before the title menu). The port has no
    // intro animation, so the music starts with the title screen.
    AudioEngine titleAudio;
    if (!noAudio) {
        std::string aerr;
        if (titleAudio.init(dataDir, aerr)) {
            if (!titleAudio.playMusic(kTitleMusicId, 0, aerr))
                std::fprintf(stderr, "fd2x86: title music failed: %s\n",
                             aerr.c_str());
        } else {
            std::fprintf(stderr, "fd2x86: audio init failed: %s\n",
                         aerr.c_str());
        }
    }
    std::uint32_t startTicks = SDL_GetTicks();
    bool running = true;
    MenuAction finalAction = MenuAction::None;
    while (running) {
        SDL_Event ev;
        while (SDL_PollEvent(&ev)) {
            if (ev.type == SDL_QUIT) running = false;
            if (ev.type == SDL_KEYDOWN && !ev.key.repeat) {
                MenuAction action = MenuAction::None;
                int prevSelected = menu.selected;
                switch (ev.key.keysym.sym) {
                    case SDLK_DOWN:
                        action = applyMenuKey(menu, "Down");
                        break;
                    case SDLK_UP:
                        action = applyMenuKey(menu, "Up");
                        break;
                    case SDLK_RETURN:
                    case SDLK_KP_ENTER:
                        action = applyMenuKey(menu, "Return");
                        break;
                    case SDLK_SPACE:
                        action = applyMenuKey(menu, "Space");
                        break;
                    default:
                        // Escape, letters, Left/Right: no-op (original).
                        break;
                }
                // F8: title menu navigation click = FDOTHER entry-31
                // sample 7 (verified by correlation against the original:
                // NCC 0.739 @11025 Hz at the Down presses; see
                // F8-ANALYSIS.md). Only when the selection changed.
                if (action == MenuAction::None &&
                    menu.selected != prevSelected) {
                    titleAudio.playSfx(7, 1);
                }
                if (action == MenuAction::None) {
                    // Selection may have changed; recompose.
                    recompose();
                    uploadTexture();
                } else {
                    finalAction = action;
                    running = false;
                }
            }
        }
        if (quitAfterMs > 0 &&
            SDL_GetTicks() - startTicks >= static_cast<std::uint32_t>(quitAfterMs))
            running = false;
        if (paletteCycle) {
            // Tick unit: SDL ticks / 55 (~18.2 Hz, DOS timer rate).
            // Unit is an assumption; see image.h PaletteCycler note.
            if (cycler.tick(SDL_GetTicks() / 55, palette)) uploadTexture();
        }
        SDL_RenderClear(renderer);
        SDL_RenderCopy(renderer, texture, nullptr, nullptr);
        SDL_RenderPresent(renderer);
        SDL_Delay(16);
    }

    if (finalAction == MenuAction::Start) {
        // START (new game): stop the title music (the original stops
        // it here, play_music(-1), before dispatching), play the
        // opening walk (hero up 76 px, then idle until the ~7.8 s
        // dialogue mark), then the opening dialogue in this window,
        // then enter map 3.
        titleAudio.stopMusic();
        std::printf("fd2x86: menu action: START (new game)\n");
        auto closeTitle = [&]() {
            SDL_DestroyTexture(texture);
            SDL_DestroyRenderer(renderer);
            SDL_DestroyWindow(window);
            titleAudio.shutdown();
            SDL_Quit();
        };
        HeroPose pose;
        int walk = playOpeningWalk(dataDir, fdother, renderer, texture,
                                   fb, palette, uploadTexture, pose);
        if (walk == 2) {
            closeTitle();
            std::printf("fd2x86: ok (walk aborted)\n");
            return 0;
        }
        if (walk != 0) {
            // walk == 1: data load error, message already printed.
            closeTitle();
            return 1;
        }
        int dlg = playOpeningDialogue(dataDir, fdother, renderer, texture,
                                      fb, palette, uploadTexture, pose);
        closeTitle();
        if (dlg == 0) {
            MapModeArgs args;
            args.dataDir = dataDir;
            args.mapIndex = 3;
            args.spritesEnabled = true;
            args.animateSprites = true;
            args.noAudio = noAudio;
            args.quitAfterMs = quitAfterMs;
            return runMapMode(args);
        }
        if (dlg == 2) {
            std::printf("fd2x86: ok (dialogue aborted)\n");
            return 0;
        }
        // dlg == 1: data load error, message already printed.
        return 1;
    }
    if (finalAction != MenuAction::None) {
        // LOAD/CONTINUE: still not wired; print and exit as before.
        // F8: the original stops the music here (play_music(-1)).
        titleAudio.stopMusic();
        std::printf("fd2x86: menu action: %s\n",
                    menuActionName(finalAction));
    }
    if (!dumpPath.empty() && menuSequence.empty()) {
        // (With --menu-sequence the dump was already written above.)
        if (!writePpm(dumpPath, rgb.data(), Framebuffer::kWidth,
                      Framebuffer::kHeight))
            return 1;
        std::printf("fd2x86: dumped 320x200 RGB frame to %s\n",
                    dumpPath.c_str());
    }

    SDL_DestroyTexture(texture);
    SDL_DestroyRenderer(renderer);
    SDL_DestroyWindow(window);
    titleAudio.shutdown();
    SDL_Quit();
    std::printf("fd2x86: ok\n");
    return 0;
}
