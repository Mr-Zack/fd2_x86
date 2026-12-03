// F6 text: FDTXT decoder + font-table glyph blitter + dialog renderer.
// See text.h for the format and layout documentation.
#include "text.h"

#include <cstring>

namespace {

// Control codes in the FDTXT u16 stream.
constexpr std::uint16_t kLineBreak = 0xFFFE;  // line break (+0x00B5)
constexpr std::uint16_t kPause = 0xFFFD;      // pause + line break (+0x00B5)
constexpr std::uint16_t kCtrlParam = 0x00B5;  // parameter after FFFE/FFFD
constexpr std::uint16_t kEnd = 0xFFFF;        // end of sub-string
constexpr std::uint16_t kBlockMin = 0xFFEC;   // block headers 0xFFEC..0xFFEF
constexpr std::uint16_t kBlockMax = 0xFFEF;

std::uint16_t rd16(const std::uint8_t* p) {
    return static_cast<std::uint16_t>(p[0] |
                                      (static_cast<std::uint16_t>(p[1]) << 8));
}

}  // namespace

// --- FDTXT parsing -------------------------------------------------

bool flowBlockLines(TextBlock& block, std::string& error) {
    block.lines.clear();
    TextBlock::Line cur;
    bool firstLine = true;
    bool pauseNext = false;
    auto lineCap = [&]() { return firstLine ? 13 : 12; };
    auto flush = [&]() {
        if (!cur.glyphs.empty() || pauseNext) {
            cur.pauseBefore = pauseNext;
            block.lines.push_back(cur);
            cur = TextBlock::Line();
            pauseNext = false;
            firstLine = false;
        }
    };
    for (std::size_t i = 0; i < block.body.size(); ++i) {
        std::uint16_t v = block.body[i];
        if (v == kLineBreak || v == kPause) {
            if (v == kPause) pauseNext = true;
            flush();
            // The control parameter (0x00B5, a blank glyph used as a
            // marker) usually follows, but it is OPTIONAL: e1 s0 has
            // an 0xFFFE followed directly by a glyph (0x0248) with no
            // 0x00B5, so skip it only when present.
            if (i + 1 < block.body.size() &&
                block.body[i + 1] == kCtrlParam) {
                ++i;  // skip the parameter
            }
        } else if (v == kCtrlParam) {
            // A 0x00B5 NOT immediately after 0xFFFE/0xFFFD is a
            // genuine glyph index (it occurs in plain strings, e.g.
            // entry 0's index table, where 0xB5 = glyph 181). The
            // glyph is blank (0 ink), so rendering it is a no-op
            // except for advancing the cursor one cell.
            if (static_cast<int>(cur.glyphs.size()) >= lineCap()) {
                flush();
            }
            cur.glyphs.push_back(v);
        } else if (v >= kBlockMin) {
            // Unknown 0xFFxx controls 0xFFFA/0xFFFB/0xFFFC occur only
            // in entry 0 (a non-dialog text type); their semantics
            // are not decoded, so they are skipped rather than
            // rendered. Any other 0xFFxx value here is a real error.
            if (v == 0xFFFA || v == 0xFFFB || v == 0xFFFC) {
                continue;
            }
            error = "FDTXT: unexpected control 0x" + std::to_string(v) +
                    " in block body";
            return false;
        } else {
            if (static_cast<int>(cur.glyphs.size()) >= lineCap()) {
                flush();
            }
            cur.glyphs.push_back(v);
        }
    }
    flush();
    // An empty body is legal (entry 0 has 89 empty sub-strings that
    // are just [0xFFFF]); it yields a block with no display lines.
    return true;
}

