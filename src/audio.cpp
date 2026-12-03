// F8 audio implementation. See audio.h for the verified-behaviour notes.
#include "audio.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>

#include "dat.h"

namespace {

constexpr double kPi = 3.14159265358979323846;
constexpr double kSampleRate = 44100.0;
constexpr double kTickSeconds = 500000.0 / 60.0 / 1e6; // 8.333333 ms

double midiFreq(int note) {
    return 440.0 * std::pow(2.0, (note - 69) / 12.0);
}

double clampd(double v, double lo, double hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

// Standard MIDI VLQ (concatenated 7-bit groups). Used for note lengths,
// meta lengths and sysex lengths (WildMIDI f_xmidi.c reads note lengths
// this way; the parser produces clean parses for all 15 songs).
bool readVlq(const std::uint8_t* p, std::size_t len, std::size_t& pos,
             std::uint32_t& out) {
    std::uint32_t v = 0;
    while (true) {
        if (pos >= len) return false;
        std::uint8_t b = p[pos++];
        v = (v << 7) | (b & 0x7F);
        if (b < 0x80) break;
    }
    out = v;
    return true;
}

// White-noise table for drums (looped).
float noiseTable[44100];
bool noiseReady = false;
void initNoise() {
    if (noiseReady) return;
    std::uint32_t s = 0x12345678u;
    for (int i = 0; i < 44100; ++i) {
        s = s * 1664525u + 1013904223u;
        noiseTable[i] = static_cast<float>((s >> 8 & 0xFFFF) / 32768.0 - 1.0);
    }
    noiseReady = true;
}

} // namespace

// ---------------------------------------------------------------------------
// XMIDI parsing
// ---------------------------------------------------------------------------

bool parseXmidi(const std::uint8_t* data, std::size_t len,
                std::vector<XmidiEvent>& out, std::string& err) {
    out.clear();
    if (len < 8) {
        err = "XMIDI data too short";
        return false;
    }
    // If given a whole FDMUS FORM entry, locate the EVNT chunk.
    const std::uint8_t* ev = data;
    std::size_t evLen = len;
    if (len >= 4 && std::memcmp(data, "FORM", 4) == 0) {
        bool found = false;
        for (std::size_t i = 0; i + 8 <= len; ++i) {
            if (std::memcmp(data + i, "EVNT", 4) == 0) {
                std::uint32_t sz = (static_cast<std::uint32_t>(data[i + 4]) << 24) |
                                   (static_cast<std::uint32_t>(data[i + 5]) << 16) |
                                   (static_cast<std::uint32_t>(data[i + 6]) << 8) |
                                   static_cast<std::uint32_t>(data[i + 7]);
                if (i + 8 + sz > len) {
                    err = "EVNT chunk overruns entry";
                    return false;
                }
                ev = data + i + 8;
                evLen = sz;
                found = true;
                break;
            }
        }
        if (!found) {
            err = "no EVNT chunk in FORM entry";
            return false;
        }
    }
    std::uint32_t tick = 0;
    std::size_t pos = 0;
    while (pos < evLen) {
        // Delta: one or more bytes < 0x80, summed (XMI format rule).
        while (pos < evLen && ev[pos] < 0x80) {
            tick += ev[pos++];
        }
        if (pos >= evLen) break;
        std::uint8_t st = ev[pos++];
        std::uint8_t type = st & 0xF0;
        std::uint8_t ch = st & 0x0F;
        if (type == 0x90) { // note-on + VLQ length
            if (pos + 2 > evLen) {
                err = "truncated note-on";
                return false;
            }
            std::uint8_t note = ev[pos++];
            std::uint8_t vel = ev[pos++];
            std::uint32_t nlen = 0;
            if (!readVlq(ev, evLen, pos, nlen)) {
                err = "truncated note length";
                return false;
            }
            XmidiEvent e;
            e.tick = tick;
            e.type = XmidiEvent::NoteOn;
            e.channel = ch;
            e.a = note;
            e.b = vel;
            e.length = nlen;
            out.push_back(e);
        } else if (type == 0x80) { // note-off (not present in FD2 data)
            if (pos + 2 > evLen) {
                err = "truncated note-off";
                return false;
            }
            pos += 2;
        } else if (type == 0xA0 || type == 0xB0 || type == 0xE0) {
            if (pos + 2 > evLen) {
                err = "truncated 2-byte event";
                return false;
            }
            std::uint8_t a = ev[pos++];
            std::uint8_t b = ev[pos++];
            if (type == 0xB0) {
                XmidiEvent e;
                e.tick = tick;
                e.type = XmidiEvent::ControlChange;
                e.channel = ch;
                e.a = a;
                e.b = b;
                out.push_back(e);
            } else if (type == 0xE0) {
                XmidiEvent e;
                e.tick = tick;
                e.type = XmidiEvent::PitchBend;
                e.channel = ch;
                e.a = a;
                e.b = b;
                out.push_back(e);
            }
            // 0xA0 aftertouch: ignored.
        } else if (type == 0xC0 || type == 0xD0) {
            if (pos + 1 > evLen) {
                err = "truncated 1-byte event";
                return false;
            }
            std::uint8_t a = ev[pos++];
            if (type == 0xC0) {
                XmidiEvent e;
                e.tick = tick;
                e.type = XmidiEvent::ProgramChange;
                e.channel = ch;
                e.a = a;
                out.push_back(e);
            }
            // 0xD0 channel pressure: ignored.
        } else if (st == 0xFF) { // meta
            if (pos + 1 > evLen) {
                err = "truncated meta";
                return false;
            }
            std::uint8_t mtype = ev[pos++];
            std::uint32_t mlen = 0;
            if (!readVlq(ev, evLen, pos, mlen)) {
                err = "truncated meta length";
                return false;
            }
            if (pos + mlen > evLen) {
                err = "meta overruns EVNT";
                return false;
            }
            if (mtype == 0x2F) { // end of track
                XmidiEvent e;
                e.tick = tick;
                e.type = XmidiEvent::EndOfTrack;
                out.push_back(e);
                return true; // ignore trailing pad bytes
            }
            if (mtype == 0x51 && mlen == 3) { // tempo (parsed, not used)
                XmidiEvent e;
                e.tick = tick;
                e.type = XmidiEvent::Tempo;
                e.tempoUs = (static_cast<std::uint32_t>(ev[pos]) << 16) |
                            (static_cast<std::uint32_t>(ev[pos + 1]) << 8) |
                            static_cast<std::uint32_t>(ev[pos + 2]);
                out.push_back(e);
            }
            pos += mlen;
        } else if (st == 0xF0 || st == 0xF7) { // sysex
            std::uint32_t slen = 0;
            if (!readVlq(ev, evLen, pos, slen)) {
                err = "truncated sysex length";
                return false;
            }
            if (pos + slen > evLen) {
                err = "sysex overruns EVNT";
                return false;
            }
            pos += slen;
        } else {
            err = "unknown status byte in EVNT";
            return false;
        }
    }
    err = "EVNT ended without end-of-track";
    return false;
}

std::uint32_t xmidiTotalTicks(const std::vector<XmidiEvent>& events) {
    for (auto it = events.rbegin(); it != events.rend(); ++it) {
        if (it->type == XmidiEvent::EndOfTrack) return it->tick;
    }
    return events.empty() ? 0 : events.back().tick;
}

double xmidiDurationSeconds(const std::vector<XmidiEvent>& events) {
    return xmidiTotalTicks(events) * kTickSeconds;
}

// ---------------------------------------------------------------------------
// FM program parameters
// ---------------------------------------------------------------------------

FmParams fmParamsForProgram(int patch) {
    FmParams p;
    switch (patch) {
        case 0:   // Acoustic Grand
            p.ratio = 1.0; p.index = 3.0; p.attackMs = 5; p.decayMs = 300;
            p.sustain = 0.4; p.releaseMs = 150; break;
        case 11:  // Music Box
            p.ratio = 1.0; p.index = 1.0; p.attackMs = 2; p.decayMs = 800;
            p.sustain = 0.2; p.releaseMs = 300; break;
        case 22:  // Harmonica
            p.ratio = 1.0; p.index = 2.0; p.attackMs = 30; p.decayMs = 200;
            p.sustain = 0.7; p.releaseMs = 120; break;
        case 24:  // Nylon Guitar
            p.ratio = 1.0; p.index = 2.5; p.attackMs = 3; p.decayMs = 400;
            p.sustain = 0.2; p.releaseMs = 150; break;
        case 47:  // Orchestral Hit
            p.ratio = 1.0; p.index = 4.0; p.attackMs = 5; p.decayMs = 150;
            p.sustain = 0.0; p.releaseMs = 80; break;
        case 50:  // String Ensemble 2
            p.ratio = 1.0; p.index = 1.2; p.attackMs = 80; p.decayMs = 200;
            p.sustain = 0.8; p.releaseMs = 300; break;
        case 52:  // Choir Aahs
            p.ratio = 1.0; p.index = 1.0; p.attackMs = 120; p.decayMs = 200;
            p.sustain = 0.8; p.releaseMs = 300; break;
        case 57:  // Trumpet
            p.ratio = 1.0; p.index = 3.0; p.attackMs = 40; p.decayMs = 150;
            p.sustain = 0.7; p.releaseMs = 120; break;
        case 60:  // French Horn
            p.ratio = 1.0; p.index = 2.0; p.attackMs = 60; p.decayMs = 200;
            p.sustain = 0.7; p.releaseMs = 150; break;
        case 64:  // Soprano Sax
        case 66:  // Alto Sax
            p.ratio = 1.0; p.index = 2.5; p.attackMs = 30; p.decayMs = 200;
            p.sustain = 0.7; p.releaseMs = 120; break;
        case 72:  // Clarinet (odd-harmonic character)
            p.ratio = 3.0; p.index = 1.5; p.attackMs = 20; p.decayMs = 150;
            p.sustain = 0.7; p.releaseMs = 100; break;
        case 74:  // Flute
            p.ratio = 1.0; p.index = 0.7; p.attackMs = 30; p.decayMs = 100;
            p.sustain = 0.8; p.releaseMs = 100; break;
        case 88:  // Pad 1 (new age)
        case 90:  // Pad 3 (polysynth)
            p.ratio = 1.0; p.index = 1.0; p.attackMs = 200; p.decayMs = 300;
            p.sustain = 0.8; p.releaseMs = 400; break;
        case 92:  // FX 5 (soundtrack)
        case 95:  // FX 8 (sci-fi)
        case 97:  // FX 10
            p.ratio = 2.0; p.index = 2.0; p.attackMs = 100; p.decayMs = 300;
            p.sustain = 0.6; p.releaseMs = 300; break;
        case 104: // Sitar
            p.ratio = 1.0; p.index = 3.5; p.attackMs = 2; p.decayMs = 250;
            p.sustain = 0.1; p.releaseMs = 120; break;
        case 108: // Koto
            p.ratio = 1.0; p.index = 3.0; p.attackMs = 2; p.decayMs = 300;
            p.sustain = 0.1; p.releaseMs = 120; break;
        case 117: // Melodic Tom
            p.ratio = 1.0; p.index = 2.0; p.attackMs = 2; p.decayMs = 200;
            p.sustain = 0.0; p.releaseMs = 60; break;
        default:
            p.ratio = 1.0; p.index = 2.0; p.attackMs = 10; p.decayMs = 250;
            p.sustain = 0.5; p.releaseMs = 150; break;
    }
    return p;
}

// ---------------------------------------------------------------------------
// MusicPlayer
// ---------------------------------------------------------------------------

void MusicPlayer::load(std::vector<XmidiEvent> events) {
    events_ = std::move(events);
    totalTicks_ = xmidiTotalTicks(events_);
    nextEvent_ = 0;
    tickPos_ = 0.0;
    playing_ = false;
    stopping_ = false;
    for (auto& v : voices_) v = Voice();
    for (auto& c : channels_) c = ChannelState();
}

void MusicPlayer::clear() {
    events_.clear();
    totalTicks_ = 0;
    nextEvent_ = 0;
    tickPos_ = 0.0;
    playing_ = false;
    stopping_ = false;
    for (auto& v : voices_) v = Voice();
}

void MusicPlayer::start(bool loop) {
    loop_ = loop;
    playing_ = true;
    stopping_ = false;
    tickPos_ = 0.0;
    nextEvent_ = 0;
    for (auto& v : voices_) v = Voice();
    for (auto& c : channels_) c = ChannelState();
    fadeFrom_ = fadeTo_ = masterVolume_;
    fadeTime_ = fadeDur_ = 0.0;
    maxActiveVoices_ = 0;
}

void MusicPlayer::stop(double fadeMs) {
    if (!playing_) return;
    if (fadeMs <= 0) {
        playing_ = false;
        stopping_ = false;
        for (auto& v : voices_) v = Voice();
        return;
    }
    stopping_ = true;
    fadeFrom_ = masterVolume_;
    fadeTo_ = 0.0;
    fadeTime_ = 0.0;
    fadeDur_ = fadeMs / 1000.0;
}

void MusicPlayer::setVolume(int volume127, double fadeMs) {
    double target = clampd(volume127 / 127.0, 0.0, 1.0);
    if (fadeMs <= 0) {
        masterVolume_ = target;
        fadeFrom_ = fadeTo_ = target;
        fadeTime_ = fadeDur_ = 0.0;
        return;
    }
    fadeFrom_ = masterVolume_;
    fadeTo_ = target;
    fadeTime_ = 0.0;
    fadeDur_ = fadeMs / 1000.0;
}

MusicPlayer::Voice* MusicPlayer::allocVoice() {
    for (auto& v : voices_) {
        if (!v.active) return &v;
    }
    // Steal the quietest releasing voice, else the oldest.
    Voice* best = nullptr;
    for (auto& v : voices_) {
        if (v.releasing && (!best || v.env < best->env)) best = &v;
    }
    if (best) return best;
    return &voices_[0];
}

void MusicPlayer::noteOn(int ch, int note, int vel, std::uint32_t lenTicks) {
    if (vel == 0) {
        noteOff(ch, note);
        return;
    }
    // Retrigger an already-sounding (ch, note).
    for (auto& v : voices_) {
        if (v.active && !v.drum && v.channel == ch && v.note == note) {
            v.env = 0.0;
            v.releasing = false;
            v.vel = vel / 127.0;
            v.offTick = tickPos_ + lenTicks;
            v.phase = 0.0;
            v.modPhase = 0.0;
            return;
        }
    }
    Voice* v = allocVoice();
    const ChannelState& cs = channels_[ch];
    *v = Voice();
    v->active = true;
    v->channel = ch;
    v->note = note;
    v->vel = vel / 127.0;
    v->offTick = tickPos_ + lenTicks;
    if (ch == kDrumChannel) {
        v->drum = true;
        // GM drum map (note numbers used by FD2: 36/38/42/46/...).
        if (note == 36 || note == 35) v->drumKind = 0;       // kick
        else if (note == 38 || note == 40) v->drumKind = 1;  // snare
        else if (note == 42 || note == 44) v->drumKind = 2;  // closed hat
        else if (note == 46) v->drumKind = 2;                // open hat
        else if (note == 49 || note == 51 || note == 57) v->drumKind = 3; // crash/ride
        else v->drumKind = 4;                                // tom
        v->freq = midiFreq(note);
        v->attack = 0.002;
        // Drum duration comes from the XMIDI note length (drum hits in
        // FD2 are short: typically 5-11 ticks = 40-90 ms). Without this
        // the 15-hits/s drum pattern overlaps into continuous noise and
        // flattens the song's dynamics (measured in port-run1).
        double durSec = lenTicks * kTickSeconds;
        double lo = 0.02, hi = 0.3;
        if (v->drumKind == 3) { lo = 0.2; hi = 1.0; }        // crash
        else if (v->drumKind == 0) { lo = 0.05; hi = 0.3; }  // kick
        v->decay = clampd(durSec, lo, hi);
        v->sustain = 0.0;
        v->release = 0.05;
    } else {
        FmParams p = fmParamsForProgram(cs.program);
        v->freq = midiFreq(note);
        v->ratio = p.ratio;
        v->index = p.index;
        v->attack = p.attackMs / 1000.0;
        v->decay = p.decayMs / 1000.0;
        v->sustain = p.sustain;
        v->release = p.releaseMs / 1000.0;
    }
}

void MusicPlayer::noteOff(int ch, int note) {
    for (auto& v : voices_) {
        if (v.active && !v.drum && v.channel == ch && v.note == note) {
            if (channels_[ch].sustain) {
                // Held by the sustain pedal; released when it lifts.
                v.releasing = false;
                v.offTick = 1e18; // mark held (re-arm below on pedal-up)
                // Remember it via a sentinel: keep it sounding; the
                // pedal-up handler releases all such voices.
                // (offTick is reused as a "held" marker.)
            } else {
                v.releasing = true;
            }
        }
    }
}

void MusicPlayer::allNotesOff() {
    for (auto& v : voices_) {
        if (v.active) v.releasing = true;
    }
}

void MusicPlayer::fireEvent(const XmidiEvent& ev) {
    switch (ev.type) {
        case XmidiEvent::NoteOn:
            noteOn(ev.channel, ev.a, ev.b, ev.length);
            break;
        case XmidiEvent::ControlChange: {
            ChannelState& cs = channels_[ev.channel];
            switch (ev.a) {
                case 7:  cs.volume = ev.b; break;
                case 10: cs.pan = ev.b; break;
                case 1:  cs.modulation = ev.b; break;
                case 40: { // sustain pedal
                    bool was = cs.sustain;
                    cs.sustain = ev.b >= 64;
                    if (was && !cs.sustain) {
                        // Release notes held by the pedal.
                        for (auto& v : voices_) {
                            if (v.active && !v.drum &&
                                v.channel == ev.channel &&
                                v.offTick >= 1e17) {
                                v.releasing = true;
                            }
                        }
                    }
                    break;
                }
                default: break;
            }
            break;
        }
        case XmidiEvent::ProgramChange:
            channels_[ev.channel].program = ev.a;
            break;
        case XmidiEvent::PitchBend: {
            int v = (ev.b << 7) | ev.a;
            channels_[ev.channel].bend = v;
            break;
        }
        case XmidiEvent::Tempo:
            // Parsed but NOT applied: AIL ignores FF51 (run3).
            break;
        case XmidiEvent::EndOfTrack:
            break;
    }
}

void MusicPlayer::render(float* out, int frames, double sampleRate) {
    if (!playing_ || events_.empty()) return;
    initNoise();
    const double dtPerSample = 1.0 / sampleRate;
    int done = 0;
    while (done < frames) {
        int chunk = std::min(128, frames - done);
        double chunkSec = chunk * dtPerSample;
        // Fade.
        if (fadeDur_ > 0) {
            fadeTime_ += chunkSec;
            double t = clampd(fadeTime_ / fadeDur_, 0.0, 1.0);
            masterVolume_ = fadeFrom_ + (fadeTo_ - fadeFrom_) * t;
            if (t >= 1.0) fadeDur_ = 0.0;
        }
        // Advance the tick position and fire due events.
        tickPos_ += chunkSec / kTickSeconds;
        while (nextEvent_ < events_.size() &&
               events_[nextEvent_].tick <= tickPos_) {
            const XmidiEvent& ev = events_[nextEvent_++];
            if (ev.type == XmidiEvent::EndOfTrack) {
                if (loop_ && totalTicks_ > 0) {
                    // Loop restart: quick-release sounding voices, then
                    // restart from tick 0 (AIL sequence loop).
                    for (auto& v : voices_) {
                        if (v.active) {
                            v.releasing = true;
                            v.release = 0.01;
                        }
                    }
                    tickPos_ -= totalTicks_;
                    nextEvent_ = 0;
                    // Re-fire events at/before the new position.
                    continue;
                }
                playing_ = false;
                stopping_ = false;
                break;
            }
            fireEvent(ev);
        }
        if (!playing_) break;
        // Note lengths expiring inside this chunk.
        for (auto& v : voices_) {
            if (v.active && !v.releasing && !v.drum &&
                v.offTick < 1e17 && tickPos_ >= v.offTick) {
                if (channels_[v.channel].sustain) {
                    v.offTick = 1e18; // held by pedal
                } else {
                    v.releasing = true;
                }
            }
        }
        if (stopping_ && fadeDur_ == 0.0 && masterVolume_ <= 0.0) {
            playing_ = false;
            stopping_ = false;
            for (auto& v : voices_) v = Voice();
            break;
        }
        // Vibrato LFO (5 Hz), shared phase.
        vibratoPhase_ += chunkSec * 5.0;
        if (vibratoPhase_ >= 1.0) vibratoPhase_ -= 1.0;
        double vib = std::sin(2.0 * kPi * vibratoPhase_);
        {
            int active = 0;
            for (const auto& v : voices_)
                if (v.active) ++active;
            if (active > maxActiveVoices_) maxActiveVoices_ = active;
        }
        // Render the chunk.
        for (int i = 0; i < chunk; ++i) {
            double mixL = 0.0, mixR = 0.0;
            for (auto& v : voices_) {
                if (!v.active) continue;
                // ADSR envelope step.
                double dt = dtPerSample;
                if (!v.releasing) {
                    if (v.env < 1.0) {
                        v.env += dt / std::max(v.attack, 1e-4);
                        if (v.env >= 1.0) v.env = 1.0;
                    } else if (v.env > v.sustain) {
                        v.env -= dt / std::max(v.decay, 1e-4) *
                                 (1.0 - v.sustain);
                        if (v.env < v.sustain) v.env = v.sustain;
                    }
                    // A voice that decayed to silence (sustain 0,
                    // e.g. a drum hit) is done: free the slot so it
                    // cannot starve melodic voices.
                    if (v.env <= 0.0 && v.sustain <= 0.0) {
                        v.active = false;
                        continue;
                    }
                } else {
                    v.env -= dt / std::max(v.release, 1e-4);
                    if (v.env <= 0.0) {
                        v.active = false;
                        continue;
                    }
                }
                const ChannelState& cs = channels_[v.channel];
                double chanVol = cs.volume / 127.0;
                double panAngle = (cs.pan / 127.0) * (kPi / 2.0);
                double panL = std::cos(panAngle);
                double panR = std::sin(panAngle);
                double s = 0.0;
                if (v.drum) {
                    // Drum: noise + tonal body.
                    double n = noiseTable[static_cast<int>(v.noisePos) %
                                           44100];
                    v.noisePos += 1.0;
                    switch (v.drumKind) {
                        case 0: { // kick: sine drop 150 -> 50 Hz
                            double f = 50.0 + 100.0 * v.env;
                            v.phase += f * dt;
                            s = std::sin(2.0 * kPi * v.phase) * 0.9 +
                                n * 0.25 * v.env;
                            break;
                        }
                        case 1: // snare: noise + 180 Hz body
                            v.phase += 180.0 * dt;
                            s = n * 0.7 + std::sin(2.0 * kPi * v.phase) * 0.35;
                            break;
                        case 2: // hat: highpassed noise (difference)
                            s = (n - noiseTable[(static_cast<int>(v.noisePos) + 22050) % 44100]) * 0.5;
                            break;
                        case 3: // crash/ride: noise, long
                            s = n * 0.55;
                            break;
                        default: // tom: sine sweep
                            v.phase += (200.0 - 100.0 * (1.0 - v.env)) * dt;
                            s = std::sin(2.0 * kPi * v.phase) * 0.8;
                            break;
                    }
                    s *= v.env * v.vel * 0.55;
                } else {
                    // 2-op FM with pitch bend + vibrato.
                    double bendSemi = (cs.bend - 8192) / 8192.0 * 2.0;
                    double vibDepth = (cs.modulation / 127.0) * 0.01;
                    double f = v.freq * std::pow(2.0, bendSemi / 12.0) *
                               (1.0 + vib * vibDepth);
                    v.modPhase += f * v.ratio * dt;
                    if (v.modPhase >= 1.0) v.modPhase -= 1.0;
                    double mod = std::sin(2.0 * kPi * v.modPhase) * v.index;
                    v.phase += f * dt;
                    if (v.phase >= 1.0) v.phase -= 1.0;
                    s = std::sin(2.0 * kPi * v.phase + mod) * v.env * v.vel;
                }
                mixL += s * chanVol * panL;
                mixR += s * chanVol * panR;
            }
            double m = masterVolume_ * 0.08; // headroom: ~10-20 voices sum
            out[(done + i) * 2 + 0] += static_cast<float>(mixL * m);
            out[(done + i) * 2 + 1] += static_cast<float>(mixR * m);
        }
        done += chunk;
    }
}

// ---------------------------------------------------------------------------
// SFX
// ---------------------------------------------------------------------------

const std::vector<std::uint8_t> SfxBank::kEmpty;

bool SfxBank::load(const std::uint8_t* entryData, std::size_t len,
                   std::string& err) {
    samples_.clear();
    DatArchive arc;
    if (!arc.loadMemory(entryData, len, "FDOTHER entry 31")) {
        err = arc.error();
        return false;
    }
    for (std::size_t i = 0; i < arc.count(); ++i) {
        const std::uint8_t* p = arc.entryData(i);
        samples_.emplace_back(p, p + arc.length(i));
    }
    return true;
}

const std::vector<std::uint8_t>& SfxBank::sample(std::size_t i) const {
    if (i >= samples_.size()) return kEmpty;
    return samples_[i];
}

void SfxPlayer::play(int index, int loopCount) {
    if (!bank_ || index < 0 ||
        static_cast<std::size_t>(index) >= bank_->count()) {
        return;
    }
    const std::vector<std::uint8_t>& s = bank_->sample(
        static_cast<std::size_t>(index));
    if (s.empty()) return;
    // Use a free slot, else steal slot 0 (the original has two handles;
    // a new sample on a busy handle restarts it).
    Slot* slot = nullptr;
    for (auto& sl : slots_) {
        if (!sl.active) {
            slot = &sl;
            break;
        }
    }
    if (!slot) slot = &slots_[0];
    slot->active = true;
    slot->data = s.data();
    slot->len = s.size();
    slot->pos = 0.0;
    slot->loopsLeft = loopCount <= 0 ? 1 : loopCount;
}

void SfxPlayer::stopAll() {
    for (auto& sl : slots_) sl.active = false;
}

void SfxPlayer::render(float* out, int frames, double sampleRate) {
    const double step = SfxBank::kAssumedRateHz / sampleRate; // src samples / frame
    for (int i = 0; i < frames; ++i) {
        double mix = 0.0;
        for (auto& sl : slots_) {
            if (!sl.active) continue;
            std::size_t p0 = static_cast<std::size_t>(sl.pos);
            double frac = sl.pos - p0;
            double v0 = 0.0, v1 = 0.0;
            if (p0 < sl.len) v0 = (sl.data[p0] - 128) / 128.0;
            if (p0 + 1 < sl.len) v1 = (sl.data[p0 + 1] - 128) / 128.0;
            mix += (v0 + (v1 - v0) * frac) * 0.9;
            sl.pos += step;
            if (sl.pos >= sl.len) {
                if (sl.loopsLeft > 1) {
                    sl.loopsLeft--;
                    sl.pos -= sl.len;
                } else {
                    sl.active = false;
                }
            }
        }
        out[i * 2 + 0] += static_cast<float>(mix * 0.5);
        out[i * 2 + 1] += static_cast<float>(mix * 0.5);
    }
}

// ---------------------------------------------------------------------------
// AudioEngine
// ---------------------------------------------------------------------------

bool AudioEngine::init(const std::string& dataDir, std::string& err) {
    dataDir_ = dataDir;
    if (SDL_Init(SDL_INIT_AUDIO) != 0) {
        err = std::string("SDL_Init(audio) failed: ") + SDL_GetError();
        return false;
    }
    // Load FDMUS.DAT + FDOTHER.DAT entry 31 (SFX bank).
    fdmus_ = std::make_unique<DatArchive>();
    std::string path = dataDir_;
    if (!path.empty() && path.back() != '/') path += '/';
    if (!fdmus_->load(path + "FDMUS.DAT")) {
        err = "cannot load FDMUS.DAT: " + fdmus_->error();
        return false;
    }
    DatArchive fdother;
    if (!fdother.load(path + "FDOTHER.DAT")) {
        err = "cannot load FDOTHER.DAT: " + fdother.error();
        return false;
    }
    if (fdother.count() <= 31) {
        err = "FDOTHER.DAT has no entry 31 (SFX bank)";
        return false;
    }
    if (!sfxBank_.load(fdother.entryData(31), fdother.length(31), err)) {
        err = "SFX bank load failed: " + err;
        return false;
    }
    sfx_.setBank(&sfxBank_);

    mutex_ = SDL_CreateMutex();
    if (!mutex_) {
        err = "SDL_CreateMutex failed";
        return false;
    }
    SDL_AudioSpec want, have;
    std::memset(&want, 0, sizeof(want));
    want.freq = static_cast<int>(kSampleRate);
    want.format = AUDIO_S16SYS;
    want.channels = 2;
    want.samples = 1024;
    want.callback = &AudioEngine::audioCallback;
    want.userdata = this;
    device_ = SDL_OpenAudioDevice(nullptr, 0, &want, &have, 0);
    if (!device_) {
        err = std::string("SDL_OpenAudioDevice failed: ") + SDL_GetError();
        return false;
    }
    SDL_PauseAudioDevice(device_, 0);
    return true;
}

void AudioEngine::shutdown() {
    if (device_) {
        SDL_CloseAudioDevice(device_);
        device_ = 0;
    }
    if (mutex_) {
        SDL_DestroyMutex(mutex_);
        mutex_ = nullptr;
    }
    fdmus_.reset();
    currentMusicId_ = -2;
}

bool AudioEngine::playMusic(int id, int loopCount, std::string& err) {
    if (!soundEnabled_) return true; // gated like the original's flag
    if (id == -1) {
        stopMusic();
        return true;
    }
    // Same id as currently playing: no-op (checked under the audio lock
    // because playing() is owned by the callback thread).
    bool alreadyPlaying = false;
    if (mutex_) {
        SDL_LockMutex(mutex_);
        alreadyPlaying = (id == currentMusicId_) && music_.playing();
        SDL_UnlockMutex(mutex_);
    }
    if (alreadyPlaying) return true;
    if (!fdmus_ || id < 0 ||
        static_cast<std::size_t>(id) >= fdmus_->count()) {
        err = "FDMUS entry out of range";
        return false;
    }
    std::vector<XmidiEvent> events;
    if (!parseXmidi(fdmus_->entryData(static_cast<std::size_t>(id)),
                    fdmus_->length(static_cast<std::size_t>(id)), events,
                    err)) {
        err = "XMIDI parse failed for FDMUS entry " + std::to_string(id) +
              ": " + err;
        return false;
    }
    {
        SDL_LockMutex(mutex_);
        Command c;
        c.kind = Command::PlayMusic;
        c.id = id;
        c.loopCount = loopCount;
        c.song = std::move(events);
        pending_.push_back(std::move(c));
        SDL_UnlockMutex(mutex_);
    }
    currentMusicId_ = id;
    return true;
}

void AudioEngine::stopMusic() {
    SDL_LockMutex(mutex_);
    Command c;
    c.kind = Command::StopMusic;
    pending_.push_back(std::move(c));
    SDL_UnlockMutex(mutex_);
    currentMusicId_ = -1;
}

bool AudioEngine::playSfx(int index, int loopCount) {
    if (!soundEnabled_) return true;
    if (index == -1) return true; // original's early return
    SDL_LockMutex(mutex_);
    Command c;
    c.kind = Command::PlaySfx;
    c.id = index;
    c.loopCount = loopCount;
    pending_.push_back(std::move(c));
    SDL_UnlockMutex(mutex_);
    return true;
}

int AudioEngine::maxActiveVoices() {
    if (!mutex_) return 0;
    SDL_LockMutex(mutex_);
    int v = music_.maxActiveVoices();
    SDL_UnlockMutex(mutex_);
    return v;
}

void AudioEngine::setSoundEnabled(bool enabled) {
    SDL_LockMutex(mutex_);
    Command c;
    c.kind = Command::SetEnabled;
    c.id = enabled ? 1 : 0;
    pending_.push_back(std::move(c));
    SDL_UnlockMutex(mutex_);
}

void AudioEngine::audioCallback(void* userdata, std::uint8_t* stream,
                                int len) {
    auto* self = static_cast<AudioEngine*>(userdata);
    self->renderCallback(reinterpret_cast<std::int16_t*>(stream),
                         len / 4); // s16 stereo = 4 bytes/frame
}

void AudioEngine::renderCallback(std::int16_t* out, int frames) {
    SDL_LockMutex(mutex_);
    // Apply pending commands.
    for (const auto& c : pending_) {
        switch (c.kind) {
            case Command::PlayMusic: {
                music_.load(c.song);
                music_.start(c.loopCount == 0);
                if (c.id == 0x10 || c.id == 0x11) {
                    music_.setVolume(127, 0); // instant full volume
                } else {
                    music_.setVolume(0, 0);
                    music_.setVolume(127, 2000); // 2 s fade-in
                }
                break;
            }
            case Command::StopMusic:
                music_.stop(4000); // 4 s fade-out
                break;
            case Command::PlaySfx:
                sfx_.play(c.id, c.loopCount);
                break;
            case Command::SetEnabled:
                soundEnabled_ = c.id != 0;
                if (!soundEnabled_) {
                    music_.stop(0);
                    sfx_.stopAll();
                }
                break;
        }
    }
    pending_.clear();
    // Mix.
    std::vector<float> mix(static_cast<std::size_t>(frames) * 2, 0.0f);
    music_.render(mix.data(), frames, kSampleRate);
    sfx_.render(mix.data(), frames, kSampleRate);
    for (int i = 0; i < frames * 2; ++i) {
        // Soft limiter (tanh): prevents hard digital clipping on
        // polyphonic peaks while leaving normal levels untouched.
        double v = std::tanh(mix[static_cast<std::size_t>(i)]);
        v = clampd(v, -1.0, 1.0);
        out[i] = static_cast<std::int16_t>(v * 32767.0);
    }
    SDL_UnlockMutex(mutex_);
}
