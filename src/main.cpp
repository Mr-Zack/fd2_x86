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
//   (hero walks up the red-carpet hall, map 32, then idles until the
//   dialogue starts at ~9 s -- see playOpeningWalk()), then the full
//   opening dialogue chain (e33 -> e32 -> e1 s0-s2, see
//   playOpeningDialogue()), which ends at the battle trigger (T5
//   scope) and exits; the port does NOT enter map 3 after the
//   opening (map 3 is the CONTINUE destination). T5 (2026-12-03):
//   after the dialogue the port hard-cuts to the first battle
//   (map 00, 7 units, camera (0,312), cursor (7,14), HUD after ~2 s)
//   in the same window -- see runOpeningBattle().
//   LOAD and CONTINUE are still NOT wired and exit after printing.
//   T2 (2026-12-03): the hall background is FDFIELD map 32 (T1
//   located it; F4-ANALYSIS §5's exclusion is withdrawn -- see
//   verification/opening-script/SCRIPT.md). The walk and the s0
//   dialogue play over map 32 with the T1-measured cameras.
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
#include "dato.h"
#include "dialogue_bg.inc"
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
                 "T5: --map 0 --sprites --battle --battle-scenario opening "
                 "loads the first battle (map 00, 7 units, camera "
                 "(0,312), cursor (7,14)); the HUD starts hidden (the "
                 "live window shows it ~2 s after the cut-in). "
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
// window, over the map-32 hall with the T1-measured per-page cameras
// (b0 -> 476, b1/b3/b4 -> 92, b2/b5 -> 356) and the hall guards, with
// the existing DialogPlayer typewriter: one glyph per 45 ms;
// Return/Space completes the current block instantly, or advances
// when the block is already complete; 0xFFFD pauses resume on
// Return/Space. The hero's opening walk is NOT reproduced here.
// Returns 0 = played through, 1 = data load error (message printed),
// 2 = user closed the window mid-dialogue.
// Cutscene hero pose: screen position (icon top-left in the 320x200
// frame) + fixed FDICON index. The opening walk hands its end pose
// to the opening dialogue, so the hero stays where the walk left
// him (top of the scene, back-facing) instead of teleporting
// back to his map tile when the dialogue starts -- the original
// freezes the hero on the idle icon at dialogue start (see
// playOpeningWalk: run1/run2 show icon 7 at b0, the D2 burst shows
// icon 8; the frozen icon is the idle phase at dialogue start).
struct HeroPose {
    int x = 0, y = 0;  // icon top-left, 320x200 frame coordinates
    int icon = 8;      // FDICON index (default; the walk overwrites it)
};

// START opening walk (T2, 2026-12-03; walk geometry verified
// 2026-12-02, F5-ACCEPTANCE §4.5, Run D2 burst; cameras and timing
// from T1, verification/opening-script/SCRIPT.md): after START the
// hero walks up the red-carpet hall (FDFIELD map 32) from map
// (192,1010) -- screen y 198, hair at the bottom edge -- to the
// throne platform at map (192,498), screen (124,22), at 4 px per DOS
// tick (72.8 px/s), back-facing icons 6/7/8 cycling. Camera x is 68;
// camera y = min(812, heroMapY - 22): fixed at 812 while the hero
// climbs the screen (98 -> 22 over 19 ticks, 1.02 s -- the F5
// 19-step / 76 px walk), then tracks him up to 476. At the top he
// idles, back-facing [7,6,7,8] at 5 ticks/phase, until the dialogue
// starts at ~t=9 s (audit R1 note 2: the box appears ~9 s; the
// 12.5-13.4 s figures are the first page's record times) with the
// hero frozen on the idle icon at dialogue start (the shared
// animator's current icon -- run1/run2 show icon 7 at b0, the D2
// burst shows icon 8). The 4 hall guards (upper pair icon base 817,
// lower pair icon base 828) are drawn once the camera pans up far
// enough to show them, animating on the shared phase.
// Return/Space/Escape skip the walk (and the idle wait) straight
// to the dialogue, hero already at the top on the idle icon.
// Returns 0 on completion/skip (poseOut filled), 1 on data load
// error, 2 if the window was closed.
//
// Hall scene (T2): FDFIELD map 32 (entry 96), FDSHAP tileset 64,
// FDOTHER entry-0 palette, FDICON icons. Shared by the opening walk
// and the opening dialogue. The MapView is the cutscene renderer
// (renderCutscene); cursor/HUD/units are NOT used (the hall has
// neither).
struct HallScene {
    FieldMap fmap;
    Tileset tiles;
    IconSet icons;
};

// Dialogue-scene map (T4): loads FDFIELD map g (entry 3g) and its
// FDSHAP tileset (entry 2g) for real map rendering of a dialogue
// backdrop. The caller keeps the FieldMap/Tileset alive while the
// MapView that references them is in use. Returns false on load error.
bool loadDialogueMap(const std::string& dataDir, int mapNumber,
                     FieldMap& fmap, Tileset& tiles) {
    DatArchive field, shap;
    if (!loadArchive(joinPath(dataDir, "FDFIELD.DAT"), field)) return false;
    if (!loadArchive(joinPath(dataDir, "FDSHAP.DAT"), shap)) return false;
    std::string err;
    if (!fmap.load(field, static_cast<std::size_t>(mapNumber * 3), err)) {
        std::fprintf(stderr, "fd2x86: dialogue map %d load failed: %s\n",
                     mapNumber, err.c_str());
        return false;
    }
    if (!tiles.load(shap, static_cast<std::size_t>(mapNumber * 2), err)) {
        std::fprintf(stderr, "fd2x86: dialogue tileset %d load failed: %s\n",
                     mapNumber * 2, err.c_str());
        return false;
    }
    return true;
}

bool loadHallScene(const std::string& dataDir, const DatArchive& fdother,
                   Palette& palette, HallScene& scene) {
    {
        std::string err;
        if (!loadPalette(fdother.entryData(0), fdother.length(0), palette,
                         err)) {
            std::fprintf(stderr, "fd2x86: map palette load failed: %s\n",
                         err.c_str());
            return false;
        }
    }
    DatArchive field, shap;
    if (!loadArchive(joinPath(dataDir, "FDFIELD.DAT"), field)) return false;
    if (!loadArchive(joinPath(dataDir, "FDSHAP.DAT"), shap)) return false;
    {
        std::string err;
        if (!scene.fmap.load(field, 96, err)) {  // map 32
            std::fprintf(stderr, "fd2x86: hall map load failed: %s\n",
                         err.c_str());
            return false;
        }
    }
    {
        std::string err;
        if (!scene.tiles.load(shap, 64, err)) {  // tileset 2*32
            std::fprintf(stderr, "fd2x86: hall tileset load failed: %s\n",
                         err.c_str());
            return false;
        }
        if (scene.tiles.failedFrames() != 0) {
            std::fprintf(stderr,
                         "fd2x86: hall tileset: %d frames failed to "
                         "decode (left blank)\n",
                         scene.tiles.failedFrames());
        }
    }
    {
        std::string err;
        if (!scene.icons.load(joinPath(dataDir, "FDICON.B24"), err)) {
            std::fprintf(stderr, "fd2x86: FDICON load failed: %s\n",
                         err.c_str());
            return false;
        }
    }
    return true;
}