bool FdText::load(const DatArchive& fdtext, std::string& error) {
    data_ = nullptr;
    len_ = 0;
    subs_.clear();
    entryOffsets_.clear();
    if (fdtext.count() != 34) {
        error = "FDTXT: expected 34 entries, got " +
                std::to_string(fdtext.count());
        return false;
    }
    // The archive bytes are owned by the DatArchive; keep the file
    // base pointer (the caller must keep the archive alive while
    // this FdText is used). entryData(0) already includes entry 0's
    // file offset, so subtract it back to the base.
    data_ = fdtext.entryData(0) - fdtext.offset(0);
    len_ = static_cast<std::size_t>(fdtext.offset(fdtext.count() - 1) +
                                    fdtext.length(fdtext.count() - 1));
    for (std::size_t ei = 0; ei < fdtext.count(); ++ei) {
        entryOffsets_.push_back(fdtext.offset(ei));
        const std::uint8_t* d = fdtext.entryData(ei);
        std::size_t l = fdtext.length(ei);
        if (l < 2) {
            error = "FDTXT: entry " + std::to_string(ei) + " too short";
            return false;
        }
        std::uint16_t first = rd16(d);
        if (first % 2 != 0 || first < 2 || first > l) {
            error = "FDTXT: entry " + std::to_string(ei) +
                    " bad sub-offset table first value";
            return false;
        }
        std::size_t nsub = first / 2;
        std::vector<std::pair<std::uint32_t, std::uint32_t>> subs;
        subs.reserve(nsub);
        for (std::size_t si = 0; si < nsub; ++si) {
            std::uint32_t s = rd16(d + si * 2);
            std::uint32_t e = (si + 1 < nsub)
                                  ? rd16(d + (si + 1) * 2)
                                  : static_cast<std::uint32_t>(l);
            if (s > e || e > l) {
                error = "FDTXT: entry " + std::to_string(ei) + " sub " +
                        std::to_string(si) + " bad range";
                return false;
            }
            subs.emplace_back(s, e - s);
        }
        subs_.push_back(std::move(subs));
    }
    return true;
}

bool FdText::parseSub(std::size_t entry, std::size_t sub,
                      std::vector<TextBlock>& out,
                      std::string& error) const {
    out.clear();
    if (entry >= subs_.size() || sub >= subs_[entry].size() ||
        data_ == nullptr) {
        error = "FDTXT: no such sub-string";
        return false;
    }
    std::uint32_t eo = entryOffsets_[entry];
    std::uint32_t so = subs_[entry][sub].first;
    std::uint32_t sl = subs_[entry][sub].second;
    const std::uint8_t* p = data_ + eo + so;
    if (sl % 2 != 0 || sl == 0) {
        error = "FDTXT: sub-string length is not a positive even number";
        return false;
    }
    std::size_t n = sl / 2;
    std::vector<std::uint16_t> u(n);
    for (std::size_t i = 0; i < n; ++i) u[i] = rd16(p + i * 2);
    // Two sub-string kinds:
    //  - Dialog: starts with a block header (0xFFEC..0xFFEF); a
    //    sequence of blocks, ending with 0xFFFF.
    //  - Plain: starts with a glyph index (no header); a single
    //    glyph string (labels, names, quoted lines) ending with
    //    0xFFFF. Found in e26 s2/s3, e27 s17..s23, e29 s0, e31
    //    s2..s45, and all of entry 0 (a glyph-index reference
    //    table). Parsed as one block with header 0.
    if (u[0] < kBlockMin || u[0] > kBlockMax) {
        TextBlock blk;
        blk.header = 0;
        blk.speaker = 0;
        std::size_t i = 0;
        while (i < n && u[i] != kEnd) {
            blk.body.push_back(u[i]);
            ++i;
        }
        if (i >= n) {
            error = "FDTXT: plain sub-string has no 0xFFFF end marker";
            return false;
        }
        if (i + 1 != n) {
            error = "FDTXT: trailing data after the 0xFFFF end marker";
            return false;
        }
        if (!flowBlockLines(blk, error)) return false;
        out.push_back(std::move(blk));
        return true;
    }
    // Split into blocks on the header codes; the sub-string must end
    // with 0xFFFF and every block must start with a header.
    std::size_t i = 0;
    while (i < n) {
        std::uint16_t v = u[i];
        if (v == kEnd) {
            ++i;
            break;
        }
        if (v < kBlockMin || v > kBlockMax) {
            error = "FDTXT: expected a block header at offset " +
                    std::to_string(i);
            return false;
        }
        if (i + 1 >= n) {
            error = "FDTXT: block header without a speaker byte";
            return false;
        }
        TextBlock blk;
        blk.header = v;
        blk.speaker = u[i + 1];
        i += 2;
        // Body runs until the next header or the end marker.
        while (i < n && u[i] != kEnd &&
               (u[i] < kBlockMin || u[i] > kBlockMax)) {
            blk.body.push_back(u[i]);
            ++i;
        }
        if (!flowBlockLines(blk, error)) return false;
        out.push_back(std::move(blk));
    }
    if (i != n) {
        error = "FDTXT: trailing data after the 0xFFFF end marker";
        return false;
    }
    if (out.empty()) {
        error = "FDTXT: sub-string has no blocks";
        return false;
    }
    return true;
}

