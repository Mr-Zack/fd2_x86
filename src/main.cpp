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

#include <cmath>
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
                 "--battle-scenario opening-s3 loads the T3-end state "
                 "(3 original soldiers dead) so the s3 story event can "
                 "be tested (task 12). "
                 "--battle-scenario opening-t6 loads the T6-start state "
                 "(4 north + s3 reinforcements + SE wave, s6 armed) for "
                 "the north-wave test (task 14). "
                 "--battle-scenario opening-final loads the T7-start "
                 "state (friendlies only, board clear of faction-0) "
                 "for the final-wave + victory test (task 14). "
                 "--battle-scenario opening-agroup loads the T7-start "
                 "state (friendlies + 4 A-group only, waves "
                 "exhausted) for the faction-1 victory test (task "
                 "14). "
                 "--battle-scenario opening-defeat loads the T6-start "
                 "state (friendlies at 5 HP) for the defeat + "
                 "red-sword test (task 14). "
                 "--battle-scenario opening-victory loads the T7-start "
                 "state (friendlies + 1 wounded soldier at 1 HP, waves "
                 "exhausted) for the post-battle s7/s8/s9 test (task "
                 "15). "
                 "--battle-rng-seed N seeds the combat RNG (default 1).\n"
                 "       %s --music N [--music-loop] [--quit-after-ms N]\n"
                 "         F8 audio test: play FDMUS entry N (once, or "
                 "looped with --music-loop).\n"
                 "       %s --sfx N [--quit-after-ms N]\n"
                 "         F8 audio test: play FDOTHER entry-31 sample N "
                 "once.\n"
                 "       %s --play-sub E S [--quit-after-ms N]\n"
                 "         Dialogue test: play FDTXT entry E sub S over a "
                 "plain backdrop and exit (acceptance harness, task 11).\n"
                 "       %s --no-audio\n"
                 "         F8: disable all audio (title/map music off).\n",
                 prog, prog, prog, prog, prog, prog, prog);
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
// Hall royals (fd2-4 task 1, 2026-12-07): the king and queen seated
// on the thrones at the top of the hall (FDFIELD map 32 entry 98
// records 0-1: king char 48 at tile (7,5), queen char 66 at tile
// (10,5)). FDICON indices found by template-matching the original
// s1b2 frame (verification/opening-script/hall-kingqueen/
// kingqueen_probe.py): king 577 (473/473), queen 792 (478/498).
// Map pixels follow the guard convention (tile*24, tile*24-6):
// king (168,114), queen (240,114). They are STATIC (seated), so the
// raw FDICON index is used directly -- NOT spriteIconIndex(), whose
// SpriteAnimator phase offset (+0/-1/0/+1) would wobble them by 1
// icon. The renderer clips them off-frame whenever the camera does
// not show the throne area (walk, s0 top-box pages), so they are
// added to every hall/stairs sprite list unconditionally.
struct HallRoyal {
    int icon;
    int mapX;
    int mapY;
};
constexpr HallRoyal kHallRoyals[2] = {{577, 168, 114},
                                      {792, 240, 114}};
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
        MapView::CutsceneSprite sprites[7];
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
        for (const HallRoyal& r : kHallRoyals) {
            sprites[n++] = MapView::CutsceneSprite{r.icon, r.mapX,
                                                   r.mapY};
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
// speaker-portrait-map.json: 20 pairs, 100% consistent across all
// 117 pages, 0 disagreements; fd2-4 task 11, e1-s3-s11/
// T11-PORTRAITS-A.md + T11-PORTRAITS-B.md: 7 more pairs, each
// measured from original frames by pixel-matching the portrait
// region against all 136 DATO entries). The speaker byte is a
// character-table index whose meaning is per-FDTXT-entry, so the
// entry is part of the key; (header, speaker) alone has split votes.
// Portraits: 0 hero, 4 friend, 9 red-haired girl, 30 white-helmeted
// attendant, 48 king, 66 queen, 96 masked bandit (also s4's two
// bandits, spk 15/16); task 11 adds 3 father, 1 son Haru,
// 97 boss, 68 kingdom-team soldier.
// NOTE: speaker number is NOT the DATO number in general: spk 15/16
// map to DATO 96, not 15/16. Every pair here was measured; do not
// derive a mapping from the speaker number.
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
    {1, 0xFFED, 15, 96}, {1, 0xFFED, 16, 96},
    {1, 0xFFEE, 3, 3},   {1, 0xFFEF, 3, 3},   {1, 0xFFEF, 1, 1},
    {1, 0xFFEF, 97, 97}, {1, 0xFFEF, 68, 68},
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

// Stairs walk (SCRIPT.md scene 3, T3; phase 1 start and phase 3
// corrected fd2-4 task 7, 2026-12-07, dense original capture
// t7_stairs_orig.py, 18 native frames ~0.3 s apart): hard cut from
// the hall dialogue (s0 b5) to the stairs at viewport (68,356),
// hero at map (192,498) -- the s0 position, no teleport -- screen
// (124,142), icon 6. He walks up the stairs: camera fixed at 356
// while he climbs the screen (142 -> 22, map 498 -> 378, 30 ticks),
// then the camera pans up with him fixed at screen 22 (map
// 378 -> 186, camera 356 -> 164, 48 ticks). There is NO phase-3
// camera-only pan: the original cuts directly from the walk (hero
// screen 22, camera 164) to the s1 dialogue (hero map (192,186),
// screen (124,94), camera (68,92), top box up). The dense capture
// shows the hero at screen 22 for ~2.4 s, then at screen 94 WITH
// the box in the next frame 0.29 s later -- no no-box frame at
// screen 94, so a ~1 s phase-3 pan cannot fit. Guards idle-animate
// on the shared phase throughout. Return/Space/Escape skips the
// walk (hero placed at the top, camera (68,92)). heroEndIcon is set
// to the shared animator's current idle icon (base 7) at the walk
// end, so the stairs dialogue freezes the hero on it, like the hall
// dialogue freezes on the walk-end idle icon.
// Returns 0 = walked/skipped, 1 = data error, 2 = window closed.
int playStairsWalk(const HallScene& scene, MapView& view,
                   SDL_Renderer* renderer, SDL_Texture* texture,
                   Framebuffer& fb,
                   const std::function<void()>& uploadTexture,
                   int& heroEndIcon) {
    constexpr int kStairsCameraX = 68;
    constexpr int kStairsCutCameraY = 356;
    constexpr int kStairsEndCameraY = 92;
    constexpr int kHeroStartMapY = 498;
    constexpr int kHeroScreenWalkEndMapY = 378;  // screen 22 at cam 356
    constexpr int kHeroEndMapY = 186;            // screen 94 at cam 92
    constexpr int kWalkIcons[3] = {6, 7, 8};
    // Phase lengths in DOS ticks (4 px/tick): phase 1 = 30 ticks
    // (498->378), phase 2 = 48 ticks (378->186). No phase 3 (task 7):
    // the original cuts directly to the s1 box at camera 92.
    constexpr int kPhase1Ticks = 30;
    constexpr int kPhase2Ticks = 48;

    auto presentStairs = [&](int heroMapY, int heroIcon, int camY) {
        MapView::CutsceneSprite sprites[7];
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
        for (const HallRoyal& r : kHallRoyals) {
            sprites[n++] = MapView::CutsceneSprite{r.icon, r.mapX,
                                                   r.mapY};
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
                "hero map (192,498) screen (124,142), then up to map "
                "(192,186) camera (68,164), cut to (68,92) + s1 box\n");
    presentStairs(kHeroStartMapY, kWalkIcons[0], kStairsCutCameraY);
    int stepsDone = 0;
    const int totalTicks = kPhase1Ticks + kPhase2Ticks;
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
            } else {
                // Phase 2: hero fixed at screen 22, camera tracks.
                int p2 = stepsDone - kPhase1Ticks;
                heroMapY = kHeroScreenWalkEndMapY - p2 * 4;
                camY = heroMapY - 22;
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

// --- Single-sub dialogue test mode (--play-sub ENTRY SUB) --------
// fd2-4 task 11: plays one FDTXT sub over a plain backdrop and exits
// with playDialogueSub's return code (0 = played through,
// 1 = data error, e.g. a missing portrait mapping, 2 = window
// closed). Acceptance-harness only: it exists so a sub whose
// portraits were just mapped (e1 s3–s11) can be verified to play
// without aborting, without running the whole opening chain.
// The map palette (FDOTHER entry 0) is loaded so DATO portraits
// render in the right colours, as in runOpeningBattle.
int playSingleSub(const std::string& dataDir,
                  const DatArchive& fdother, SDL_Renderer* renderer,
                  SDL_Texture* texture, Framebuffer& fb,
                  Palette& palette,
                  const std::function<void()>& uploadTexture, int entry,
                  int sub) {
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
    const int typeMs = dialogueTypeIntervalMs();
    std::printf("fd2x86: play-sub entry %d sub %d: typewriter %d "
                "ms/glyph\n",
                entry, sub, typeMs);
    auto plainBackdrop = [&](Framebuffer& f, std::size_t) {
        f.clear(0);
    };
    return playDialogueSub(text, font, portraits, entry, sub,
                           plainBackdrop, std::function<bool()>{},
                           renderer, texture, fb, uploadTexture, typeMs);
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
        MapView::CutsceneSprite sprites[7];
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
        for (const HallRoyal& r : kHallRoyals) {
            sprites[n++] = MapView::CutsceneSprite{r.icon, r.mapX,
                                                   r.mapY};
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
        // The king and queen (map y114) ARE in the viewport at cam
        // 92 -- visible on bottom-box pages (s1b2), hidden behind
        // the box on top-box pages (fd2-4 task 1).
        const int heroMapY = 186;
        MapView::CutsceneSprite sprites[7];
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
        for (const HallRoyal& r : kHallRoyals) {
            sprites[n++] = MapView::CutsceneSprite{r.icon, r.mapX,
                                                   r.mapY};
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
    // forestB sprite config: an idle base (resolved through the
    // shared SpriteAnimator at render time) plus a map position.
    // A sprite may instead be frozen: iconBase is then used as-is
    // (fd2-4 task 4: the s4 red girl is frozen at icon 900 -- the
    // original shows 900 on every frame of s4b2, at different
    // phases, so there is no bob set for her in s4).
    struct ForestBSprite {
        int iconBase;  // idle base for viewForest.spriteIconIndex()
        int mapX;
        int mapY;
        bool frozen = false;  // true: use iconBase as-is, no bob
    };
    // forestB variant: resolves each figure's icon through the
    // shared SpriteAnimator at render time (idle bob), like the
    // hall guard backdrops do via view.spriteIconIndex(). When
    // freezePerBlock is true (dialogue pages, fd2-4 task 8), the
    // icons are resolved once when a block is first displayed and
    // reused for the whole block -- the original freezes the icons
    // per block (audit s9b1 p089/p090 and s9b5 p094/p095 show
    // identical icons across the two pages of one block, so the
    // freeze unit is the block, not the page). A new block
    // re-samples from the current animator phase, so the set and
    // the phase lock are unchanged (tasks 2/3/4/6). When false
    // (night-walk dark cluster), the icons resolve live every
    // frame, so the cluster keeps bobbing (task 5).
    auto forestBackdropB = [&](const ForestBSprite* sprites,
                              std::size_t n, bool freezePerBlock = false) {
        std::size_t cachedBi = static_cast<std::size_t>(-1);
        std::array<MapView::CutsceneSprite, 4> cached{};
        return [&, sprites, n, freezePerBlock, cachedBi,
                cached](Framebuffer& f, std::size_t bi) mutable {
            if (!freezePerBlock || bi != cachedBi) {
                cachedBi = bi;
                for (std::size_t i = 0; i < n; ++i) {
                    cached[i] = MapView::CutsceneSprite{
                        sprites[i].frozen
                            ? sprites[i].iconBase
                            : viewForest.spriteIconIndex(
                                  sprites[i].iconBase),
                        sprites[i].mapX, sprites[i].mapY};
                }
            }
            viewForest.renderCutscene(f, 92, 980, &scene.icons,
                                      cached.data(), n);
        };
    };
    // forestB (e32 s4-s9): party walking through the forest.
    // The 4 figures idle-bob on the shared phase ([base, base-1,
    // base, base+1], 5 DOS ticks/phase) -- but FROZEN per block
    // (fd2-4 task 8, 2026-12-07): the icons are sampled from the
    // phase when the block is first displayed and held for the
    // whole block, like the original. (Before task 8 they bobbed
    // continuously within the page, task 2.) Bases and positions
    // measured by template-matching the original run2 frames
    // (verification/opening-script/forestb_probe_fast.py +
    // forestb_walk_probe.py; icons rendered in /tmp/forestb-icons.png):
    //   fig1 red girl: base 118, side-facing right, idle 117/118/119
    //     (s6+). In s4-s5 she walks: s4 frozen at 900 (a standing
    //     pose, same side-facing right), s5 walk base 109
    //     [109,108,109,110] (fd2-4 task 4, 2026-12-07;
    //     t3b_timeseries_orig.py + t3b_match_series.py: 40 frames
    //     per page, s4b2 fig1=900 / s5b2 fig1=109 / s5b3 fig1=108,
    //     phase-locked to the hero; the 900 is phase-independent).
    //   fig2 white helm: base 367, front-facing, idle 366/367/368
    //     (s6+). In s4-s5 he walks: walk base 370 [370,369,370,371]
    //     (fd2-4 task 4; same time series: s4b2 fig2=370,
    //     s5b2 fig2=370, s5b3 fig2=369, phase-locked to the hero;
    //     the audit's earlier runs caught 371 at hero phase 3).
    //     In s6 he steps north 1 tile and turns to face north, so his
    //     idle base becomes 361 (north-facing set 360/361/362 --
    //     fd2-4 task 3, 2026-12-07; t3_helm_probe.py: run2 s6 frames
    //     show 361 with hero 4, audit p073/p075/p077 show 360/362/360
    //     with hero 3/5/3 -- exactly the shared-phase idle bob
    //     [361,360,361,362]).
    //   fig3 hero: base 4, side-facing right, idle 3/4/5 in s4-s8;
    //     base 1, front-facing, idle 0/1/2 in s9 (he turns to face
    //     front). The old frozen icon 1 (front) never appears in the
    //     original s4-s8 pages -- that was the facing bug.
    //   fig4: base 52, front-facing, idle 51/52/53.
    // Positions (map pixels, icon top-left), viewport (92,980):
    //   s4/s5/s7/s8: row at map y 1050: (120,1050),(168,1050),
    //     (192,1050),(216,1050). (s4/s5 use their own configs now --
    //     same positions, different walk bases; fd2-4 task 4.)
    //   s6: staggered -- the white helm steps north 1 tile to
    //     (168,1026) and the hero steps west 1 tile to (168,1050),
    //     so both are at screen x76 (one at y46, one at y70).
    //   s9: hero turns front (base 1); fig4 walks south off-screen
    //     and is hidden for the whole sub.
    constexpr ForestBSprite kForestBS4[] = {  // s4: fig1 frozen 900,
        // fig2 walks (base 370); hero/fig4 idle.
        {900, 120, 1050, true}, {370, 168, 1050}, {4, 192, 1050},
        {52, 216, 1050},
    };
    constexpr ForestBSprite kForestBS5[] = {  // s5: fig1 walks
        // (base 109), fig2 walks (base 370); hero/fig4 idle.
        {109, 120, 1050}, {370, 168, 1050}, {4, 192, 1050},
        {52, 216, 1050},
    };
    constexpr ForestBSprite kForestBRow[] = {
        {118, 120, 1050}, {367, 168, 1050}, {4, 192, 1050},
        {52, 216, 1050},
    };
    constexpr ForestBSprite kForestBStagger[] = {  // s6: white helm
        // north 1 tile, facing north (base 361, idle 360/361/362);
        // hero west 1 tile, still side-facing (base 4).
        {118, 120, 1050}, {361, 168, 1026}, {4, 168, 1050},
        {52, 216, 1050},
    };
    constexpr ForestBSprite kForestBS9[] = {  // s9: hero front, fig4 gone
        {118, 120, 1050}, {367, 168, 1050}, {1, 192, 1050},
    };
    // Night-walk dark cluster (fd2-4 task 5): after s9 the scene
    // cuts to the forest at night (same forestB background and
    // viewport (92,980) as s9) with the 4 figures CLUSTERED, not in
    // the s9 row -- measured from the original
    // (t5_nightwalk_orig.py night-00, CCORR 0.98-1.00): fig1 117,
    // fig2 369, hero 0, fig4 52, at screen (60,70),(108,70),
    // (124,78),(99,94). They bob through their sets (fig1 base 118
    // side idle, fig2 base 370 walk, hero base 1 front, fig4 base 52
    // idle), phase-locked. Map = screen + viewport (92,980).
    constexpr ForestBSprite kNightCluster[] = {
        {118, 152, 1050}, {370, 200, 1050}, {1, 216, 1058},
        {52, 191, 1074},
    };
    // forestC (e32 s3): two figures at map x 120. White helm faces
    // north, idle-bobbing (base 361, 360/361/362) -- fd2-4 task 6.
    // The original freezes the icon per block (360 on s3b1, 361 on
    // s3b2 in this run; the opposite in run2 -- the icon is sampled
    // from the phase when the block is displayed, task 4 precedent),
    // so the port samples the same set per block and freezes it
    // (fd2-4 task 8). Red girl frozen at 900 (same as s4).
    constexpr ForestBSprite kForestC[] = {
        {361, 120, 1026}, {900, 120, 1050, true},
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
    // ForestB idle animation: same mechanism, on viewForest's own
    // animator (fd2-4 task 2). The forestB figures idle-bob on the
    // shared phase; the backdrop re-resolves their icons each frame.
    auto forestTick = [&]() {
        return viewForest.tickSprites(SDL_GetTicks() / 55);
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
            const ForestBSprite* bSprites;  // forestB/C, null for bg
            std::size_t bSpriteCount;
        };
        const ForestSub kForestSubs[] = {
            {0, kDialogueBg_forestA, nullptr, 0},
            {1, kDialogueBg_forestA, nullptr, 0},
            {2, kDialogueBg_forestA, nullptr, 0},
            {3, nullptr, kForestC, 2},
            {4, nullptr, kForestBS4, 4},
            {5, nullptr, kForestBS5, 4},
            {6, nullptr, kForestBStagger, 4},
            {7, nullptr, kForestBRow, 4},
            {8, nullptr, kForestBRow, 4},
            {9, nullptr, kForestBS9, 3},
        };
        for (const ForestSub& fs : kForestSubs) {
            std::function<void(Framebuffer&, std::size_t)> backdrop;
            std::function<bool()> tick = noAnim;
            if (fs.bg != nullptr) {
                backdrop = imageBackdrop(fs.bg);
            } else if (fs.bSprites != nullptr) {
                // forestB/C: frozen per block via the shared phase
                // (fd2-4 task 8: sample at block display, freeze
                // within the block; the night walk keeps bobbing).
                backdrop = forestBackdropB(fs.bSprites, fs.bSpriteCount,
                                           true);
                tick = forestTick;
            }
            rc = playDialogueSub(text, font, portraits, 32, fs.sub,
                                 backdrop, tick, renderer, texture, fb,
                                 uploadTexture, typeMs);
            if (rc != 0) return rc;
        }
    }
    // 7. Night walk (SCRIPT.md scene 9) -- fd2-4 task 5. The
    // original is a scripted ~7.4 s sequence, measured frame by
    // frame (t5_nightwalk_orig.py + t5_track_night.py +
    // t5_track_bright.py, 2026-12-07; 14 native frames, ~0.55 s
    // apart, from the Return on s9b7 to the e1 s0 dialogue):
    //   dark forest hold ~0.5 s: forestB background at the s9
    //     viewport, the 4 figures CLUSTERED (kNightCluster) and
    //     bobbing, palette darkened to ~50% (mean 33.3).
    //   fade to black ~1.3 s, black hold ~1.4 s.
    //   fade in ~0.4 s to the rest-point map (map 0, viewport
    //     (92,284), bright, mean ~67).
    //   walk-in ~2.3 s: the 4 figures walk NORTH at ~60 px/s from
    //     below the screen to their rest positions (hero (168,330),
    //     red girl (240,354), friend (192,378), white helm
    //     (264,402)), cycling their north-walk sets through the
    //     shared rest animator (hero base 7 back, red girl base 115
    //     back, friend base 55 front, white helm base 367 front),
    //     phase-locked; they arrive together.
    //   rest ~1.5 s: figures idle at rest; the hero turns to face
    //     front (4 -> 9 -> 5 -> 0, ~0.55 s each) for the dialogue.
    // The old static 11 s dark hold (T3 simplification) is gone.
    {
        // Walk-in lanes: mapX and rest mapY are the rest-point
        // positions (kRestSprites); startY is the mapY at the end
        // of the fade-in, so the figures enter from below the
        // screen and arrive together after ~2.25 s at 60 px/s.
        struct NightWalker {
            int base;    // north-walk idle base (rest animator)
            int mapX;    // constant: straight north
            int restY;   // arrival mapY
            int startY;  // mapY at the end of the fade-in
        };
        constexpr NightWalker kNightWalkers[] = {
            {7, 168, 330, 466},    // hero (back view)
            {115, 240, 354, 489},  // red girl (back view)
            {55, 192, 378, 512},   // friend (front view)
            {367, 264, 402, 536},  // white helm (front view)
        };
        constexpr double kDarkHold = 0.5;    // s
        constexpr double kFadeOut = 1.3;     // s
        constexpr double kBlackHold = 1.4;   // s
        constexpr double kFadeIn = 0.4;      // s
        constexpr double kWalkSpeed = 60.0;  // px/s north
        // The hero's turn after arrival (facing south for the
        // dialogue). Fixed facing-BASE sequence [4,10,4,1]
        // (east, west, east, south), each ~0.55 s; the displayed
        // icon is base + the shared animator's current phase
        // offset, taken live each frame (T9 REA). After the
        // steps the hero stays base 1 (front, phase-dependent
        // icon 0/1/2) into the e1 s0 dialogue.
        constexpr int kHeroTurnBase[] = {4, 10, 4, 1};
        constexpr double kTurnStep = 0.55;  // s per facing
        const double walkStart = kDarkHold + kFadeOut + kBlackHold +
                                 kFadeIn;  // s; walkers at startY
        // Longest walk-in time (all arrive together).
        double walkDur = 0.0;
        for (const NightWalker& w : kNightWalkers)
            walkDur = std::max(
                walkDur, (w.startY - w.restY) / kWalkSpeed);
        const double total = walkStart + walkDur +
                             sizeof(kHeroTurnBase) / sizeof(int) * kTurnStep;
        Palette base = palette;
        auto setFactor = [&](double factor) {
            for (int i = 0; i < 256; ++i)
                for (int c = 0; c < 3; ++c)
                    palette.rgb[i][c] = static_cast<std::uint8_t>(
                        base.rgb[i][c] * factor + 0.5);
        };
        auto present = [&]() {
            uploadTexture();
            SDL_RenderClear(renderer);
            SDL_RenderCopy(renderer, texture, nullptr, nullptr);
            SDL_RenderPresent(renderer);
        };
        std::printf("fd2x86: night walk (scripted, ~%.1f s)\n", total);
        bool ok = true;
        const std::uint32_t t0 = SDL_GetTicks();
        while (ok) {
            const double t = (SDL_GetTicks() - t0) / 1000.0;
            if (t >= total) break;
            // Palette factor by phase.
            double factor;
            if (t < kDarkHold) {
                factor = 0.5;
            } else if (t < kDarkHold + kFadeOut) {
                factor = 0.5 *
                         (1.0 - (t - kDarkHold) / kFadeOut);
            } else if (t < kDarkHold + kFadeOut + kBlackHold) {
                factor = 0.0;
            } else if (t < walkStart) {
                factor = (t - (kDarkHold + kFadeOut + kBlackHold)) /
                         kFadeIn;
            } else {
                factor = 1.0;
            }
            setFactor(factor);
            if (t < kDarkHold + kFadeOut) {
                // Dark forest cluster (bobbing via viewForest).
                forestTick();
                forestBackdropB(kNightCluster, 4)(fb, 0);
            } else {
                // Rest-point map: walk-in, then idle + hero turn.
                const double wt = t - walkStart;  // walk time, s
                viewRest.tickSprites(SDL_GetTicks() / 55);
                MapView::CutsceneSprite sprites[4];
                for (std::size_t i = 0; i < 4; ++i) {
                    const NightWalker& w = kNightWalkers[i];
                    int mapY = w.restY + static_cast<int>(
                        std::max(0.0, (w.startY - w.restY) -
                                          kWalkSpeed * wt));
                    int icon = viewRest.spriteIconIndex(w.base);
                    if (i == 0 && wt >= walkDur) {
                        // Hero has arrived: turn to face front.
                        // Icon = facing base + shared phase offset,
                        // taken live from the animator each frame.
                        const double tt = wt - walkDur;
                        const std::size_t k =
                            static_cast<std::size_t>(tt / kTurnStep);
                        const int base =
                            k < sizeof(kHeroTurnBase) / sizeof(int)
                                ? kHeroTurnBase[k]
                                : 1;
                        icon = viewRest.spriteIconIndex(base);
                    }
                    sprites[i] = MapView::CutsceneSprite{icon, w.mapX,
                                                         mapY};
                }
                viewRest.renderCutscene(fb, 92, 284, &scene.icons,
                                        sprites, 4);
            }
            present();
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
                // T5: the opening battle installs its own 12-unit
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
            // T17-fix (audit NC 4): terrain categories come from the
            // category table of THIS map's tileset, FDSHAP entry
            // (2*mapIndex + 1) -- 1200 bytes = 300 x 4; byte 1 of
            // each record is the movement category. The old code
            // hardcoded entry 7 (tileset 6 / map 3's table), which
            // is only correct for map 3; for map 0 the table is
            // entry 1 (verified: the original's friend blob matches
            // the entry-1 flood, not entry 7; (8,14) is A-05/D+10
            // under entry 1, A+05/D+00 under entry 7).
            {
                std::size_t catEntry =
                    static_cast<std::size_t>(mapIndex) * 2 + 1;
                const std::uint8_t* e7 = shap.entryData(catEntry);
                std::size_t len7 = shap.length(catEntry);
                if (e7 != nullptr && len7 >= 1200) {
                    std::vector<std::uint8_t> cats;
                    cats.reserve(300);
                    for (int i = 0; i < 300; ++i)
                        cats.push_back(e7[static_cast<std::size_t>(i) * 4 + 1]);
                    battle->setTerrainCategories(cats);
                    std::printf("fd2x86: terrain categories "
                                "(FDSHAP entry %zu) loaded\n", catEntry);
                } else {
                    std::fprintf(stderr,
                                 "fd2x86: warning: FDSHAP entry %zu "
                                 "missing/short; using frame-range "
                                 "fallback for terrain categories\n",
                                 catEntry);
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
                                "(first battle, map 0, 12 units)\n");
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
                // T17: scripted keys advance a simulated clock (one
                // blink phase, 165 ms, per key) so the blob remap
                // cycle and the p2 selected-icon blink advance
                // deterministically instead of freezing at step 0.
                // The clock starts at 17 phases (2805 ms): a 3-key
                // sequence then lands on blob step 0 -- the static
                // blob the enemy-status reference was calibrated
                // against -- while a 4-key sequence lands on step 1,
                // so the X3 p2 frame (step-03) shows the base art
                // and the p2up frame (step-04, Up just pressed)
                // shows the sel art, matching the accept_f7 refs.
                std::uint32_t simMs = 2805;
                for (std::size_t k = 0; k < keys.size(); ++k) {
                    std::string desc = battle->applyKey(keys[k]);
                    simMs += 165;
                    battle->noteTick(simMs);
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

// --- fd2-4 task 13: boss full-body cut-in ---------------------------
// FDOTHER.DAT entry 100 (320x200): grey armour + blue trim, dark-red
// background (measured T13-S5-TRIGGER-CUTIN.md §6: background red
// pixel-identical (1.0) to the saved black-knight frame, knight shape
// IoU 0.994). Decoded with the same decoder as the DATO portraits and
// shown with the FDOTHER entry-0 palette (already active for the
// battle). Shown full-screen before the s5 dialogue in the T5 enemy
// phase, after the ENEMY PHASE banner: the audit's order is cut-in ->
// dialogue, and the original shows s5 ~4 s after the banner, the gap
// the cut-in fills. The intro cut-in itself has no saved frame (the
// only behavioural evidence is battle 16's ~24 s window after a T4
// attack), so this placement is the audit's order applied to the
// measured main-mode timing, not a frame-verified position.
// Space/Return advances (the audit's "Return returns to title" is
// unconfirmed, so Return advances here like the rest of the port's
// dialogue). Returns 0 = advanced, 1 = data error, 2 = window closed.
int playBossCutin(const DatArchive& fdother, SDL_Renderer* renderer,
                  SDL_Texture* texture, Framebuffer& fb,
                  const std::function<void()>& uploadTexture) {
    if (fdother.count() <= 100) {
        std::fprintf(stderr,
                     "fd2x86: boss cut-in: FDOTHER.DAT has no entry 100 "
                     "(%zu entries)\n",
                     fdother.count());
        return 1;
    }
    Image img;
    {
        std::string err;
        if (!decodeImage(fdother.entryData(100), fdother.length(100), img,
                         err)) {
            std::fprintf(stderr, "fd2x86: boss cut-in: decode failed: "
                                 "%s\n",
                         err.c_str());
            return 1;
        }
    }
    std::printf("fd2x86: boss cut-in: FDOTHER entry 100 (%dx%d)\n", img.w,
                img.h);
    auto present = [&]() {
        fb.clear(0);
        fb.blit(img, 0, 0);
        uploadTexture();
        SDL_RenderClear(renderer);
        SDL_RenderCopy(renderer, texture, nullptr, nullptr);
        SDL_RenderPresent(renderer);
    };
    present();
    while (true) {
        SDL_Event ev;
        while (SDL_PollEvent(&ev)) {
            if (ev.type == SDL_QUIT) {
                std::printf("fd2x86: boss cut-in aborted (window "
                            "closed)\n");
                return 2;
            }
            if (ev.type == SDL_KEYDOWN && !ev.key.repeat) {
                if (ev.key.keysym.sym == SDLK_RETURN ||
                    ev.key.keysym.sym == SDLK_KP_ENTER ||
                    ev.key.keysym.sym == SDLK_SPACE) {
                    return 0;
                }
            }
        }
        SDL_Delay(16);
    }
}

// --- fd2-4 task 14: defeat transition (red sword light) --------------
// The original's defeat sequence (C-lane T14-REDSWORD-VALUES.md
// §1): after the s5 dialogue + UI pages are drained, the enemy
// phase shows a full-screen animation -- black background, two
// fixed white mist edges, a set of fixed-shape red curved sword
// slashes scrolling vertically, transient blue sweeps / orange
// slashes -- then a full dark-red frame, a pure-red frame, and the
// title screen. It is NOT a stored image (FDOTHER/BG/FDSHAP all
// checked, no hit), so it is drawn here at runtime.
//   * The mist edges are fixed: left band x17-63, right x255-293,
//     full height, wavy, bright grey-white (186,211,239).
//   * The 7 main slashes are the measured bboxes (§1.2), drawn as
//     thick arcs in dark red (32,0,0) with a bright-red (154,0,0)
//     edge; the whole slash layer scrolls down and wraps.
//   * The true frame count / rate is UNPROVEN (the bot sampled one
//     frame per ~5.1 s, so the real animation is far more frames
//     than the 5-7 sampled ones): this plays as a looping animation
//     (~10 fps, ~3.5 s or until a keypress), not a fixed frame list.
//   * The gold seal / boss full-body frames of the sequence are NOT
//     drawn here (the seal has no stored image either, and its
//     identity is unproven; the boss image is FDOTHER 100, already
//     used for the s5 cut-in) -- only the red-sword animation
//     itself, ending in pure red.
// Colours are resolved to the nearest palette index at runtime
// (the battle palette, FDOTHER entry 0), so the animation works in
// the palette the battle already uses. Returns 0, or 2 if the
// window was closed.
int playRedSword(SDL_Renderer* renderer, SDL_Texture* texture,
                 Framebuffer& fb, const Palette& palette,
                 const std::function<void()>& uploadTexture) {
    auto nearest = [&](int r, int g, int b) {
        int best = 0, bestD = 1 << 30;
        for (int i = 0; i < 256; ++i) {
            int dr = static_cast<int>(palette.rgb[i][0]) - r;
            int dg = static_cast<int>(palette.rgb[i][1]) - g;
            int db = static_cast<int>(palette.rgb[i][2]) - b;
            int d = dr * dr + dg * dg + db * db;
            if (d < bestD) {
                bestD = d;
                best = i;
            }
        }
        return static_cast<std::uint8_t>(best);
    };
    const std::uint8_t white = nearest(186, 211, 239);
    const std::uint8_t redDark = nearest(32, 0, 0);
    const std::uint8_t redBright = nearest(154, 0, 0);
    const std::uint8_t blue = nearest(28, 52, 117);
    const std::uint8_t orange = nearest(182, 89, 48);
    const std::uint8_t redFull = nearest(255, 0, 0);
    std::printf("fd2x86: red sword: palette indices white=%d red=%d/%d "
                "blue=%d orange=%d full-red=%d\n",
                white, redDark, redBright, blue, orange, redFull);
    auto setPx = [&](int x, int y, std::uint8_t idx) {
        if (x < 0 || x >= Framebuffer::kWidth || y < 0 ||
            y >= Framebuffer::kHeight)
            return;
        fb.data()[static_cast<std::size_t>(y) * Framebuffer::kWidth + x] =
            idx;
    };
    auto disc = [&](int cx, int cy, int r, std::uint8_t idx) {
        for (int dy = -r; dy <= r; ++dy)
            for (int dx = -r; dx <= r; ++dx)
                if (dx * dx + dy * dy <= r * r) setPx(cx + dx, cy + dy, idx);
    };
    // One slash: a quadratic Bezier arc inside its measured bbox,
    // drawn thick (dark red, radius 3) with a bright-red edge
    // offset by 2 px. (x0,y0) start, (cx,cy) control, (x1,y1) end;
    // yOff scrolls it. Radius 3 matches the original's slash pixel
    // count (C-lane §1.2: 2235 red px in t5-10, red-frac 0.035);
    // radius 4 drew ~70% too many red pixels (red-frac 0.059).
    auto slash = [&](int x0, int y0, int cx, int cy, int x1, int y1,
                     int yOff) {
        for (int rep = 0; rep < 2; ++rep) {
            int off = yOff + rep * -Framebuffer::kHeight;
            for (int s = 0; s <= 40; ++s) {
                double t = s / 40.0;
                double u = 1.0 - t;
                int x = static_cast<int>(u * u * x0 + 2 * u * t * cx +
                                         t * t * x1);
                int y = static_cast<int>(u * u * y0 + 2 * u * t * cy +
                                         t * t * y1) +
                        off;
                disc(x, y, 3, redDark);
                disc(x + 2, y - 2, 1, redBright);
            }
        }
    };
    // The 7 measured slashes (C-lane §1.2: bbox + pixel count).
    struct SlashDef {
        int x0, y0, cx, cy, x1, y1;
    };
    static const SlashDef kSlashes[] = {
        {108, 190, 108, 141, 156, 141},  // 452 px, y141-190, x108-156
        {43, 199, 43, 158, 69, 158},     // 414 px, y158-199, x43-69
        {45, 142, 81, 142, 81, 75},      // 378 px, y75-142, x45-81
        {205, 172, 218, 172, 218, 105},  // 344 px, y105-172, x205-218
        {87, 42, 117, 42, 117, 0},       // 338 px, y0-42, x87-117
        {219, 21, 247, 21, 247, 0},      // 151 px, y0-21, x219-247
        {139, 95, 165, 95, 165, 76},     // 148 px, y76-95, x139-165
    };
    auto present = [&]() {
        uploadTexture();
        SDL_RenderClear(renderer);
        SDL_RenderCopy(renderer, texture, nullptr, nullptr);
        SDL_RenderPresent(renderer);
    };
    const std::uint32_t start = SDL_GetTicks();
    auto pollAdvance = [&]() {
        // 0 = keep playing, 1 = advance (key), 2 = window closed.
        // Ignore keypresses in the first 1500 ms: the Return that
        // triggered the enemy phase (and thus DEFEAT + this
        // animation) can still be in flight when the animation
        // starts, and it is not a deliberate skip (runC: the
        // animation was skipped at frame 9 / 0.82 s by that
        // Return). Only a key pressed after the grace period
        // skips.
        SDL_Event ev;
        while (SDL_PollEvent(&ev)) {
            if (ev.type == SDL_QUIT) return 2;
            if (ev.type == SDL_KEYDOWN && !ev.key.repeat &&
                SDL_GetTicks() - start >= 1500)
                return 1;
        }
        return 0;
    };
    int frame = 0;
    // Drain any keypresses queued by the battle's END /
    // advance-phase input before the animation starts: a stale
    // Return would otherwise be read by pollAdvance() on frame 0
    // and skip the whole animation (runC: the driver saw DEFEAT,
    // then the port had already exited when it screenshotted 1 s
    // later). Only keys pressed during the animation skip it.
    {
        SDL_Event ev;
        while (SDL_PollEvent(&ev)) {
            if (ev.type == SDL_QUIT) return 2;
        }
    }
    while (true) {
        if (SDL_GetTicks() - start > 3500) break;
        fb.clear(0);
        // Mist edges: thin wavy vertical lines, not solid bands.
        // The original's mist is a wispy smoke trail a few px wide
        // whose centre sweeps across the measured band (left
        // x17-63, dense column x23-28; right x255-293, dense
        // column x279-285; C-lane §1.2). A solid fill of the whole
        // band reads as two opaque walls (runC comparison: port
        // bright-frac 0.89/0.95 vs original 0.11/0.15) -- the
        // original is sparse by comparison.
        for (int y = 0; y < Framebuffer::kHeight; ++y) {
            int wob = static_cast<int>(14.0 * std::sin(y / 12.0));
            int wob2 = static_cast<int>(14.0 * std::sin(y / 12.0 + 1.5));
            for (int dx = -3; dx <= 3; ++dx) {
                setPx(25 + wob + dx, y, white);
                setPx(282 + wob2 + dx, y, white);
            }
        }
        // Slashes, scrolling down (wraps every 200 px).
        int yOff = (frame * 8) % Framebuffer::kHeight;
        for (const auto& s : kSlashes)
            slash(s.x0, s.y0, s.cx, s.cy, s.x1, s.y1, yOff);
        // Transient overlays (the original shows a blue sweep and
        // orange slashes on some frames only).
        if (frame % 5 == 2) {
            for (int y = 88; y < 108; ++y)
                for (int x = 40; x < 280; ++x) setPx(x, y, blue);
        }
        if (frame % 7 == 4) {
            for (int i = 0; i < 90; ++i)
                disc(230 + i, 40 + i / 2, 3, orange);
        }
        present();
        ++frame;
        // Verification hook (runC): save frame 10's palette indices
        // + palette so the render can be checked without depending
        // on X-screenshot timing -- the port exits ~4 s after
        // DEFEAT and `import` has capture latency, so X screenshots
        // of the animation come back black. The driver measures
        // this dump (mist density, red fraction) against the
        // original's t5-10 frame.
        if (frame == 10) {
            FILE* f = std::fopen("/tmp/redsword-frame10.bin", "wb");
            if (f) {
                std::fwrite(fb.data(), 1,
                            Framebuffer::kWidth * Framebuffer::kHeight,
                            f);
                std::fclose(f);
            }
            FILE* p = std::fopen("/tmp/redsword-palette.bin", "wb");
            if (p) {
                std::fwrite(palette.rgb, 1, 256 * 3, p);
                std::fclose(p);
            }
        }
        int rc = pollAdvance();
        if (rc == 2) return 2;
        if (rc == 1) {
            std::printf("fd2x86: red sword: skipped by key at frame %d "
                        "(%.2f s)\n",
                        frame,
                        (SDL_GetTicks() - start) / 1000.0);
            break;
        }
        SDL_Delay(100);
    }
    std::printf("fd2x86: red sword: animation ran %d frames (%.2f s)\n",
                frame, (SDL_GetTicks() - start) / 1000.0);
    // Pure-red frame, then the caller returns to the title flow.
    std::fill(fb.data(),
              fb.data() + Framebuffer::kWidth * Framebuffer::kHeight,
              redFull);
    present();
    SDL_Delay(600);
    return 0;
}

int runOpeningBattle(const std::string& dataDir,
                     const DatArchive& fdother, SDL_Window* window,
                     SDL_Renderer* renderer, SDL_Texture* texture,
                     Framebuffer& fb, Palette& palette,
                     const std::function<void()>& uploadTexture,
                     long quitAfterMs,
                     const std::string& battleScenario) {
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
    // F7 combat: terrain categories (FDSHAP.DAT entry 1, 1200 bytes
    // = 300 x 4; byte 1 of each record is the movement category).
    // T17-fix (audit NC 4): map 0 uses tileset 0 (FDSHAP entry 0),
    // whose category table is entry 1 -- NOT entry 7 (tileset 6 /
    // map 3's table). Verified: the original's friend blob matches
    // the entry-1 flood; (8,14) is A-05/D+10 under entry 1.
    {
        const std::uint8_t* e7 = shap.entryData(1);
        std::size_t len7 = shap.length(1);
        if (e7 != nullptr && len7 >= 1200) {
            std::vector<std::uint8_t> cats;
            cats.reserve(300);
            for (int i = 0; i < 300; ++i)
                cats.push_back(e7[static_cast<std::size_t>(i) * 4 + 1]);
            battle.setTerrainCategories(cats);
            std::printf("fd2x86: terrain categories (FDSHAP entry 1) "
                        "loaded\n");
        } else {
            std::fprintf(stderr,
                         "fd2x86: warning: FDSHAP entry 1 missing/short; "
                         "using frame-range fallback for terrain "
                         "categories\n");
        }
    }
    battle.loadOpeningBattle();
    std::printf("fd2x86: opening battle loaded (map 0, 12 units, camera "
                "(0,312), cursor (7,14), HUD delayed ~2 s)\n");
    // T17-fix (audit NC 7): the palette cycler (FUN_0004e31c) runs in
    // the battle loop, not only behind --palette-cycle. The original
    // advances the 0xE0-0xEF DAC window every 2 DOS ticks while the
    // battle map is shown (verified: the original's overview water is
    // exactly the counter-5 window, and the map-view water cycles
    // counter 3 -> 5 -> 7 across the D-after-confirm / burst frames);
    // the overview (0x2000a) never calls it, so the counter freezes
    // while the overview is open. The tick unit is SDL_GetTicks()/55
    // (18.2 Hz, the same unit the title loop uses); the observed
    // original rate is ~75-95 ms/step vs the 110 ms this gate gives,
    // a small rate difference noted in the T17 record.
    PaletteCycler battleCycler;
    // fd2-4 task 12: acceptance scenario (see Battle::
    // applyScenarioOpeningS3): the T3-end state so the s3 trigger can
    // be tested without playing two turns of unverified combat.
    if (battleScenario == "opening-s3") {
        battle.applyScenarioOpeningS3();
    } else if (battleScenario == "opening-t6") {
        battle.applyScenarioOpeningT6();
    } else if (battleScenario == "opening-final") {
        battle.applyScenarioOpeningFinal();
    } else if (battleScenario == "opening-agroup") {
        battle.applyScenarioOpeningAGroup();
    } else if (battleScenario == "opening-defeat") {
        battle.applyScenarioOpeningDefeat();
    } else if (battleScenario == "opening-victory") {
        battle.applyScenarioOpeningVictory();
    } else if (!battleScenario.empty()) {
        std::fprintf(stderr,
                     "fd2x86: unknown --battle-scenario for the "
                     "opening battle: %s\n",
                     battleScenario.c_str());
        return 2;
    }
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
    // fd2-4 task 15: the Victory result line is logged once, when
    // Victory is first seen -- the loop now keeps running after
    // Victory so the post-battle s7/s8/s9 sequence can play at its
    // phase slots, so the bottom check below runs many times while
    // Victory is pending and must not spam the result line.
    bool victoryLogged = false;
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
        // T17-fix (audit NC 7): tick the palette cycler every loop
        // iteration while the battle map is shown; the overview
        // (0x2000a) never calls the cycler, so the counter freezes
        // while the overview is open (the original's 12 overview
        // frames are all counter 5). A cycler advance re-renders so
        // the water shimmer moves with no keypress. The counter is
        // logged on every advance so a driver can align the phase
        // before pressing F1/PgUp (the overview test is only
        // meaningful at a known counter).
        if (battle.state() != BattleState::Overview &&
            battleCycler.tick(SDL_GetTicks() / 55, palette)) {
            std::printf("fd2x86: palette cycler counter=%d\n",
                        battleCycler.counter());
            renderFrame();
        }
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
                    // T17-fix (audit NC 7): R/S/Z/L/F1/F2/Home/PgUp
                    // (REA §7.1-7.2: R = confirm, S = cancel, Z/L =
                    // next friendly, F2/Home = status window,
                    // F1/PgUp = 0x2000a).
                    case SDLK_r: key = "R"; break;
                    case SDLK_s: key = "S"; break;
                    case SDLK_z: key = "Z"; break;
                    case SDLK_l: key = "L"; break;
                    case SDLK_F1: key = "F1"; break;
                    case SDLK_F2: key = "F2"; break;
                    case SDLK_HOME: key = "Home"; break;
                    case SDLK_PAGEUP: key = "PgUp"; break;
                    default: break;
                }
                if (!key.empty()) {
                    std::string desc = battle.applyKey(key);
                    // fd2-4 task 12: s3 story event. The T3 END
                    // confirm flags it; play s11 b0 + s3 b0-b11 over
                    // the bare battle map (the original plays the
                    // dialogue before the ENEMY PHASE banner), then
                    // spawn the reinforcements. This runs before the
                    // frame is rendered, so the banner never shows
                    // before the dialogue. A closed window (rc 2)
                    // ends the battle loop; a data error (rc 1)
                    // clears the flag without spawning.
                    if (battle.hasPendingStoryEvent()) {
                        DatArchive fdtext;
                        FdText text;
                        DatoPortraits portraits;
                        std::string err;
                        bool loaded =
                            loadArchive(joinPath(dataDir, "FDTXT.DAT"),
                                        fdtext) &&
                            text.load(fdtext, err) &&
                            portraits.load(
                                joinPath(dataDir, "DATO.DAT"), err);
                        if (!loaded) {
                            std::fprintf(
                                stderr,
                                "fd2x86: s3 story event: data load "
                                "failed: %s\n",
                                err.c_str());
                            battle.clearPendingStoryEvent();
                        } else {
                            const int typeMs =
                                dialogueTypeIntervalMs();
                            auto mapBackdrop =
                                [&](Framebuffer& f, std::size_t) {
                                    battle.renderMapOnly(f);
                                };
                            int rc11 = playDialogueSub(
                                text, battleFont, portraits, 1, 11,
                                mapBackdrop, std::function<bool()>{},
                                renderer, texture, fb, uploadTexture,
                                typeMs);
                            int rc3 = (rc11 == 0)
                                          ? playDialogueSub(
                                                text, battleFont,
                                                portraits, 1, 3,
                                                mapBackdrop,
                                                std::function<bool()>{},
                                                renderer, texture, fb,
                                                uploadTexture, typeMs)
                                          : rc11;
                            if (rc3 == 0) {
                                battle.spawnS3Reinforcements();
                                battle.clearPendingStoryEvent();
                                std::printf(
                                    "fd2x86: s3 story event played "
                                    "(s11 + s3), reinforcements "
                                    "spawned\n");
                            } else if (rc3 == 2) {
                                // Window closed mid-dialogue.
                                battle.clearPendingStoryEvent();
                                running = false;
                            } else {
                                std::fprintf(
                                    stderr,
                                    "fd2x86: s3 story event: dialogue "
                                    "failed (rc %d), no spawn\n",
                                    rc3);
                                battle.clearPendingStoryEvent();
                            }
                        }
                    }
                    // fd2-4 task 20: s4 story event. Fixed schedule
                    // (turn 4, event 1, phase 0): plays in the T4
                    // enemy phase AFTER the ENEMY PHASE banner (gated
                    // on enemyPhaseBannerShown, set by render(); the
                    // original shows s4 ~5 s after the banner, battle
                    // 49/55/58). ev1: spawn the SE wave, move the
                    // camera to tile (11,16) with the cursor at
                    // (16,20), then play s4 b0-b1 (spk 15/16, DATO
                    // 96) over the bare battle map -- the spawn and
                    // camera move happen BEFORE the dialogue so the
                    // new soldiers show in its backdrop. No 1366a(3)
                    // / 134e4 replay: 1366a only writes unit+3 and
                    // 134e4 clears it before the dialogue
                    // (T20-INVESTIGATION.md). A closed window (rc 2)
                    // ends the battle loop; a data error (rc 1)
                    // clears the flag (the wave stays spawned;
                    // seWaveSpawned_ prevents a re-spawn).
                    if (battle.hasPendingS4Event() &&
                        battle.enemyPhaseBannerShown() &&
                        battle.turn() == 4) {
                        DatArchive fdtext;
                        FdText text;
                        DatoPortraits portraits;
                        std::string err;
                        bool loaded =
                            loadArchive(joinPath(dataDir, "FDTXT.DAT"),
                                        fdtext) &&
                            text.load(fdtext, err) &&
                            portraits.load(
                                joinPath(dataDir, "DATO.DAT"), err);
                        if (!loaded) {
                            std::fprintf(
                                stderr,
                                "fd2x86: s4 story event: data load "
                                "failed: %s\n",
                                err.c_str());
                            battle.clearPendingS4Event();
                        } else {
                            battle.spawnSEWave();
                            battle.moveCameraForS4();
                            const int typeMs =
                                dialogueTypeIntervalMs();
                            auto mapBackdrop =
                                [&](Framebuffer& f, std::size_t) {
                                    battle.renderMapOnly(f);
                                };
                            int rc4 = playDialogueSub(
                                text, battleFont, portraits, 1, 4,
                                mapBackdrop, std::function<bool()>{},
                                renderer, texture, fb, uploadTexture,
                                typeMs);
                            if (rc4 == 0) {
                                battle.clearPendingS4Event();
                                std::printf(
                                    "fd2x86: s4 story event played "
                                    "(SE wave + s4)\n");
                            } else if (rc4 == 2) {
                                // Window closed mid-dialogue.
                                battle.clearPendingS4Event();
                                running = false;
                            } else {
                                std::fprintf(
                                    stderr,
                                    "fd2x86: s4 story event: dialogue "
                                    "failed (rc %d), SE wave already "
                                    "spawned\n",
                                    rc4);
                                battle.clearPendingS4Event();
                            }
                        }
                    }
                    // fd2-4 task 13: s5 story event. Armed by a T4
                    // friendly attack on a reinforcement soldier; plays
                    // in the T5 enemy phase AFTER the ENEMY PHASE banner
                    // (gated on enemyPhaseBannerShown, set by render();
                    // the original shows s5 ~4 s after the banner).
                    // Boss cut-in (FDOTHER entry 100) first, then s5
                    // b0-b11 over the bare battle map; success arms s6
                    // for the T6 pre-banner slot. A closed window
                    // (rc 2) ends the battle loop; a data error
                    // (rc 1) clears the flag without arming s6.
                    if (battle.hasPendingS5Event() &&
                        battle.enemyPhaseBannerShown() &&
                        battle.turn() == 5) {
                        DatArchive fdtext;
                        FdText text;
                        DatoPortraits portraits;
                        std::string err;
                        bool loaded =
                            loadArchive(joinPath(dataDir, "FDTXT.DAT"),
                                        fdtext) &&
                            text.load(fdtext, err) &&
                            portraits.load(
                                joinPath(dataDir, "DATO.DAT"), err);
                        if (!loaded) {
                            std::fprintf(
                                stderr,
                                "fd2x86: s5 story event: data load "
                                "failed: %s\n",
                                err.c_str());
                            battle.clearPendingS5Event();
                        } else {
                            const int typeMs =
                                dialogueTypeIntervalMs();
                            auto mapBackdrop =
                                [&](Framebuffer& f, std::size_t) {
                                    battle.renderMapOnly(f);
                                };
                            int rcCut = playBossCutin(
                                fdother, renderer, texture, fb,
                                uploadTexture);
                            int rc5 = (rcCut == 0)
                                          ? playDialogueSub(
                                                text, battleFont, portraits,
                                                1, 5, mapBackdrop,
                                                std::function<bool()>{},
                                                renderer, texture, fb,
                                                uploadTexture, typeMs)
                                          : rcCut;
                            if (rc5 == 0) {
                                battle.armS6Event();
                                battle.clearPendingS5Event();
                                std::printf(
                                    "fd2x86: s5 story event played "
                                    "(cut-in + s5), s6 armed\n");
                            } else if (rc5 == 2) {
                                // Window closed mid-dialogue.
                                battle.clearPendingS5Event();
                                running = false;
                            } else {
                                std::fprintf(
                                    stderr,
                                    "fd2x86: s5 story event: dialogue "
                                    "failed (rc %d), s6 not armed\n",
                                    rc5);
                                battle.clearPendingS5Event();
                            }
                        }
                    }
                    // fd2-4 task 13: s6 story event. Armed when s5
                    // plays; flagged at the T6 END confirm and played
                    // in the pre-banner slot, like s3 at T3 (battle
                    // 55/58). 6 blocks / 7 pages (b2 spans 2 pages).
                    if (battle.hasPendingS6Event()) {
                        DatArchive fdtext;
                        FdText text;
                        DatoPortraits portraits;
                        std::string err;
                        bool loaded =
                            loadArchive(joinPath(dataDir, "FDTXT.DAT"),
                                        fdtext) &&
                            text.load(fdtext, err) &&
                            portraits.load(
                                joinPath(dataDir, "DATO.DAT"), err);
                        if (!loaded) {
                            std::fprintf(
                                stderr,
                                "fd2x86: s6 story event: data load "
                                "failed: %s\n",
                                err.c_str());
                            battle.clearPendingS6Event();
                        } else {
                            const int typeMs =
                                dialogueTypeIntervalMs();
                            auto mapBackdrop =
                                [&](Framebuffer& f, std::size_t) {
                                    battle.renderMapOnly(f);
                                };
                            int rc6 = playDialogueSub(
                                text, battleFont, portraits, 1, 6,
                                mapBackdrop, std::function<bool()>{},
                                renderer, texture, fb, uploadTexture,
                                typeMs);
                            if (rc6 == 0) {
                                battle.clearPendingS6Event();
                                std::printf(
                                    "fd2x86: s6 story event played\n");
                            } else if (rc6 == 2) {
                                // Window closed mid-dialogue.
                                battle.clearPendingS6Event();
                                running = false;
                            } else {
                                std::fprintf(
                                    stderr,
                                    "fd2x86: s6 story event: dialogue "
                                    "failed (rc %d)\n",
                                    rc6);
                                battle.clearPendingS6Event();
                            }
                        }
                    }
                    // fd2-4 task 15: s7 story event. Armed by
                    // checkBattleEnd on Victory; plays in the next
                    // enemy phase AFTER the ENEMY PHASE banner
                    // (gated on enemyPhaseBannerShown, like s5 --
                    // the original plays s7 at T12, battle 125, in
                    // the enemy phase after the banner; the T11
                    // enemy phase with 0 enemies has only 1 exp
                    // page, no s7). 4 blocks b0-b3 over the bare
                    // battle map. Success marks s7 played (which
                    // lets confirmYes trigger s8 at the next player
                    // phase end). A closed window (rc 2) ends the
                    // battle loop; a data error (rc 1) clears the
                    // flag without marking s7 played.
                    if (battle.hasPendingS7Event() &&
                        battle.enemyPhaseBannerShown()) {
                        DatArchive fdtext;
                        FdText text;
                        DatoPortraits portraits;
                        std::string err;
                        bool loaded =
                            loadArchive(joinPath(dataDir, "FDTXT.DAT"),
                                        fdtext) &&
                            text.load(fdtext, err) &&
                            portraits.load(
                                joinPath(dataDir, "DATO.DAT"), err);
                        if (!loaded) {
                            std::fprintf(
                                stderr,
                                "fd2x86: s7 story event: data load "
                                "failed: %s\n",
                                err.c_str());
                            battle.clearPendingS7Event();
                            // The battle is won; the post-battle
                            // dialogue cannot play, so end the loop
                            // instead of hanging on a Victory that
                            // never reaches s8 (confirmYes triggers
                            // s8 only after s7 has played).
                            battle.markPostBattleDone();
                            running = false;
                        } else {
                            const int typeMs =
                                dialogueTypeIntervalMs();
                            auto mapBackdrop =
                                [&](Framebuffer& f, std::size_t) {
                                    battle.renderMapOnly(f);
                                };
                            int rc7 = playDialogueSub(
                                text, battleFont, portraits, 1, 7,
                                mapBackdrop, std::function<bool()>{},
                                renderer, texture, fb, uploadTexture,
                                typeMs);
                            if (rc7 == 0) {
                                battle.markS7Played();
                                battle.clearPendingS7Event();
                                std::printf(
                                    "fd2x86: s7 story event played\n");
                            } else if (rc7 == 2) {
                                // Window closed mid-dialogue.
                                battle.clearPendingS7Event();
                                running = false;
                            } else {
                                std::fprintf(
                                    stderr,
                                    "fd2x86: s7 story event: dialogue "
                                    "failed (rc %d)\n",
                                    rc7);
                                battle.clearPendingS7Event();
                                battle.markPostBattleDone();
                                running = false;
                            }
                        }
                    }
                    // fd2-4 task 15: s8 + s9 story events. s8 is
                    // flagged at the END confirm after s7 has
                    // played (pre-banner slot, like s3/s6 -- the
                    // original plays s8 at the T13 player phase
                    // end, battle 125, after all friendlies
                    // standby). s9 follows immediately (1.13 s
                    // later in the original): 13 blocks b0-b12
                    // over the bare battle map -- father thanks the
                    // party, asks them to take his son, the son
                    // Harugo introduces himself and joins, the
                    // father stays on the island. After s9 the son
                    // joins (joinSon: his NPC leaves (11,13); the
                    // father stays) and the scene cuts directly to
                    // the town shop -- no boat/boarding scene is
                    // invented (fd2's ruling). The town shop scene
                    // itself (interior illustration, shopkeeper,
                    // shop menu) is NOT implemented in the port;
                    // the cut is the immediate transition out of
                    // the battle after s9, logged here. A closed
                    // window (rc 2) ends the loop; a data error
                    // (rc 1) also ends it (the battle is won; the
                    // loop must not hang waiting for a dialogue
                    // that cannot play).
                    if (battle.hasPendingS8Event()) {
                        DatArchive fdtext;
                        FdText text;
                        DatoPortraits portraits;
                        std::string err;
                        bool loaded =
                            loadArchive(joinPath(dataDir, "FDTXT.DAT"),
                                        fdtext) &&
                            text.load(fdtext, err) &&
                            portraits.load(
                                joinPath(dataDir, "DATO.DAT"), err);
                        if (!loaded) {
                            std::fprintf(
                                stderr,
                                "fd2x86: s8 story event: data load "
                                "failed: %s\n",
                                err.c_str());
                            battle.clearPendingS8Event();
                            battle.markPostBattleDone();
                            running = false;
                        } else {
                            const int typeMs =
                                dialogueTypeIntervalMs();
                            auto mapBackdrop =
                                [&](Framebuffer& f, std::size_t) {
                                    battle.renderMapOnly(f);
                                };
                            int rc8 = playDialogueSub(
                                text, battleFont, portraits, 1, 8,
                                mapBackdrop, std::function<bool()>{},
                                renderer, texture, fb, uploadTexture,
                                typeMs);
                            if (rc8 == 0) {
                                battle.markS8Played();
                                battle.clearPendingS8Event();
                                std::printf(
                                    "fd2x86: s8 story event played\n");
                                int rc9 = playDialogueSub(
                                    text, battleFont, portraits, 1, 9,
                                    mapBackdrop,
                                    std::function<bool()>{}, renderer,
                                    texture, fb, uploadTexture, typeMs);
                                if (rc9 == 0) {
                                    battle.markS9Played();
                                    std::printf(
                                        "fd2x86: s9 story event "
                                        "played\n");
                                    battle.joinSon();
                                    std::printf(
                                        "fd2x86: cut to town shop "
                                        "(s9 done, son joined; town/"
                                        "shop scene not implemented, "
                                        "no boat scene)\n");
                                    battle.markPostBattleDone();
                                    running = false;
                                } else if (rc9 == 2) {
                                    battle.markPostBattleDone();
                                    running = false;
                                } else {
                                    std::fprintf(
                                        stderr,
                                        "fd2x86: s9 story event: "
                                        "dialogue failed (rc %d)\n",
                                        rc9);
                                    battle.markPostBattleDone();
                                    running = false;
                                }
                            } else if (rc8 == 2) {
                                // Window closed mid-dialogue.
                                battle.clearPendingS8Event();
                                running = false;
                            } else {
                                std::fprintf(
                                    stderr,
                                    "fd2x86: s8 story event: dialogue "
                                    "failed (rc %d)\n",
                                    rc8);
                                battle.clearPendingS8Event();
                                battle.markPostBattleDone();
                                running = false;
                            }
                        }
                    }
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
        // T17: the blob remap cycle and the p2 selected-icon blink
        // advance every ~165 ms (blobStep_), independent of keys.
        // Re-render when the step changes while a blob or the p2
        // menu is on screen, so the animation moves with no keypress.
        // T17-fix: the p2 spread and the step-by-step walk also
        // advance in noteTick; re-render when they move (animDirty),
        // and print a walk-completion log line for the drivers.
        {
            static int lastBlobStep = -1;
            int step = battle.blobStep();
            BattleState st = battle.state();
            bool animating = (st == BattleState::Status ||
                              st == BattleState::UnitTurn ||
                              st == BattleState::P1 ||
                              st == BattleState::P2 ||
                              st == BattleState::Walking);
            if (battle.takeAnimDirty()) renderFrame();
            if (animating && step != lastBlobStep) {
                lastBlobStep = step;
                renderFrame();
            } else if (!animating) {
                lastBlobStep = step;
            }
            std::string plog = battle.takePendingLog();
            if (!plog.empty()) {
                std::printf("fd2x86: battle walk done: %s\n",
                            plog.c_str());
                renderFrame();
            }
        }
        SDL_RenderClear(renderer);
        SDL_RenderCopy(renderer, texture, nullptr, nullptr);
        SDL_RenderPresent(renderer);
        SDL_Delay(16);
        if (battle.result() != BattleResult::InProgress) {
            // fd2-4 task 14: log the living faction-1 (A-group)
            // count at the result -- Victory must fire while A-group
            // units are still alive (they never block victory); a
            // bare VICTORY line cannot prove that.
            // fd2-4 task 15: the Victory line is logged once, when
            // first seen. Victory alone does NOT exit the loop --
            // the post-battle s7/s8/s9 sequence plays at its phase
            // slots first (s7 in the next enemy phase, s8/s9 at the
            // next player phase end); the loop exits only after
            // the sequence is done (isPostBattleDone). Defeat exits
            // immediately (red sword), as before.
            if (battle.result() == BattleResult::Victory &&
                !victoryLogged) {
                int f1alive = 0;
                for (const auto& u : battle.units())
                    if (u.isEnemy && u.faction == 1 && u.hp > 0)
                        ++f1alive;
                std::printf("fd2x86: battle result: VICTORY "
                            "(faction-1 alive: %d)\n",
                            f1alive);
                victoryLogged = true;
            }
            if (battle.result() == BattleResult::Defeat) {
                int f1alive = 0;
                for (const auto& u : battle.units())
                    if (u.isEnemy && u.faction == 1 && u.hp > 0)
                        ++f1alive;
                std::printf("fd2x86: battle result: DEFEAT "
                            "(faction-1 alive: %d)\n",
                            f1alive);
                int rcRed = playRedSword(renderer, texture, fb, palette,
                                         uploadTexture);
                if (rcRed == 2) {
                    std::printf("fd2x86: red sword aborted (window "
                                "closed)\n");
                }
                running = false;
            } else if (battle.isPostBattleDone()) {
                running = false;
            }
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
    // --play-sub E S: play one FDTXT sub (entry E, sub S) over a plain
    // backdrop and exit (acceptance-harness only, fd2-4 task 11).
    int playSubEntry = -1, playSubSub = -1;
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
        } else if (a == "--play-sub" && i + 2 < argc) {
            playSubEntry = std::atoi(argv[++i]);
            playSubSub = std::atoi(argv[++i]);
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
    // --- Dialogue test mode (--play-sub E S) ----------------------
    // Plays one FDTXT sub over a plain backdrop, then exits with
    // playDialogueSub's return code. Skips the title menu entirely.
    if (playSubEntry >= 0) {
        if (playSubSub < 0) {
            std::fprintf(stderr, "fd2x86: --play-sub needs ENTRY SUB\n");
            return 2;
        }
        int rc = playSingleSub(dataDir, fdother, renderer, texture, fb,
                               palette, uploadTexture, playSubEntry,
                               playSubSub);
        SDL_DestroyTexture(texture);
        SDL_DestroyRenderer(renderer);
        SDL_DestroyWindow(window);
        SDL_Quit();
        if (rc == 0) {
            std::printf("fd2x86: ok (play-sub entry %d sub %d done)\n",
                        playSubEntry, playSubSub);
            return 0;
        }
        if (rc == 2) {
            std::printf("fd2x86: ok (play-sub aborted)\n");
            return 0;
        }
        // rc == 1: data load error, message already printed.
        return 1;
    }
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
                                      quitAfterMs, battleScenario);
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