// Hall walk geometry (T2, T1-measured -- see SCRIPT.md scenes 1-2
// and hall_camera.py): hero map x 192 (screen 124 at camera x 68);
// he walks from map y 1010 (screen 198, hair at the bottom edge)
// to map y 498 (throne platform, screen 22); camera y =
// min(812, heroMapY - 22). The 19-step / 76 px screen walk (98 ->
// 22) is ticks 25-44; the entry (bottom edge -> 98) is ticks 0-25;
// the camera-tracking climb (map 834 -> 498) is ticks 44-128.
constexpr int kHallCameraX = 68;
constexpr int kHallCameraTopY = 812;
constexpr int kHallHeroMapX = 192;
constexpr int kHallHeroStartMapY = 1010;
constexpr int kHallHeroEndMapY = 498;

// Hall guards (T2, measured from the original run2 frames -- see
// verification/opening-script/guard_probe.py): upper pair (throne
// platform, map y 498) FDICON base 817, right-facing; lower pair
// (stairs, map y 378) FDICON base 828, front-facing, idle cycle
// [828,827,828,829] (b2 shows 829, b5 shows 828, both runs).
// Map x is the same for both pairs (120 / 288); the hero walks
// between them at map x 192. Icons resolve through the shared
// SpriteAnimator (5 ticks/phase), like every other unit.
struct HallGuard {
    int iconBase;
    int mapX;
    int mapY;
};
constexpr HallGuard kHallUpperGuards[2] = {{817, 120, 498},
                                           {817, 288, 498}};
constexpr HallGuard kHallLowerGuards[2] = {{828, 120, 378},
                                           {828, 288, 378}};
int playOpeningWalk(const std::string& dataDir,
                    const DatArchive& fdother, SDL_Renderer* renderer,
                    SDL_Texture* texture, Framebuffer& fb,
                    Palette& palette,
                    const std::function<void()>& uploadTexture,
                    HeroPose& poseOut) {
    // Walk timing, all in DOS ticks (18.2 Hz; SDL ticks / 55).
    // 4 px/tick from map y 1010 to 498 = 512 px in 128 ticks
    // (7.03 s); the 19-step / 76 px screen walk (98 -> 22) is
    // ticks 25-44, camera fixed at 812. Dialogue at ~9 s after
    // START = 164 ticks (9.01 s).
    constexpr int kWalkPxPerTick = 4;
    constexpr int kWalkTicks = 128;  // (1010 - 498) / 4
    constexpr int kDialogueAtTicks = 164;  // ~9.0 s after START
    // Walk icons cycle 6 -> 7 -> 8 per step (assumption: the record
    // only says the triplet cycles, not the per-step phase; the
    // first step shows icon 6).
    constexpr int kWalkIcons[3] = {6, 7, 8};
    constexpr int kIdleBase = 7;  // idle [7,6,7,8] via SpriteAnimator

    HallScene scene;
    if (!loadHallScene(dataDir, fdother, palette, scene)) return 1;
    MapView view(scene.fmap, scene.tiles, 64);

    // Hero screen position: x is fixed (192 - 68 = 124); y follows
    // the camera (min(812, heroMapY - 22)). The top pose is
    // (124,22); its icon is the idle icon at dialogue start (see
    // below), not the walk's last icon.
    const int heroScreenX = kHallHeroMapX - kHallCameraX;  // 124
    const int heroTopScreenY =
        kHallHeroEndMapY -
        std::min(kHallCameraTopY, kHallHeroEndMapY - 22);  // 22
    // Test hook: FD2X86_WALK_DUMP_DIR -- writes one frame per visual
    // change of the walk + idle (step-NNN.ppm, up to 200), like
    // --dump-steps for map mode. Used by verification/start-flow/
    // measure_walk.py to measure the hero's pixel displacement,
    // icon and camera per tick exactly. Empty (default) = no dumps.
    const char* dumpEnv = std::getenv("FD2X86_WALK_DUMP_DIR");
    const std::string dumpDir = dumpEnv ? dumpEnv : "";
    int dumpCount = 0;
    int lastDumpHeroY = -1;
    int lastDumpIcon = -1;
    std::vector<std::uint8_t> dumpRgb;
    if (!dumpDir.empty()) {
        std::error_code fec;
        std::filesystem::create_directories(dumpDir, fec);
        dumpRgb.resize(static_cast<std::size_t>(Framebuffer::kWidth) *
                       Framebuffer::kHeight * 3);
    }
    // Presents one cutscene frame: the hero (map position + icon)
    // plus the hall guards (upper pair once the camera shows the
    // throne platform; the lower pair is passed too and clipped
    // off-frame by the renderer while the camera is at 476+).
    // Dumps the frame when the hero's position or icon changes.
    auto presentWalk = [&](int heroMapY, int heroIcon) {
        int camY = std::min(kHallCameraTopY, heroMapY - 22);
        MapView::CutsceneSprite sprites[5];
        std::size_t n = 0;
        sprites[n++] = MapView::CutsceneSprite{heroIcon, kHallHeroMapX,
                                               heroMapY};
        for (const HallGuard& g : kHallUpperGuards) {
            sprites[n++] = MapView::CutsceneSprite{
                view.spriteIconIndex(g.iconBase), g.mapX, g.mapY};
        }
        for (const HallGuard& g : kHallLowerGuards) {
            sprites[n++] = MapView::CutsceneSprite{
                view.spriteIconIndex(g.iconBase), g.mapX, g.mapY};
        }
        view.renderCutscene(fb, kHallCameraX, camY, &scene.icons,
                            sprites, n);
        uploadTexture();
        SDL_RenderClear(renderer);
        SDL_RenderCopy(renderer, texture, nullptr, nullptr);
        SDL_RenderPresent(renderer);
        if (!dumpDir.empty() && dumpCount < 200 &&
            (heroMapY != lastDumpHeroY || heroIcon != lastDumpIcon)) {
            lastDumpHeroY = heroMapY;
            lastDumpIcon = heroIcon;
            fb.toRgb(palette, dumpRgb.data());
            char name[32];
            std::snprintf(name, sizeof(name), "step-%03d.ppm",
                          dumpCount);
            writePpm(joinPath(dumpDir, name), dumpRgb.data(),
                     Framebuffer::kWidth, Framebuffer::kHeight);
            ++dumpCount;
        }
    };

    const std::uint32_t t0ms = SDL_GetTicks();
    const std::uint32_t startTick = SDL_GetTicks() / 55;
    std::printf("fd2x86: opening walk: hero map (%d,%d) -> (%d,%d), "
                "512 px, 4 px/tick, icons 6/7/8, camera (68,812->476)\n",
                kHallHeroMapX, kHallHeroStartMapY, kHallHeroMapX,
                kHallHeroEndMapY);
    int heroMapY = kHallHeroStartMapY;
    presentWalk(heroMapY, kWalkIcons[0]);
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
        view.tickSprites(nowTick);
        while (lastTick < nowTick && stepsDone < kWalkTicks) {
            ++lastTick;
            ++stepsDone;
            heroMapY = kHallHeroStartMapY - stepsDone * kWalkPxPerTick;
            presentWalk(heroMapY, kWalkIcons[stepsDone % 3]);
        }
        if (stepsDone >= kWalkTicks) walkDone = true;
        SDL_Delay(16);
    }
    const std::uint32_t walkMs = SDL_GetTicks() - t0ms;
    std::printf("fd2x86: opening walk complete: %d steps, 512 px, %u ms"
                "%s\n",
                stepsDone, walkMs, skipped ? " (skipped)" : "");
    // The dialogue freezes the hero on the idle icon at dialogue
    // start (the shared animator's current icon), not on the walk's
    // last icon: the original's b0 hero is icon 7 in run1/run2 but
    // icon 8 in the D2 burst -- the frozen icon is the idle phase
    // at dialogue start, which varies by run (boot-time phase).
    // The idle loop below updates it again at the dialogue mark.
    poseOut = HeroPose{heroScreenX, heroTopScreenY,
                       view.spriteIconIndex(kIdleBase)};
    if (skipped) {
        std::printf("fd2x86: opening walk skipped, entering dialogue\n");
        return 0;
    }
    // Idle at the top until the dialogue mark (~9 s after START).
    // Hero icon follows the shared animator with base 7, i.e.
    // [7,6,7,8] at 5 ticks/phase; the guards idle-animate too.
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
        presentWalk(kHallHeroEndMapY, view.spriteIconIndex(kIdleBase));
        SDL_Delay(16);
    }
    const std::uint32_t totalMs = SDL_GetTicks() - t0ms;
    poseOut.icon = view.spriteIconIndex(kIdleBase);
    std::printf("fd2x86: opening walk: hero at top (%d,%d) on icon %d, "
                "dialogue at %u ms%s\n",
                heroScreenX, heroTopScreenY, poseOut.icon, totalMs,
                skipped ? " (skipped)" : "");
    return 0;
}