std::size_t FdText::totalSubs() const {
    std::size_t n = 0;
    for (const auto& e : subs_) n += e.size();
    return n;
}

// --- Font table ----------------------------------------------------

bool FontTable::load(const std::uint8_t* data, std::size_t len,
                     std::string& error) {
    if (len < static_cast<std::size_t>(kGlyphCount) * kGlyphBytes) {
        error = "font table: entry too short for 1824 glyphs";
        return false;
    }
    data_ = data;
    return true;
}

void FontTable::glyphBitmap(std::uint16_t index,
                            std::uint8_t* out) const {
    const std::uint8_t* g = data_ + static_cast<std::size_t>(index) *
                                        kGlyphBytes;
    for (int y = 0; y < 16; ++y) {
        std::uint8_t b0 = g[y * 2], b1 = g[y * 2 + 1];
        for (int x = 0; x < 8; ++x)
            out[y * 16 + x] = (b0 >> (7 - x)) & 1;
        for (int x = 0; x < 8; ++x)
            out[y * 16 + 8 + x] = (b1 >> (7 - x)) & 1;
    }
}

// --- Dialog geometry ------------------------------------------------

DialogGeometry dialogGeometry(DialogSide side) {
    DialogGeometry g;
    if (side == DialogSide::Top) {
        g.boxX0 = 4; g.boxY0 = 4; g.boxX1 = 315; g.boxY1 = 87;
        g.fillX0 = 8; g.fillY0 = 5; g.fillX1 = 311; g.fillY1 = 85;
        g.lineY[0] = 9; g.lineY[1] = 28; g.lineY[2] = 47;
        g.firstLineX0 = 15; g.contLineX0 = 31; g.rightEdge = 223;
        g.portraitX0 = 230; g.portraitY0 = 5; g.portraitX1 = 319;
        g.portraitY1 = 99;
        g.moreX0 = 112; g.moreY0 = 72; g.moreX1 = 124; g.moreY1 = 80;
    } else {
        g.boxX0 = 4; g.boxY0 = 100; g.boxX1 = 315; g.boxY1 = 187;
        g.fillX0 = 8; g.fillY0 = 101; g.fillX1 = 311; g.fillY1 = 185;
        g.lineY[0] = 119; g.lineY[1] = 138; g.lineY[2] = 157;
        g.firstLineX0 = 95; g.contLineX0 = 111; g.rightEdge = 303;
        g.portraitX0 = 0; g.portraitY0 = 100; g.portraitX1 = 99;
        g.portraitY1 = 195;
        g.moreX0 = 193; g.moreY0 = 182; g.moreX1 = 205; g.moreY1 = 190;
    }
    return g;
}

// --- Dialog player --------------------------------------------------

void DialogPlayer::startBlock(const TextBlock& block) {
    lines_ = block.lines;
    lineIdx_ = 0;
    glyphIdx_ = 0;
    paused_ = false;
    typed_ = 0;
    total_ = 0;
    for (const auto& l : lines_) total_ += static_cast<int>(l.glyphs.size());
    // A block whose first line is marked pauseBefore starts paused
    // (does not occur in the verified data, but be safe).
    if (!lines_.empty() && lines_[0].pauseBefore) paused_ = true;
}

