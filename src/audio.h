#pragma once
// F8 audio: XMIDI (FDMUS.DAT EVNT) music player + DIG sample
// (FDOTHER.DAT nested entry 31) SFX player, SDL2 audio 44.1 kHz stereo.
//
// Verified behaviour (see verification/f8-audio/F8-ANALYSIS.md):
//   - XMIDI event stream: delta = summed sub-0x80 bytes; note-on 0x9n =
//     status + note + velocity + VLQ note length in ticks (auto note-off
//     after the length); no note-off events; no running status.
//     PPQ = 60 ticks/quarter.
//   - AIL IGNORES the FF51 tempo meta (run3: patching FF51 535714 ->
//     267857 us left the 69.0 s loop period unchanged). Fixed tempo
//     500000 us/quarter (120 BPM); one tick = 8.333333 ms = 120 ticks/s.
//   - loop_count 0 = loop forever (AIL_set_sequence_loop_count;
//     baseline run2: title music loops for the whole 360 s run).
//   - play_music(id, loop): same id = no-op; id -1 = fade out over
//     4000 ms; ids 0x10/0x11 = instant full volume, other ids fade in
//     from 0 over 2000 ms.
//   - SFX: FDOTHER.DAT entry 31 is a nested DAT of 13 raw 8-bit unsigned
//     PCM samples; the AIL sample player does init_sample ->
//     set_sample_address -> set_sample_loop_count(1) -> start_sample.
//     Sample rate is NOT confirmed (player never calls
//     set_sample_playback_rate); 11025 Hz is assumed (AIL SB16 default)
//     and recorded as an assumption.
//   - Synthesis is a from-scratch 2-operator FM synth (an OPL-style
//     equivalent), NOT the original OPL chip and NOT SAMPLE.BNK
//     (SAMPLE.BNK's role is unconfirmed; music goes through the MDI/OPL
//     driver). Exact waveform comparison with the original is therefore
//     NOT claimed; acceptance compares note content, timing, loop
//     period, envelope and chroma (see F8-ACCEPTANCE.md). Note the
//     original itself does not reproduce its own waveform sample-
//     accurately across loops (waveform NCC ~0.03, OPL free-running
//     phase), so sample-accurate waveform equality is not a valid
//     criterion even for the original.

#include <cstddef>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

#include <SDL.h>

class DatArchive;

// ---------------------------------------------------------------------------
// XMIDI parsing
// ---------------------------------------------------------------------------

struct XmidiEvent {
    enum Type : std::uint8_t {
        NoteOn,
        ControlChange,
        ProgramChange,
        PitchBend,
        Tempo,  // FF51: parsed and stored, NOT applied (see header note).
        EndOfTrack
    };
    std::uint32_t tick = 0;   // absolute tick (60 ticks/quarter)
    Type type = EndOfTrack;
    std::uint8_t channel = 0; // 0..15 (raw status nibble)
    std::uint8_t a = 0;       // note / cc number / program / bend LSB
    std::uint8_t b = 0;       // velocity / cc value / bend MSB
    std::uint32_t length = 0; // note length in ticks (NoteOn only)
    std::uint32_t tempoUs = 0; // Tempo only
};

// Parses an EVNT chunk (or a whole FDMUS FORM entry: the EVNT chunk is
// located automatically). Returns false on malformed data (err set).
// Events are sorted by tick; EndOfTrack carries the final tick.
bool parseXmidi(const std::uint8_t* data, std::size_t len,
                std::vector<XmidiEvent>& out, std::string& err);

// Total ticks of a parsed song (tick of the EndOfTrack event).
std::uint32_t xmidiTotalTicks(const std::vector<XmidiEvent>& events);

// Duration in seconds at the fixed 500000 us/quarter tempo.
double xmidiDurationSeconds(const std::vector<XmidiEvent>& events);

// ---------------------------------------------------------------------------
// Synthesis (2-operator FM, OPL-style equivalent)
// ---------------------------------------------------------------------------