// --- T3 full opening dialogue chain (2026-12-03) -----------------
// Replaces the T2 s0-only playOpeningDialogue. Plays the whole opening
// chain per verification/opening-script/SCRIPT.md:
//   e33 s0 (hall, map 32, per-page cameras) -> stairs walk (hard cut,
//   hero walks up ~32 px, camera pans to (68,92)) -> e33 s1 (stairs,
//   map 32, fixed camera (68,92)) -> fade through black (~11 s, the
//   only fade in the opening) -> e33 s2-s5 (wild field) -> hard cut
//   -> e32 s0-s2 (forest A) -> e32 s3 (forest C) -> e32 s4-s9
//   (forest B; s10's 3 blocks are never displayed by the original,
//   so they are skipped) -> night walk (~11 s dark forest hold)
//   -> e1 s0 (rest point) -> e1 s1 (bandits A) -> e1 s2 (bandits B)
//   -> battle trigger (the hard cut to the first battle; the battle
//   itself is T5 scope, so the chain ends here and main() exits).
// Portraits: DATO.DAT chunk 0 (FUN_0004ec66 RLE), wired per block
// via the (entry, header, speaker) table below. Typewriter: ~11
// glyphs/s (90 ms/glyph, d2 burst measured); Return/Space advances.
// No cursor box and no HUD during any dialogue (the dialogue path
// never enters map mode; renderCutscene / the image backdrops draw
// neither). The hall/stairs background is FDFIELD map 32 (T2); the
// wild/forest/rest-point backgrounds are screenshot-derived
// (src/dialogue_bg.inc, composite_bg.py) -- the map IDs are still
// UNLOCATED (T1 item 1) and the palette-cycling shimmer is frozen.
// Returns 0 = chain played through (battle trigger), 1 = data load
// error (message printed), 2 = user closed the window mid-dialogue.

// (FDTXT entry, header, speaker) -> DATO portrait entry. Measured
// from the original (verification/opening-script/
// speaker-portrait-map.json): 20 pairs, 100% consistent across all
// 117 pages, 0 disagreements. The speaker byte is a character-table
// index whose meaning is per-FDTXT-entry, so the entry is part of
// the key; (header, speaker) alone has split votes.
// Portraits: 0 hero, 4 friend, 9 red-haired girl, 30 white-helmeted
// attendant, 48 king, 66 queen, 96 masked bandit.
struct OpeningPortrait {
    int entry;
    std::uint16_t header;
    std::uint16_t speaker;
    int dato;
};
constexpr OpeningPortrait kOpeningPortraits[] = {
    {1, 0xFFED, 9, 96},  {1, 0xFFED, 10, 96}, {1, 0xFFED, 11, 96},
    {1, 0xFFEE, 0, 0},   {1, 0xFFEE, 4, 4},   {1, 0xFFEE, 9, 9},
    {1, 0xFFEF, 4, 4},   {1, 0xFFEF, 9, 9},   {1, 0xFFEF, 30, 30},
    {32, 0xFFEC, 0, 0},  {32, 0xFFEC, 1, 4},  {32, 0xFFED, 1, 4},
    {32, 0xFFED, 3, 30}, {32, 0xFFED, 4, 9},
    {33, 0xFFEC, 3, 0},  {33, 0xFFED, 0, 48}, {33, 0xFFED, 1, 66},
    {33, 0xFFED, 3, 0},  {33, 0xFFED, 4, 4},  {33, 0xFFEE, 0, 0},
};

int openingPortraitEntry(int entry, std::uint16_t header,
                         std::uint16_t speaker) {
    for (const OpeningPortrait& p : kOpeningPortraits) {
        if (p.entry == entry && p.header == header &&
            p.speaker == speaker)
            return p.dato;
    }
    return -1;
}

// Dialogue box side from the block header (FUN_00015f84): 0xFFEE /
// 0xFFEC = bottom box (portrait bottom-left, mirrored); 0xFFEF /
// 0xFFED = top box (portrait top-right, forward). The T2 code only
// treated 0xFFEE as bottom, which misplaces every 0xFFEC block
// (e33 s2+ and e32/e1 use 0xFFEC for bottom-box lines).
DialogSide dialogueSide(std::uint16_t header) {
    return (header == 0xFFEC || header == 0xFFEE) ? DialogSide::Bottom
                                                  : DialogSide::Top;
}

// Typewriter interval (ms/glyph). The original types ~11 glyphs/s
// (d2 burst, verification/opening-script/d2_walk.log: 11 glyphs in
// 12 frames at ~90 ms/frame, frames 96-108). Overridable with
// FD2X86_TYPE_MS for testing (the comparison driver uses a fast
// interval to step through the chain; the real-time timing run uses
// the default 90).
int dialogueTypeIntervalMs() {
    const char* env = std::getenv("FD2X86_TYPE_MS");
    if (env != nullptr && env[0] != '\0') {
        int v = std::atoi(env);
        if (v > 0) return v;
    }
    return 90;
}

// Backdrop drawer: draws the scene background for block bi into fb
// (no dialogue box, no cursor, no HUD).
using BackdropFn = std::function<void(Framebuffer&, std::size_t)>;