bool DialogPlayer::typeStep() {
    if (lines_.empty() || complete() || paused_) return false;
    // Advance past fully-typed lines.
    while (lineIdx_ < lines_.size() &&
           glyphIdx_ >= lines_[lineIdx_].glyphs.size()) {
        ++lineIdx_;
        glyphIdx_ = 0;
        if (lineIdx_ < lines_.size() && lines_[lineIdx_].pauseBefore) {
            paused_ = true;
            return false;
        }
    }
    if (lineIdx_ >= lines_.size()) return false;
    ++glyphIdx_;
    ++typed_;
    return true;
}

bool DialogPlayer::keyAdvance() {
    if (lines_.empty()) return false;
    if (paused_) {
        // Resume after an 0xFFFD pause.
        paused_ = false;
        return false;
    }
    if (complete()) return true;  // advance to the next block
    // Typing in progress: Return/Space skips the rest of the block
    // (discards the untyped tail; verified in the F6 baseline: a
    // Return during typing jumps to the next sentence).
    typed_ = total_;
    lineIdx_ = lines_.size();
    glyphIdx_ = 0;
    return false;
}

bool DialogPlayer::complete() const {
    return typed_ >= total_ && total_ > 0;
}

std::vector<DialogPlayer::VisibleLine> DialogPlayer::visibleLines() const {
    std::vector<VisibleLine> out;
    if (lines_.empty()) return out;
    // The box shows the most recent 3 lines that have typed glyphs.
    // The current line shows only its typed prefix.
    std::size_t last = lineIdx_;
    if (last >= lines_.size()) last = lines_.size() - 1;
    std::size_t first = (last >= 2) ? last - 2 : 0;
    for (std::size_t li = first; li <= last; ++li) {
        VisibleLine vl;
        vl.isFirstLine = (li == 0);
        std::size_t n = lines_[li].glyphs.size();
        if (li == lineIdx_ && lineIdx_ < lines_.size())
            n = glyphIdx_;
        // A skipped (keyAdvance) block shows all lines complete.
        if (typed_ >= total_ && total_ > 0) n = lines_[li].glyphs.size();
        vl.glyphs.assign(lines_[li].glyphs.begin(),
                         lines_[li].glyphs.begin() +
                             static_cast<std::ptrdiff_t>(n));
        if (!vl.glyphs.empty() || li == last) out.push_back(std::move(vl));
    }
    return out;
}

bool DialogPlayer::moreFollows() const {
    if (lines_.empty()) return false;
    // More text follows when the block is not complete, or when the
    // last visible line is not the block's last line.
    if (!complete()) return true;
    std::size_t last = lineIdx_;
    if (last >= lines_.size()) last = lines_.size() - 1;
    return last + 1 < lines_.size();
}

// --- Dialog renderer ------------------------------------------------

DialogRenderer::DialogRenderer(const FontTable& font, DialogSide side)
    : font_(font), geom_(dialogGeometry(side)) {}

void DialogRenderer::setPaletteIndices(std::uint8_t text,
                                       std::uint8_t shadow,
                                       std::uint8_t fill,
                                       std::uint8_t borderLight,
                                       std::uint8_t borderDark,
                                       std::uint8_t more) {
    text_ = text; shadow_ = shadow; fill_ = fill;
    borderLight_ = borderLight; borderDark_ = borderDark; more_ = more;
}

void DialogRenderer::setPortrait(const Image* portrait, int x, int y) {
    portrait_ = portrait;
    portraitX_ = x;
    portraitY_ = y;
}

