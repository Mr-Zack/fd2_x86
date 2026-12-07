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
            // The 0xFFFD pause belongs to the NEXT line, not the one
            // ending here: the original types the line before the
            // 0xFFFD, then pauses before the following line (T3:
            // e33 s1 b0's paused page shows 3 lines, not 2 -- the
            // 0xFFFD at body[41] follows line 2's 12 glyphs). So
            // flush first, then mark the next line as pauseBefore.
            // (Setting pauseNext before flush() mis-assigns the
            // pause to the line that just ended.)
            bool wasPause = (v == kPause);
            flush();
            if (wasPause) pauseNext = true;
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
    // Kinsoku: a line consisting of a single closing punctuation
    // (comma 370, closing quote 561) cannot start a line in CJK
    // typesetting, so the original appends it to the previous line
    // instead of starting a new row -- but only when the merged line
    // still fits at the margin (first line holds 13 glyphs; the
    // continuation indent holds 12). Evidence (T3): e1 s0 b2's
    // single-comma line merges into the 12-glyph line before it
    // (13 glyphs at x=95, the margin, since 13 at the indent would
    // overflow the right edge), while e33 s0 b0's single closing
    // quote does NOT merge (its line is already 13 glyphs; 14 would
    // overflow even at the margin). A line behind a pause is never
    // merged (the pause must stay attached to its own line).
    for (std::size_t i = 1; i < block.lines.size(); ++i) {
        TextBlock::Line& ln = block.lines[i];
        if (ln.glyphs.size() != 1 || ln.pauseBefore) continue;
        std::uint16_t g = ln.glyphs[0];
        if (g != 370 && g != 561) continue;
        TextBlock::Line& prev = block.lines[i - 1];
        if (prev.glyphs.size() + 1 > 13) continue;
        prev.glyphs.push_back(g);
        block.lines.erase(block.lines.begin() +
                          static_cast<std::ptrdiff_t>(i));
        --i;
    }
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
    // Measured from the original's own frames (T3, 2026-12-03;
    // step-001/002/004/007, e32/e1/wild pages agree). The F6 geometry
    // had the bottom box 14 px too high (fill y101-185, box y100-187);
    // the original's bottom box is fill y115-194, box y112-198, and
    // the top box is box y2-87 (fill y5-84). Text lineYs were already
    // right (the text matched 96.8% in T2) and are unchanged.
    // Frame (both boxes, x4-315): 3-row top border (light 189, dark
    // 99, black 0), fill, bottom border (black, light, dark; the
    // bottom box adds a 4th black row). Side borders are 4 columns:
    // outer = text index 205, dark 99, light 189, inner black 0
    // (mirrored on the right). Corner chamfer pixels (a grey ramp at
    // x5-6/x12-14 and x304-306/x313-314) are NOT reproduced -- the
    // renderer draws solid bevel colours there (residual, ~60 px/box).
    DialogGeometry g;
    if (side == DialogSide::Top) {
        g.boxX0 = 4; g.boxY0 = 2; g.boxX1 = 315; g.boxY1 = 87;
        g.fillX0 = 8; g.fillY0 = 5; g.fillX1 = 311; g.fillY1 = 84;
        g.lineY[0] = 9; g.lineY[1] = 28; g.lineY[2] = 47; g.lineY[3] = 66;
        g.firstLineX0 = 15; g.contLineX0 = 31; g.rightEdge = 223;
        g.portraitX0 = 232; g.portraitY0 = 5; g.portraitX1 = 311;
        g.portraitY1 = 84;
        g.moreX0 = 112; g.moreY0 = 72; g.moreX1 = 124; g.moreY1 = 80;
    } else {
        g.boxX0 = 4; g.boxY0 = 112; g.boxX1 = 315; g.boxY1 = 198;
        g.fillX0 = 8; g.fillY0 = 115; g.fillX1 = 311; g.fillY1 = 194;
        g.lineY[0] = 119; g.lineY[1] = 138; g.lineY[2] = 157; g.lineY[3] = 176;
        g.firstLineX0 = 95; g.contLineX0 = 111; g.rightEdge = 303;
        g.portraitX0 = 8; g.portraitY0 = 115; g.portraitX1 = 87;
        g.portraitY1 = 194;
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
    // The box shows the most recent lines that have typed glyphs.
    // The current line shows only its typed prefix.
    std::size_t last = lineIdx_;
    if (last >= lines_.size()) last = lines_.size() - 1;
    // When paused (or just advanced) at the start of a line, that
    // line has no typed glyphs yet; the visible window ends at the
    // previous line (the last one with typed glyphs). Without this
    // the window shifts up one line and the bottom row is blank:
    // T3 showed the paused page as lines 1-2 + blank instead of
    // lines 0-2. (A complete block has lineIdx_ == lines_.size(),
    // so the guard lineIdx_ < lines_.size() leaves it alone.)
    if (glyphIdx_ == 0 && last > 0 && lineIdx_ < lines_.size())
        last = lineIdx_ - 1;
    // Window size: 3 lines normally (the F6 scrolling window), but
    // 4 lines when a no-pause block's lines were formed by explicit
    // 0xFFFE breaks rather than capacity wrapping -- the original
    // shows all 4 lines (the 4th at y=66 top / y=176 bottom) instead
    // of scrolling. Evidence (T3): e1 s1 b1 (lines 6/9/11/3) and
    // e1 s0 b2 (8/12/1/6, merged to 8/13/6) show every line, while
    // e32 s8 b1 (13/12/12/2, all capacity-full) scrolls to the last
    // 3. A block with a pause keeps the 3-line window (its pages are
    // split by the pause, and the resumed page is a 3-line window).
    std::size_t window = 3;
    {
        bool hasPause = false;
        bool hasExplicitBreak = false;
        for (std::size_t i = 0; i < lines_.size(); ++i) {
            if (lines_[i].pauseBefore) hasPause = true;
            std::size_t cap = (i == 0) ? 13 : 12;
            if (i + 1 < lines_.size() &&
                lines_[i].glyphs.size() < cap)
                hasExplicitBreak = true;
        }
        if (!hasPause && hasExplicitBreak && lines_.size() <= 4)
            window = 4;
    }
    std::size_t first = (last >= window - 1) ? last - (window - 1) : 0;
    for (std::size_t li = first; li <= last; ++li) {
        VisibleLine vl;
        vl.isFirstLine = (li == 0);
        // Margin (firstLineX0) for the first line, for a line made
        // overlong by the kinsoku merge (more glyphs than the line's
        // own capacity: 13 for the first line, 12 for the rest --
        // a merged 13-glyph continuation line would overflow the
        // right edge at the continuation indent), and for the line
        // after an overlong line (the layout stays at the margin
        // once it shifts there -- T3: e1 s0 b2).
        std::size_t cap = (li == 0) ? 13 : 12;
        bool overlong = lines_[li].glyphs.size() > cap;
        std::size_t prevCap = (li - 1 == 0) ? 13 : 12;
        bool prevOverlong =
            li > 0 && lines_[li - 1].glyphs.size() > prevCap;
        vl.useMargin = vl.isFirstLine || overlong || prevOverlong;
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
    // Fill + bevel frame (measured from the original, T3).
    // Fill: the fill rect. Frame: 3-row top border (light 189, dark
    // 99, black 0), 4-column side borders (outer = text index 205,
    // dark 99, light 189, inner black 0; mirrored on the right), and
    // a bottom border (black, light, dark; the bottom box adds a 4th
    // black row). Side borders run the full box height; the top and
    // bottom border rows run between the side borders' inner black
    // columns. The corner chamfer pixels (a grey ramp at x5-6/x12-14
    // and x304-306/x313-314) are drawn as solid bevel colours
    // (residual, ~60 px/box); the outer column's colour cycles with
    // the original's palette (the port draws static index 205).
    auto put = [&](int x, int y, std::uint8_t v) {
        if (x >= 0 && x < Framebuffer::kWidth && y >= 0 &&
            y < Framebuffer::kHeight)
            fb.data()[static_cast<std::size_t>(y) * Framebuffer::kWidth +
                      x] = v;
    };
    for (int y = geom_.fillY0; y <= geom_.fillY1; ++y)
        for (int x = geom_.fillX0; x <= geom_.fillX1; ++x)
            fb.data()[static_cast<std::size_t>(y) * Framebuffer::kWidth +
                      x] = fill_;
    // Side borders, full box height.
    for (int y = geom_.boxY0; y <= geom_.boxY1; ++y) {
        put(geom_.fillX0 - 4, y, text_);
        put(geom_.fillX0 - 3, y, borderDark_);
        put(geom_.fillX0 - 2, y, borderLight_);
        put(geom_.fillX0 - 1, y, 0);
        put(geom_.fillX1 + 1, y, 0);
        put(geom_.fillX1 + 2, y, borderDark_);
        put(geom_.fillX1 + 3, y, borderLight_);
        put(geom_.fillX1 + 4, y, text_);
    }
    // Top border rows (between the side borders' inner columns).
    const std::uint8_t kTop[3] = {borderLight_, borderDark_, 0};
    for (int i = 0; i < 3; ++i) {
        int y = geom_.fillY0 - 3 + i;
        for (int x = geom_.fillX0 - 1; x <= geom_.fillX1 + 1; ++x)
            put(x, y, kTop[i]);
    }
    // Bottom border rows (between the side borders' inner columns).
    // Row 1 black, row 2 light, row 3 dark, row 4 (bottom box only,
    // when boxY1 reaches it) black.
    const std::uint8_t kBottom[4] = {0, borderLight_, borderDark_, 0};
    for (int i = 0; i < 4; ++i) {
        int y = geom_.fillY1 + 1 + i;
        if (y > geom_.boxY1) break;
        for (int x = geom_.fillX0 - 1; x <= geom_.fillX1 + 1; ++x)
            put(x, y, kBottom[i]);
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
        int x0 = lines[li].useMargin ? geom_.firstLineX0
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