// Plays all blocks of one FDTXT sub over a backdrop.
// drawBackdrop(fb, bi) draws the background for block bi.
// backdropChanged(), when set, is called each frame and returns true
// when the backdrop needs a re-present (map-32 guard idle phase);
// pass an empty function for static (image) backdrops.
// Returns 0 = played through, 1 = data error, 2 = window closed.
int playDialogueSub(const FdText& text, const FontTable& font,
                    DatoPortraits& portraits, int entry, int sub,
                    const BackdropFn& drawBackdrop,
                    const std::function<bool()>& backdropChanged,
                    SDL_Renderer* renderer, SDL_Texture* texture,
                    Framebuffer& fb,
                    const std::function<void()>& uploadTexture,
                    int typeMs) {
    std::vector<TextBlock> blocks;
    {
        std::string err;
        if (!text.parseSub(static_cast<std::size_t>(entry),
                           static_cast<std::size_t>(sub), blocks, err)) {
            std::fprintf(stderr,
                         "fd2x86: dialogue parse failed (entry %d sub "
                         "%d): %s\n",
                         entry, sub, err.c_str());
            return 1;
        }
    }
    std::printf("fd2x86: dialogue entry %d sub %d: %zu blocks\n", entry,
                sub, blocks.size());
    for (std::size_t bi = 0; bi < blocks.size(); ++bi) {
        const TextBlock& blk = blocks[bi];
        DialogSide side = dialogueSide(blk.header);
        DialogPlayer player;
        player.startBlock(blk);
        if (blk.lines.empty() || player.totalGlyphs() == 0) {
            std::printf("fd2x86: dialogue entry %d sub %d block %zu: "
                        "empty, skipped\n",
                        entry, sub, bi + 1);
            continue;
        }
        DialogRenderer drenderer(font, side);
        drenderer.setPaletteIndices(205, 76, 74, 189, 99, 253);
        // Portrait for this block (per the measured table). Top box:
        // forward at (232,5). Bottom box: mirrored, right edge x87,
        // top y115 (spans x8-87, y115-194). A missing table entry is
        // a data error, not a silent no-portrait page.
        int dato = openingPortraitEntry(entry, blk.header, blk.speaker);
        if (dato < 0) {
            std::fprintf(stderr,
                         "fd2x86: dialogue entry %d sub %d block %zu: "
                         "no portrait in the table (header=0x%04x "
                         "speaker=%u)\n",
                         entry, sub, bi + 1, blk.header, blk.speaker);
            return 1;
        }
        const Image* portrait = nullptr;
        {
            std::string err;
            bool ok = (side == DialogSide::Top)
                          ? portraits.portrait(
                                static_cast<std::size_t>(dato), portrait,
                                err)
                          : portraits.portraitFlipped(
                                static_cast<std::size_t>(dato), portrait,
                                err);
            if (!ok) {
                std::fprintf(stderr,
                             "fd2x86: dialogue portrait load failed "
                             "(DATO %d): %s\n",
                             dato, err.c_str());
                return 1;
            }
        }
        if (side == DialogSide::Top)
            drenderer.setPortrait(portrait, 232, 5);
        else
            drenderer.setPortrait(portrait, 8, 115);
        std::printf("fd2x86: dialogue entry %d sub %d block %zu/%zu "
                    "(header=0x%04x speaker=%u, %zu lines, %d glyphs, "
                    "DATO %d %s)\n",
                    entry, sub, bi + 1, blocks.size(), blk.header,
                    blk.speaker, blk.lines.size(), player.totalGlyphs(),
                    dato, side == DialogSide::Top ? "top" : "bottom");
        auto present = [&]() {
            drawBackdrop(fb, bi);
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
                    std::printf("fd2x86: dialogue aborted (window "
                                "closed)\n");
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
                if (now - lastType >= static_cast<std::uint32_t>(typeMs)) {
                    lastType = now;
                    if (player.typeStep()) present();
                }
            }
            // Backdrop animation (map-32 guard idle phase): re-present
            // when the phase advances, even while the player is
            // paused or complete, like the original.
            if (!blockDone && backdropChanged && backdropChanged())
                present();
            SDL_Delay(16);
        }
    }
    return 0;
}