struct FmParams {
    double ratio = 1.0;    // modulator frequency / carrier frequency
    double index = 2.0;    // modulation index
    double attackMs = 10;  // ADSR
    double decayMs = 250;
    double sustain = 0.5;
    double releaseMs = 150;
};

// GM program (raw XMIDI patch number, 0..127) -> FM voice parameters.
// Family-based mapping; see audio.cpp. Programs actually used by the
// 15 FDMUS songs: 0,11,22,24,47,50,52,57,60,64,66,72,74,88,90,92,95,97,
// 104,108,117.
FmParams fmParamsForProgram(int patch);

// ---------------------------------------------------------------------------
// Music player (one sequence at a time, like AIL's single sequence handle)
// ---------------------------------------------------------------------------

class MusicPlayer {
public:
    static constexpr double kTicksPerSecond = 120.0; // 500000 us/quarter
    static constexpr int kDrumChannel = 9;           // MIDI channel 10

    // Loads a parsed song. Does not start playback.
    void load(std::vector<XmidiEvent> events);
    void clear();

    // Start from tick 0. loop=false plays once, loop=true loops forever.
    void start(bool loop);
    // Fade the master volume to 0 over fadeMs, then stop.
    void stop(double fadeMs);
    // Set master volume (0..127) with a fade of fadeMs (0 = instant).
    void setVolume(int volume127, double fadeMs);

    bool playing() const { return playing_; }
    bool loop() const { return loop_; }
    std::uint32_t totalTicks() const { return totalTicks_; }
    // Diagnostics: peak simultaneous active voices since start().
    int maxActiveVoices() const { return maxActiveVoices_; }

    // Advance by dtSeconds and render `frames` samples (stereo
    // interleaved float, 44100 Hz) into out (added to existing content).
    void render(float* out, int frames, double sampleRate);

private:
    struct Voice {
        bool active = false;
        bool releasing = false;
        bool drum = false;
        int channel = 0;
        int note = 0;
        double freq = 440.0;      // carrier frequency (Hz)
        double ratio = 1.0;
        double index = 2.0;
        double vel = 1.0;         // 0..1
        double phase = 0.0;       // carrier phase (cycles)
        double modPhase = 0.0;    // modulator phase (cycles)
        double env = 0.0;         // ADSR envelope 0..1
        double attack = 0.01, decay = 0.25, sustain = 0.5, release = 0.15;
        double offTick = 0;       // tick at which the note ends
        double noisePos = 0;      // drum noise playback position
        int drumKind = 0;         // 0 kick, 1 snare, 2 hat, 3 crash, 4 tom
    };
    struct ChannelState {
        int program = 0;
        int volume = 100;   // CC07, default 100
        int pan = 64;       // CC10, 0..127, 64 = centre
        int modulation = 0; // CC01
        bool sustain = false; // CC40 >= 64
        int bend = 8192;    // pitch bend, 8192 = centre
    };

    void fireEvent(const XmidiEvent& ev);
    void noteOn(int ch, int note, int vel, std::uint32_t lenTicks);
    void noteOff(int ch, int note);
    void allNotesOff();
    Voice* allocVoice();

    std::vector<XmidiEvent> events_;
    std::size_t nextEvent_ = 0;
    double tickPos_ = 0.0;
    std::uint32_t totalTicks_ = 0;
    bool playing_ = false;
    bool loop_ = false;
    ChannelState channels_[16];
    Voice voices_[96];
    double masterVolume_ = 1.0; // 0..1 (from 0..127)
    double fadeFrom_ = 1.0, fadeTo_ = 1.0, fadeTime_ = 0.0, fadeDur_ = 0.0;
    bool stopping_ = false; // fading out to stop
    double vibratoPhase_ = 0.0;
    int maxActiveVoices_ = 0;
};

// ---------------------------------------------------------------------------
// SFX player (FDOTHER.DAT entry 31 nested samples)
// ---------------------------------------------------------------------------