void DialogRenderer::render(Framebuffer& fb,
                            const DialogPlayer& player) const {
    // Fill + border (the border is the light frame on the left/right
    // and the two lines at the bottom; the top edge is the fill).
    for (int y = geom_.fillY0; y <= geom_.fillY1; ++y)
        for (int x = geom_.fillX0; x <= geom_.fillX1; ++x)
            fb.data()[static_cast<std::size_t>(y) * Framebuffer::kWidth +
                      x] = fill_;
    for (int y = geom_.boxY0; y <= geom_.boxY1; ++y) {
        for (int x = geom_.boxX0; x < geom_.fillX0; ++x)
            fb.data()[static_cast<std::size_t>(y) * Framebuffer::kWidth +
                      x] = borderLight_;
        for (int x = geom_.fillX1 + 1; x <= geom_.boxX1; ++x)
            fb.data()[static_cast<std::size_t>(y) * Framebuffer::kWidth +
                      x] = borderLight_;
    }
    // Bottom border: light line then dark line (measured).
    int by = geom_.fillY1 + 1;
    if (by <= geom_.boxY1) {
        for (int x = geom_.boxX0; x <= geom_.boxX1; ++x)
            fb.data()[static_cast<std::size_t>(by) * Framebuffer::kWidth +
                      x] = borderLight_;
    }
    if (by + 1 <= geom_.boxY1) {
        for (int x = geom_.boxX0; x <= geom_.boxX1; ++x)
            fb.data()[static_cast<std::size_t>(by + 1) *
                          Framebuffer::kWidth +
                      x] = borderDark_;
    }
    // Portrait (if supplied; otherwise the area stays dialog fill).
    if (portrait_ != nullptr) {
        fb.blit(*portrait_, portraitX_, portraitY_);
    }
    // Text: shadow first, then main. The shadow is the glyph blitted
    // twice in the shadow colour: at (+1,-1) and at (+1,0) (down-left
    // and straight down), verified pixel-exact against the original;
    // the main glyph is drawn over it and wins where they coincide.
    auto lines = player.visibleLines();
    for (std::size_t li = 0; li < lines.size(); ++li) {
        int y = geom_.lineY[li];
        int x0 = lines[li].isFirstLine ? geom_.firstLineX0
                                       : geom_.contLineX0;
        for (std::size_t gi = 0; gi < lines[li].glyphs.size(); ++gi) {
            std::uint16_t idx = lines[li].glyphs[gi];
            if (!font_.valid(idx)) continue;
            std::uint8_t bits[256];
            font_.glyphBitmap(idx, bits);
            int gx = x0 + static_cast<int>(gi) * 16;
            for (int dy = 0; dy < 16; ++dy) {
                for (int dx = 0; dx < 16; ++dx) {
                    if (!bits[dy * 16 + dx]) continue;
                    for (int s = 0; s < 2; ++s) {
                        int sx = gx + dx + (s == 0 ? -1 : 0);
                        int sy = y + dy + 1;
                        if (sx >= 0 && sx < Framebuffer::kWidth &&
                            sy >= 0 && sy < Framebuffer::kHeight)
                            fb.data()[static_cast<std::size_t>(sy) *
                                          Framebuffer::kWidth +
                                      sx] = shadow_;
                    }
                    int mx = gx + dx, my = y + dy;
                    if (mx >= 0 && mx < Framebuffer::kWidth && my >= 0 &&
                        my < Framebuffer::kHeight)
                        fb.data()[static_cast<std::size_t>(my) *
                                      Framebuffer::kWidth +
                                  mx] = text_;
                }
            }
        }
    }
    // "More" triangle (downward) when more text follows. Measured
    // shape (top box): 9 rows, half-widths 2,6,6,4,4,2,2,0,0 centred
    // on the text area; the bottom box uses the same shape shifted
    // to its geometry.
    if (player.moreFollows()) {
        static const int kHalf[9] = {2, 6, 6, 4, 4, 2, 2, 0, 0};
        int cx = (geom_.moreX0 + geom_.moreX1) / 2;
        for (int r = 0; r < 9; ++r) {
            int y = geom_.moreY0 + r;
            if (y > geom_.moreY1) break;
            int w = kHalf[r];
            for (int x = cx - w; x <= cx + w; ++x) {
                if (x >= 0 && x < Framebuffer::kWidth && y >= 0 &&
                    y < Framebuffer::kHeight)
                    fb.data()[static_cast<std::size_t>(y) *
                                  Framebuffer::kWidth +
                              x] = more_;
            }
        }
    }
}
