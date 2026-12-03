#pragma once
// DatArchive: read-only loader for FD2 *.DAT archives (F1).
// Format (verified 2026-12-02, see analysis/DAT-VERIFICATION.md):
//   bytes 0..5 : magic "LLLLLL"
//   bytes 6..  : u32 LE offset table; the LAST table value is an end
//                sentinel equal to the file size, so real entries =
//                table values before the sentinel.
//   entry i spans [offset[i], offset[i+1]); the last entry ends at EOF.
// This class performs NO semantic conversion or decoding: entry bytes
// are returned exactly as stored. Callers (F4/F5/F6/F8) interpret them.

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

class DatArchive {
public:
    // Loads and validates the archive. Returns false (and sets error_)
    // on: file unreadable, too small, bad magic, malformed offset table
    // (first offset not of the form 6+4*N, non-increasing offsets, or a
    // last entry not ending at EOF).
    bool load(const std::string& path);

    // Same validation, but from bytes already in memory (used for
    // nested archives, e.g. FDOTHER.DAT entry 7, which is itself a
    // whole TITLE.DAT file). displayPath is only used in error text.
    bool loadMemory(const std::uint8_t* data, std::size_t len,
                    const std::string& displayPath);

    const std::string& error() const { return error_; }
    const std::string& path() const { return path_; }

    std::size_t fileSize() const { return data_.size(); }
    std::size_t count() const { return offsets_.size(); }

    // Byte offset / length of entry i (i < count()).
    std::uint32_t offset(std::size_t i) const { return offsets_.at(i); }
    std::size_t length(std::size_t i) const {
        std::uint32_t end = (i + 1 < offsets_.size())
                                ? offsets_[i + 1]
                                : static_cast<std::uint32_t>(data_.size());
        return end - offsets_.at(i);
    }

    // Raw entry bytes, no conversion. Pointer stays valid while this
    // archive lives and is not reloaded.
    const std::uint8_t* entryData(std::size_t i) const {
        return data_.data() + offsets_.at(i);
    }
    std::vector<std::uint8_t> entryCopy(std::size_t i) const {
        const std::uint8_t* p = entryData(i);
        return std::vector<std::uint8_t>(p, p + length(i));
    }

private:
    std::string path_;
    std::string error_;
    std::vector<std::uint8_t> data_;
    std::vector<std::uint32_t> offsets_;

    // Validates data_ as an LLLLLL archive and fills offsets_.
    bool parse();
};