class SfxBank {
public:
    // Loads the nested DAT inside `entryData` (FDOTHER.DAT entry 31).
    bool load(const std::uint8_t* entryData, std::size_t len,
              std::string& err);
    std::size_t count() const { return samples_.size(); }
    // Raw 8-bit unsigned PCM bytes of sample i (empty if out of range).
    const std::vector<std::uint8_t>& sample(std::size_t i) const;

    // Sample rate assumption (see header note): AIL SB16 default.
    static constexpr double kAssumedRateHz = 11025.0;

private:
    std::vector<std::vector<std::uint8_t>> samples_;
    static const std::vector<std::uint8_t> kEmpty;
};

class SfxPlayer {
public:
    static constexpr int kSlots = 2; // original has two sample handles

    void setBank(const SfxBank* bank) { bank_ = bank; }
    // Play sample `index` once (loopCount 1) or `loopCount` times
    // (0 would be infinite in AIL; not used by the game for SFX).
    void play(int index, int loopCount = 1);
    void stopAll();
    // Renders into out (added to existing content), 44100 Hz stereo.
    void render(float* out, int frames, double sampleRate);

private:
    struct Slot {
        bool active = false;
        const std::uint8_t* data = nullptr;
        std::size_t len = 0;
        double pos = 0.0; // position in source samples (11025 Hz)
        int loopsLeft = 0;
    };
    const SfxBank* bank_ = nullptr;
    Slot slots_[kSlots];
};

// ---------------------------------------------------------------------------
// Audio engine: one SDL audio device, mixes music + SFX.
// Main-thread API posts commands; the audio callback applies them.
// ---------------------------------------------------------------------------

class AudioEngine {
public:
    AudioEngine() = default;
    ~AudioEngine() { shutdown(); }
    AudioEngine(const AudioEngine&) = delete;
    AudioEngine& operator=(const AudioEngine&) = delete;

    // Opens the SDL audio device (44100 Hz, stereo, s16). If
    // `dataDir` is empty the FDMUS/FDOTHER archives are not loaded and
    // playMusic/playSfx will fail gracefully (returns false).
    // Returns false if the audio device cannot be opened.
    bool init(const std::string& dataDir, std::string& err);
    void shutdown();
    bool ready() const { return device_ != 0; }

    // --- play_music(id, loopCount) equivalent (0x25977) ---
    // id -1: fade out over 4000 ms. Same id as currently playing:
    // no-op. Otherwise loads FDMUS.DAT entry `id` and starts it;
    // ids 0x10/0x11 start at full volume instantly, other ids fade in
    // from 0 over 2000 ms. loopCount 0 = loop forever.
    // Returns false if the entry cannot be loaded (err set).
    bool playMusic(int id, int loopCount, std::string& err);
    void stopMusic(); // fade out 4000 ms (id -1 equivalent)
    int currentMusicId() const { return currentMusicId_; }
    int maxActiveVoices(); // engine-locked diagnostic (music voices)

    // --- sample player equivalent (0x25a96/0x25b45) ---
    // Plays FDOTHER.DAT entry-31 sample `index` (loopCount 1 = once).
    // index -1 = no-op (matches the original's early return).
    bool playSfx(int index, int loopCount = 1);

    void setSoundEnabled(bool enabled); // master on/off (0x1e61/0x1e62)

private:
    struct Command {
        enum Kind { PlayMusic, StopMusic, PlaySfx, SetEnabled } kind;
        int id = 0;
        int loopCount = 0;
        std::vector<XmidiEvent> song; // PlayMusic only
    };

    static void audioCallback(void* userdata, std::uint8_t* stream,
                              int len);
    void renderCallback(std::int16_t* out, int frames);

    SDL_AudioDeviceID device_ = 0;
    SDL_mutex* mutex_ = nullptr;
    std::vector<Command> pending_;
    MusicPlayer music_;
    SfxPlayer sfx_;
    SfxBank sfxBank_;
    std::unique_ptr<DatArchive> fdmus_; // owned by the engine while ready
    int currentMusicId_ = -2;     // -2 = none yet; -1 = stopped
    bool soundEnabled_ = true;
    std::string dataDir_;
};