// Stairs walk (SCRIPT.md scene 3, T3): hard cut from the hall
// dialogue (s0 b5) to the stairs at viewport (68,356), hero at map
// (192,466), screen (124,110), icon 6. He walks up the stairs:
// camera fixed at 356 while he climbs the screen (110 -> 22, map
// 466 -> 378, 22 ticks), then the camera pans up with him fixed at
// screen 22 (map 378 -> 186, camera 356 -> 164, 48 ticks), then the
// camera alone pans to (68,92) (hero screen 22 -> 94, 18 ticks), so
// the dialogue starts with him at map (192,186), screen (124,94),
// just below the dialogue box. Guards idle-animate on the shared
// phase throughout. Return/Space/Escape skips the walk (hero placed
// at the top, camera (68,92)). heroEndIcon is set to the shared
// animator's current idle icon (base 7) at the walk end, so the
// stairs dialogue freezes the hero on it, like the hall dialogue
// freezes on the walk-end idle icon.
// Returns 0 = walked/skipped, 1 = data error, 2 = window closed.
int playStairsWalk(const HallScene& scene, MapView& view,
                   SDL_Renderer* renderer, SDL_Texture* texture,
                   Framebuffer& fb,
                   const std::function<void()>& uploadTexture,
                   int& heroEndIcon) {
    constexpr int kStairsCameraX = 68;
    constexpr int kStairsCutCameraY = 356;
    constexpr int kStairsEndCameraY = 92;
    constexpr int kHeroStartMapY = 466;
    constexpr int kHeroScreenWalkEndMapY = 378;  // screen 22 at cam 356
    constexpr int kHeroEndMapY = 186;            // screen 94 at cam 92
    constexpr int kWalkIcons[3] = {6, 7, 8};
    // Phase lengths in DOS ticks (4 px/tick): phase 1 = 22 ticks
    // (466->378), phase 2 = 48 ticks (378->186), phase 3 = 18 ticks
    // (camera-only pan 164->92, 72 px at 4 px/tick).
    constexpr int kPhase1Ticks = 22;
    constexpr int kPhase2Ticks = 48;
    constexpr int kPhase3Ticks = 18;

    auto presentStairs = [&](int heroMapY, int heroIcon, int camY) {
        MapView::CutsceneSprite sprites[5];
        std::size_t n = 0;
        sprites[n++] = MapView::CutsceneSprite{heroIcon, kHallHeroMapX,
                                               heroMapY};
        for (const HallGuard& g : kHallUpperGuards) {
            sprites[n++] = MapView::CutsceneSprite{
                view.spriteIconIndex(g.iconBase), g.mapX, g.mapY};
        }
        for (const HallGuard& g : kHallLowerGuards) {
            sprites[n++] = MapView::CutsceneSprite{
                view.spriteIconIndex(g.iconBase), g.mapX, g.mapY};
        }
        view.renderCutscene(fb, kStairsCameraX, camY, &scene.icons,
                            sprites, n);
        uploadTexture();
        SDL_RenderClear(renderer);
        SDL_RenderCopy(renderer, texture, nullptr, nullptr);
        SDL_RenderPresent(renderer);
    };

    const std::uint32_t t0ms = SDL_GetTicks();
    const std::uint32_t startTick = SDL_GetTicks() / 55;
    std::printf("fd2x86: stairs walk: hard cut to camera (68,356), "
                "hero map (192,466) screen (124,110), then up to map "
                "(192,186) camera (68,92)\n");
    presentStairs(kHeroStartMapY, kWalkIcons[0], kStairsCutCameraY);
    int stepsDone = 0;
    const int totalTicks = kPhase1Ticks + kPhase2Ticks + kPhase3Ticks;
    bool skipped = false;
    bool done = false;
    std::uint32_t lastTick = startTick;
    while (!done) {
        SDL_Event ev;
        while (SDL_PollEvent(&ev)) {
            if (ev.type == SDL_QUIT) {
                std::printf("fd2x86: stairs walk aborted (window "
                            "closed)\n");
                return 2;
            }
            if (ev.type == SDL_KEYDOWN && !ev.key.repeat) {
                if (ev.key.keysym.sym == SDLK_RETURN ||
                    ev.key.keysym.sym == SDLK_KP_ENTER ||
                    ev.key.keysym.sym == SDLK_SPACE ||
                    ev.key.keysym.sym == SDLK_ESCAPE) {
                    skipped = true;
                    done = true;
                }
            }
        }
        if (done) break;
        std::uint32_t nowTick = SDL_GetTicks() / 55;
        view.tickSprites(nowTick);
        while (lastTick < nowTick && stepsDone < totalTicks) {
            ++lastTick;
            ++stepsDone;
            int heroMapY, camY;
            if (stepsDone <= kPhase1Ticks) {
                // Phase 1: camera fixed at 356, hero climbs screen.
                heroMapY = kHeroStartMapY - stepsDone * 4;
                camY = kStairsCutCameraY;
            } else if (stepsDone <= kPhase1Ticks + kPhase2Ticks) {
                // Phase 2: hero fixed at screen 22, camera tracks.
                int p2 = stepsDone - kPhase1Ticks;
                heroMapY = kHeroScreenWalkEndMapY - p2 * 4;
                camY = heroMapY - 22;
            } else {
                // Phase 3: hero fixed at map 186, camera pans to 92.
                int p3 = stepsDone - kPhase1Ticks - kPhase2Ticks;
                heroMapY = kHeroEndMapY;
                camY = (kHeroEndMapY - 22) - p3 * 4;
                if (camY < kStairsEndCameraY) camY = kStairsEndCameraY;
            }
            presentStairs(heroMapY, kWalkIcons[stepsDone % 3], camY);
        }
        if (stepsDone >= totalTicks) done = true;
        SDL_Delay(16);
    }
    std::printf("fd2x86: stairs walk complete: %d ticks, %u ms%s\n",
                stepsDone, SDL_GetTicks() - t0ms,
                skipped ? " (skipped)" : "");
    // Freeze the hero on the shared animator's current idle icon
    // (base 7), the icon the stairs dialogue shows him with.
    heroEndIcon = view.spriteIconIndex(7);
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
    FontTable font;
    {
        std::string err;
        if (!font.load(fdother.entryData(4), fdother.length(4), err)) {
            std::fprintf(stderr, "fd2x86: font load failed: %s\n",
                         err.c_str());
            return 1;
        }
    }
    DatoPortraits portraits;
    {
        std::string err;
        if (!portraits.load(joinPath(dataDir, "DATO.DAT"), err)) {
            std::fprintf(stderr, "fd2x86: DATO load failed: %s\n",
                         err.c_str());
            return 1;
        }
    }
    // (The map palette, FDOTHER entry 0, is loaded by loadHallScene
    // below, replacing the title palette entry 8.)
    HallScene scene;
    if (!loadHallScene(dataDir, fdother, palette, scene)) return 1;
    MapView view(scene.fmap, scene.tiles, 64);
    // T4: real map rendering for the confirmed dialogue viewports.
    // Forest (map 31, entry 93, tileset 62) and rest point (map 0,
    // entry 0, tileset 0). The wild field (map 13), forestA (map 31,
    // different viewport) and e1 s1/s2 (map 0, different viewports)
    // could not be located to a confirming match (best 0.42-0.53,
    // see the T4 log), so those scenes keep their T3 composited
    // backgrounds below.
    FieldMap forestMap, restMap;
    Tileset forestTiles, restTiles;
    if (!loadDialogueMap(dataDir, 31, forestMap, forestTiles)) return 1;
    if (!loadDialogueMap(dataDir, 0, restMap, restTiles)) return 1;
    MapView viewForest(forestMap, forestTiles, 62);
    MapView viewRest(restMap, restTiles, 0);
    const int typeMs = dialogueTypeIntervalMs();
    std::printf("fd2x86: opening dialogue chain: typewriter %d ms/glyph\n",
                typeMs);
    // The stairs dialogue freezes the hero on the idle icon at the
    // stairs-walk end (filled in by playStairsWalk below).
    int stairsHeroIcon = heroPose.icon;
    // Backdrop helpers.
    auto hallBackdrop = [&](Framebuffer& f, std::size_t bi) {
        // e33 s0 per-page cameras (T2, SCRIPT.md scene 2): b0 -> 476,
        // b1/b3/b4 -> 92, b2/b5 -> 356. Sprites: all five (hero +
        // 4 guards); the renderer clips the off-frame ones and the
        // dialogue box covers the hero/guards behind it, which is
        // exactly the T2 per-block selection.
        constexpr int kHallDialogueCamY[6] = {476, 92, 356, 92, 92, 356};
        int camY = kHallDialogueCamY[bi < 6 ? bi : 5];
        const int heroMapX = heroPose.x + kHallCameraX;
        const int heroMapY = heroPose.y + kHallDialogueCamY[0];
        MapView::CutsceneSprite sprites[5];
        std::size_t n = 0;
        sprites[n++] = MapView::CutsceneSprite{heroPose.icon, heroMapX,
                                               heroMapY};
        for (const HallGuard& g : kHallUpperGuards) {
            sprites[n++] = MapView::CutsceneSprite{
                view.spriteIconIndex(g.iconBase), g.mapX, g.mapY};
        }
        for (const HallGuard& g : kHallLowerGuards) {
            sprites[n++] = MapView::CutsceneSprite{
                view.spriteIconIndex(g.iconBase), g.mapX, g.mapY};
        }
        view.renderCutscene(f, kHallCameraX, camY, &scene.icons, sprites,
                            n);
    };
    auto stairsBackdrop = [&](Framebuffer& f, std::size_t) {
        // e33 s1: fixed camera (68,92); the hero stands at map
        // (192,186), screen (124,94), just below the dialogue box,
        // frozen on the idle icon at the stairs-walk end.
        // The 4 guards are at map y378/498, below the viewport, so
        // they are clipped away; passing them is harmless.
        const int heroMapY = 186;
        MapView::CutsceneSprite sprites[5];
        std::size_t n = 0;
        sprites[n++] = MapView::CutsceneSprite{stairsHeroIcon,
                                               kHallHeroMapX, heroMapY};
        for (const HallGuard& g : kHallUpperGuards) {
            sprites[n++] = MapView::CutsceneSprite{
                view.spriteIconIndex(g.iconBase), g.mapX, g.mapY};
        }
        for (const HallGuard& g : kHallLowerGuards) {
            sprites[n++] = MapView::CutsceneSprite{
                view.spriteIconIndex(g.iconBase), g.mapX, g.mapY};
        }
        view.renderCutscene(f, kHallCameraX, 92, &scene.icons, sprites,
                            n);
    };
    auto imageBackdrop = [&](const std::uint8_t* img) {
        return [img](Framebuffer& f, std::size_t) {
            std::memcpy(f.data(), img,
                        static_cast<std::size_t>(Framebuffer::kWidth) *
                            Framebuffer::kHeight);
        };
    };
    // T4: real map rendering for the confirmed dialogue viewports.
    // Forest (map 31) viewport (92,980), confirmed 0.88-0.93 for
    // forestB (s4-s9) and forestC (s3). Sprites measured by diffing
    // the T3 composites against the map render at the viewport and
    // template-matching FDICON (t4_locate_sprites.py); positions are
    // map pixels (icon top-left). The forestB 4th sprite (icon 52)
    // matched at only 135/361 -- low confidence, flagged in the log.
    auto forestBackdrop = [&](const MapView::CutsceneSprite* sprites,
                              std::size_t n) {
        return [&, sprites, n](Framebuffer& f, std::size_t) {
            viewForest.renderCutscene(f, 92, 980, &scene.icons, sprites,
                                      n);
        };
    };
    // forestB (e32 s4-s9): party in a row at map y 1050.
    constexpr MapView::CutsceneSprite kForestBSprites[] = {
        {118, 120, 1050}, {367, 168, 1050}, {1, 192, 1050},
        {52, 216, 1050},
    };
    // forestC (e32 s3): two figures at map x 120.
    constexpr MapView::CutsceneSprite kForestCSprites[] = {
        {360, 120, 1026}, {900, 120, 1050},
    };
    // Rest point (map 0) viewport (92,284), confirmed 0.90 for e1 s0.
    // Sprites measured the same way as the forest ones.
    auto restBackdrop = [&](const MapView::CutsceneSprite* sprites,
                            std::size_t n) {
        return [&, sprites, n](Framebuffer& f, std::size_t) {
            viewRest.renderCutscene(f, 92, 284, &scene.icons, sprites,
                                    n);
        };
    };
    constexpr MapView::CutsceneSprite kRestSprites[] = {
        {0, 168, 330}, {114, 240, 354}, {55, 192, 378},
        {367, 264, 402},
    };
    // Guard idle animation: re-present when the shared phase advances.
    auto guardTick = [&]() {
        return view.tickSprites(SDL_GetTicks() / 55);
    };
    std::function<bool()> noAnim;

    // --- the chain ---
    int rc = 0;
    // 1. Hall dialogue, e33 s0 (6 blocks).
    rc = playDialogueSub(text, font, portraits, 33, 0, hallBackdrop,
                         guardTick, renderer, texture, fb, uploadTexture,
                         typeMs);
    if (rc != 0) return rc;
    // 2. Hard cut to the stairs; the hero walks up to the dialogue.
    rc = playStairsWalk(scene, view, renderer, texture, fb,
                        uploadTexture, stairsHeroIcon);
    if (rc != 0) return rc;
    // 3. Stairs dialogue, e33 s1 (13 blocks).
    rc = playDialogueSub(text, font, portraits, 33, 1, stairsBackdrop,
                         guardTick, renderer, texture, fb, uploadTexture,
                         typeMs);
    if (rc != 0) return rc;
    // 4. Fade through black to the wild field (the only fade in the
    // opening, ~11 s: out ~5 s, hold ~1 s, in ~5 s). The palette is
    // scaled toward black and back; the framebuffer keeps the last
    // stairs frame for the fade-out and is switched to the wild
    // background for the fade-in. The palette is restored after.
    {
        Palette base = palette;
        auto setFade = [&](double factor) {
            for (int i = 0; i < 256; ++i)
                for (int c = 0; c < 3; ++c)
                    palette.rgb[i][c] = static_cast<std::uint8_t>(
                        base.rgb[i][c] * factor + 0.5);
        };
        auto presentFade = [&]() {
            uploadTexture();
            SDL_RenderClear(renderer);
            SDL_RenderCopy(renderer, texture, nullptr, nullptr);
            SDL_RenderPresent(renderer);
        };
        auto fadeWait = [&](int ms) {
            std::uint32_t t0 = SDL_GetTicks();
            while (SDL_GetTicks() - t0 < static_cast<std::uint32_t>(ms)) {
                SDL_Event ev;
                while (SDL_PollEvent(&ev)) {
                    if (ev.type == SDL_QUIT) return false;
                }
                SDL_Delay(16);
            }
            return true;
        };
        std::printf("fd2x86: fade through black (stairs -> wild)\n");
        bool ok = true;
        for (int step = 0; step <= 45 && ok; ++step) {
            setFade(1.0 - step / 45.0);
            presentFade();
            ok = fadeWait(110);
        }
        if (ok) ok = fadeWait(1000);  // hold at black ~1 s
        if (ok) {
            // Switch the framebuffer to the wild background.
            std::memcpy(fb.data(), kDialogueBg_wild,
                        static_cast<std::size_t>(Framebuffer::kWidth) *
                            Framebuffer::kHeight);
            for (int step = 0; step <= 45 && ok; ++step) {
                setFade(step / 45.0);
                presentFade();
                ok = fadeWait(110);
            }
        }
        palette = base;
        if (!ok) {
            std::printf("fd2x86: fade aborted (window closed)\n");
            return 2;
        }
        std::printf("fd2x86: fade complete, wild field\n");
    }
    // 5. Wild (friend) dialogue, e33 s2-s5 (5+4+1+12 blocks).
    // Hard cuts between subs: the backdrop is one wild background.
    for (int sub = 2; sub <= 5 && rc == 0; ++sub) {
        rc = playDialogueSub(text, font, portraits, 33, sub,
                             imageBackdrop(kDialogueBg_wild), noAnim,
                             renderer, texture, fb, uploadTexture,
                             typeMs);
    }
    if (rc != 0) return rc;
    // 6. Hard cut to the forest. e32 s0-s2 use forest A (T3
    // composite -- viewport unconfirmed, T4), s3 uses forest C and
    // s4-s9 use forest B (both real map-31 rendering at the
    // confirmed viewport (92,980)). s10 is never displayed by the
    // original and is skipped.
    {
        struct ForestSub {
            int sub;
            const std::uint8_t* bg;  // null = real map rendering
            const MapView::CutsceneSprite* sprites;
            std::size_t spriteCount;
        };
        const ForestSub kForestSubs[] = {
            {0, kDialogueBg_forestA, nullptr, 0},
            {1, kDialogueBg_forestA, nullptr, 0},
            {2, kDialogueBg_forestA, nullptr, 0},
            {3, nullptr, kForestCSprites, 2},
            {4, nullptr, kForestBSprites, 4},
            {5, nullptr, kForestBSprites, 4},
            {6, nullptr, kForestBSprites, 4},
            {7, nullptr, kForestBSprites, 4},
            {8, nullptr, kForestBSprites, 4},
            {9, nullptr, kForestBSprites, 4},
        };
        for (const ForestSub& fs : kForestSubs) {
            std::function<void(Framebuffer&, std::size_t)> backdrop =
                fs.bg != nullptr
                    ? std::function<void(Framebuffer&, std::size_t)>(
                          imageBackdrop(fs.bg))
                    : std::function<void(Framebuffer&, std::size_t)>(
                          forestBackdrop(fs.sprites, fs.spriteCount));
            rc = playDialogueSub(text, font, portraits, 32, fs.sub,
                                 backdrop, noAnim, renderer, texture, fb,
                                 uploadTexture, typeMs);
            if (rc != 0) return rc;
        }
    }
    // 7. Night walk (SCRIPT.md scene 9): ~11 s of dark forest, 4
    // figures walking. The port holds the forest-B background (the 4
    // figures are baked into it at their s9 positions) darkened to
    // ~50% via the palette (T3 audit R1: the original's night frames
    // average 31-37 vs daytime forest 62.6, i.e. ~50%, not the 25%
    // the T3 log assumed); the walking animation itself is not
    // reproduced (the 4 sprites' movements were not measured in T1)
    // -- documented as a simplification in the T3 log.
    {
        Palette base = palette;
        for (int i = 0; i < 256; ++i)
            for (int c = 0; c < 3; ++c)
                palette.rgb[i][c] =
                    static_cast<std::uint8_t>(base.rgb[i][c] * 0.5 +
                                              0.5);
        std::memcpy(fb.data(), kDialogueBg_forestB,
                    static_cast<std::size_t>(Framebuffer::kWidth) *
                        Framebuffer::kHeight);
        uploadTexture();
        SDL_RenderClear(renderer);
        SDL_RenderCopy(renderer, texture, nullptr, nullptr);
        SDL_RenderPresent(renderer);
        std::printf("fd2x86: night walk (dark forest hold, ~11 s)\n");
        bool ok = true;
        std::uint32_t t0 = SDL_GetTicks();
        while (ok && SDL_GetTicks() - t0 < 11000) {
            SDL_Event ev;
            while (SDL_PollEvent(&ev)) {
                if (ev.type == SDL_QUIT) ok = false;
            }
            SDL_Delay(16);
        }
        palette = base;
        if (!ok) {
            std::printf("fd2x86: night walk aborted (window closed)\n");
            return 2;
        }
    }
    // 8. Rest point, e1 s0 (5 blocks). Real map-0 rendering at the
    // confirmed viewport (92,284); e1 s1/s2 keep their T3 composites
    // (viewports unconfirmed, T4).
    rc = playDialogueSub(text, font, portraits, 1, 0,
                         restBackdrop(kRestSprites, 4), noAnim, renderer,
                         texture, fb, uploadTexture, typeMs);
    if (rc != 0) return rc;
    // 9. Bandits, e1 s1 (2 blocks) then e1 s2 (12 blocks).
    rc = playDialogueSub(text, font, portraits, 1, 1,
                         imageBackdrop(kDialogueBg_e1s1), noAnim,
                         renderer, texture, fb, uploadTexture, typeMs);
    if (rc != 0) return rc;
    rc = playDialogueSub(text, font, portraits, 1, 2,
                         imageBackdrop(kDialogueBg_e1s2), noAnim,
                         renderer, texture, fb, uploadTexture, typeMs);
    if (rc != 0) return rc;
    // 10. Battle trigger: e1 s2 b11 ends the chain; the original
    // hard-cuts to the first battle (7 units). The battle setup for
    // this trigger (map ID, unit positions) is T5 scope, so the
    // chain ends here and main() exits instead of entering map 3.
    std::printf("fd2x86: opening dialogue complete (e33 41 + e32 40 "
                "(s10 skipped) + e1 19 blocks), battle trigger (T5)\n");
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
            } else if (mapIndex == 0 && battleEnabled &&
                       battleScenario == "opening") {
                // T5: the opening battle installs its own 7-unit
                // table on the view (Battle::loadOpeningBattle).
                std::printf("fd2x86: opening battle units (map 0) "
                            "installed by Battle\n");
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
            // T5: --battle also accepts --map 0 with
            // --battle-scenario opening (the first battle); the X3
            // battle stays --map 3 only.
            if (mapIndex != 3 &&
                !(mapIndex == 0 && battleScenario == "opening")) {
                std::fprintf(stderr,
                             "fd2x86: --battle requires --map 3 (or "
                             "--map 0 --battle-scenario opening)\n");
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
                } else if (battleScenario == "opening") {
                    // T5: the first battle (map 00, 7 units, camera
                    // (0,312), cursor (7,14), HUD hidden until the
                    // live window shows it ~2 s after the cut-in).
                    battle->loadOpeningBattle();
                    std::printf("fd2x86: battle scenario opening "
                                "(first battle, map 0, 7 units)\n");
                } else {
                    std::fprintf(stderr,
                                 "fd2x86: unknown --battle-scenario: %s\n",
                                 battleScenario.c_str());
                    return 2;
                }
            }
            std::printf("fd2x86: battle mode (map %d, turn %d)\n",
                        mapIndex, battle->turn());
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

// --- T5: opening battle (first battle, map 00) -----------------------
// Runs in the SAME window the title / opening walk / dialogue used
// (the caller keeps window/renderer/texture/fb/palette alive).
// Called from main() after playOpeningDialogue returns 0, i.e. the
// e1 s2 b11 battle trigger. The original hard-cuts from the last
// dialogue line to the tactical map: no fade, no new window, no
// program exit. The cut-in frame is the map-00 tactical view at
// camera (0,312), cursor on the hero tile (7,14), HUD hidden for
// ~2 s (the original's setup period; keys ignored), then the HUD
// appears and input is accepted. Victory / Defeat prints the result
// and returns 0 (the post-battle story is out of scope for the
// opening goal -- see the T5 log); SDL_QUIT and --quit-after-ms
// also return 0.
int runOpeningBattle(const std::string& dataDir,
                     const DatArchive& fdother, SDL_Window* window,
                     SDL_Renderer* renderer, SDL_Texture* texture,
                     Framebuffer& fb, Palette& palette,
                     const std::function<void()>& uploadTexture,
                     long quitAfterMs) {
    // Map 00 (FDFIELD entry 0) + tileset 0 (FDSHAP entry 0), the map
    // palette (FDOTHER entry 0, reloaded so the battle never inherits
    // a dimmed dialogue palette), the font (FDOTHER entry 4) and the
    // icons (FDICON.B24) -- the same loads runMapMode does for --map.
    DatArchive field;
    if (!loadArchive(joinPath(dataDir, "FDFIELD.DAT"), field)) return 1;
    DatArchive shap;
    if (!loadArchive(joinPath(dataDir, "FDSHAP.DAT"), shap)) return 1;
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
    FieldMap fmap;
    {
        std::string err;
        if (!fmap.load(field, 0, err)) {
            std::fprintf(stderr, "fd2x86: map 0 load failed: %s\n",
                         err.c_str());
            return 1;
        }
    }
    Tileset tiles;
    {
        std::string err;
        if (!tiles.load(shap, 0, err)) {
            std::fprintf(stderr, "fd2x86: tileset 0 load failed: %s\n",
                         err.c_str());
            return 1;
        }
    }
    std::printf("fd2x86: opening battle: map 0: %dx%d tiles, tileset 0: "
                "%zu frames (%d failed decode, left blank)\n",
                fmap.width(), fmap.height(), tiles.count(),
                tiles.failedFrames());
    IconSet icons;
    {
        std::string err;
        if (!icons.load(joinPath(dataDir, "FDICON.B24"), err)) {
            std::fprintf(stderr, "fd2x86: FDICON load failed: %s\n",
                         err.c_str());
            return 1;
        }
    }
    std::printf("fd2x86: FDICON.B24 loaded: %zu icons (%d failed decode, "
                "left blank)\n",
                icons.count(), icons.failedIcons());
    FontTable battleFont;
    {
        std::string err;
        if (!battleFont.load(fdother.entryData(4), fdother.length(4),
                             err)) {
            std::fprintf(stderr, "fd2x86: font load failed: %s\n",
                         err.c_str());
            return 1;
        }
    }
    MapView view(fmap, tiles, 0);
    Battle battle(view, battleFont, &icons);
    // F7 combat: terrain categories (FDSHAP.DAT entry 7, 1200 bytes
    // = 300 x 4; byte 1 of each record is the movement category).
    {
        const std::uint8_t* e7 = shap.entryData(7);
        std::size_t len7 = shap.length(7);
        if (e7 != nullptr && len7 >= 1200) {
            std::vector<std::uint8_t> cats;
            cats.reserve(300);
            for (int i = 0; i < 300; ++i)
                cats.push_back(e7[static_cast<std::size_t>(i) * 4 + 1]);
            battle.setTerrainCategories(cats);
            std::printf("fd2x86: terrain categories (FDSHAP entry 7) "
                        "loaded\n");
        } else {
            std::fprintf(stderr,
                         "fd2x86: warning: FDSHAP entry 7 missing/short; "
                         "using frame-range fallback for terrain "
                         "categories\n");
        }
    }
    battle.loadOpeningBattle();
    std::printf("fd2x86: opening battle loaded (map 0, 7 units, camera "
                "(0,312), cursor (7,14), HUD delayed ~2 s)\n");
    SDL_SetWindowTitle(window, "FD2 (native port) - battle");
    // Battle music: the map-0 entry of the F8 map-music table, the
    // same choice runMapMode makes for a map-0 window. Whether the
    // original plays a separate battle theme here is UNVERIFIED.
    AudioEngine battleAudio;
    {
        std::string aerr;
        if (battleAudio.init(dataDir, aerr)) {
            if (!battleAudio.playMusic(kMapMusic[0], 0, aerr))
                std::fprintf(stderr, "fd2x86: battle music failed: %s\n",
                             aerr.c_str());
        } else {
            std::fprintf(stderr, "fd2x86: audio init failed: %s\n",
                         aerr.c_str());
        }
    }
    auto renderFrame = [&]() {
        battle.render(fb);
        uploadTexture();
    };
    renderFrame();
    const std::uint32_t battleStart = SDL_GetTicks();
    bool hudShown = false;
    bool running = true;
    int stepNo = 0;
    while (running) {
        // R3 (T5 audit): HUD cut-in delay. The T1 "re-measured ~5 s"
        // claim was overturned by the audit's clean re-measurement:
        // the original's HUD appears 1.89 s after the trigger
        // (bare field at 0.42 s, HUD at 1.89 s; audit orig2). The
        // delay is ~2 s now; keys are ignored until then (the
        // original's setup period).
        if (!hudShown &&
            SDL_GetTicks() - battleStart >= 2000) {
            battle.setHudVisible(true);
            hudShown = true;
            renderFrame();
            std::printf("fd2x86: battle HUD shown (~2 s after cut-in)\n");
        }
        // R2 (T5 audit): feed the battle the clock and let a
        // post-march auto-enemy-phase fire (~5.4 s after a march,
        // ENEMY PHASE banner). Render + trace when it fires.
        battle.noteTick(SDL_GetTicks());
        {
            BattleState before = battle.state();
            battle.maybeAutoEnemyPhase();
            if (battle.state() != before) {
                renderFrame();
                std::printf("fd2x86: battle auto enemy phase "
                            "(~5.4 s after march, ENEMY PHASE banner)\n");
            }
        }
        SDL_Event ev;
        while (SDL_PollEvent(&ev)) {
            if (ev.type == SDL_QUIT) running = false;
            if (ev.type == SDL_KEYDOWN && !ev.key.repeat) {
                if (!hudShown) continue;  // setup period: ignore keys
                std::string key;
                switch (ev.key.keysym.sym) {
                    case SDLK_UP: key = "Up"; break;
                    case SDLK_DOWN: key = "Down"; break;
                    case SDLK_LEFT: key = "Left"; break;
                    case SDLK_RIGHT: key = "Right"; break;
                    case SDLK_RETURN: key = "Return"; break;
                    case SDLK_SPACE: key = "Space"; break;
                    case SDLK_ESCAPE: key = "Escape"; break;
                    default: break;
                }
                if (!key.empty()) {
                    std::string desc = battle.applyKey(key);
                    ++stepNo;
                    renderFrame();
                    TerrainMod t = view.cursorTerrain();
                    std::printf(
                        "fd2x86: battle step %d: key=%s state=%d turn=%d "
                        "cursor=(%d,%d) cam=(%d,%d) hud=%s A=%+d D=%+d %s\n",
                        stepNo, key.c_str(),
                        static_cast<int>(battle.state()), battle.turn(),
                        view.cursorX(), view.cursorY(), view.cameraX(),
                        view.cameraY(), view.hudOnRight() ? "R" : "L",
                        t.attack, t.defence, desc.c_str());
                }
            }
        }
        if (quitAfterMs > 0 &&
            SDL_GetTicks() - battleStart >=
                static_cast<std::uint32_t>(quitAfterMs))
            running = false;
        // Idle animation: advance the shared sprite phase by
        // DOS-timer ticks (SDL_GetTicks()/55, 5 ticks per phase) and
        // re-render on a phase change (same rule as runMapMode).
        if (view.tickSprites(SDL_GetTicks() / 55)) renderFrame();
        SDL_RenderClear(renderer);
        SDL_RenderCopy(renderer, texture, nullptr, nullptr);
        SDL_RenderPresent(renderer);
        SDL_Delay(16);
        if (battle.result() != BattleResult::InProgress) {
            std::printf("fd2x86: battle result: %s\n",
                        battle.result() == BattleResult::Victory
                            ? "VICTORY"
                            : "DEFEAT");
            running = false;
        }
    }
    battleAudio.shutdown();
    std::printf("fd2x86: ok (opening battle)\n");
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
        // opening walk (hero up the map-32 hall, then idle until
        // the ~9 s dialogue mark), then the opening dialogue in
        // this window, then enter map 3.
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
        if (dlg == 0) {
            // T5: the full opening dialogue chain played through to
            // the battle trigger (e1 s2 b11); the original hard-cuts
            // to the first battle there. Enter it in this window
            // (runOpeningBattle reuses window/renderer/texture/fb/
            // palette; closeTitle runs after it returns).
            int bt = runOpeningBattle(dataDir, fdother, window, renderer,
                                      texture, fb, palette, uploadTexture,
                                      quitAfterMs);
            closeTitle();
            if (bt != 0) return bt;
            std::printf("fd2x86: ok (opening complete, battle done)\n");
            return 0;
        }
        closeTitle();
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
