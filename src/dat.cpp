#include "dat.h"

#include <cstring>
#include <fstream>

namespace {
std::uint32_t readU32LE(const std::uint8_t* p) {
    return static_cast<std::uint32_t>(p[0]) |
           (static_cast<std::uint32_t>(p[1]) << 8) |
           (static_cast<std::uint32_t>(p[2]) << 16) |
           (static_cast<std::uint32_t>(p[3]) << 24);
}
}  // namespace

bool DatArchive::load(const std::string& path) {
    path_ = path;
    error_.clear();
    data_.clear();
    offsets_.clear();

    std::ifstream in(path, std::ios::binary | std::ios::ate);
    if (!in) {
        error_ = "cannot open file";
        return false;
    }
    std::streamoff size = in.tellg();
    if (size < 10) {
        error_ = "file too small (<10 bytes)";
        return false;
    }
    data_.resize(static_cast<std::size_t>(size));
    in.seekg(0, std::ios::beg);
    if (!in.read(reinterpret_cast<char*>(data_.data()), size)) {
        error_ = "read failed";
        data_.clear();
        return false;
    }
    return parse();
}

bool DatArchive::loadMemory(const std::uint8_t* data, std::size_t len,
                            const std::string& displayPath) {
    path_ = displayPath;
    error_.clear();
    data_.clear();
    offsets_.clear();
    if (len < 10) {
        error_ = "data too small (<10 bytes)";
        return false;
    }
    data_.assign(data, data + len);
    return parse();
}

bool DatArchive::parse() {
    if (std::memcmp(data_.data(), "LLLLLL", 6) != 0) {
        error_ = "bad magic (not LLLLLL)";
        return false;
    }

    std::uint32_t firstOff = readU32LE(data_.data() + 6);
    if (firstOff < 10 || (firstOff - 6) % 4 != 0) {
        error_ = "first offset not of the form 6+4*N";
        return false;
    }
    std::size_t nTable = (firstOff - 6) / 4;
    if (6 + 4 * nTable + 4 > data_.size()) {
        error_ = "offset table overruns file";
        return false;
    }
    std::vector<std::uint32_t> table(nTable);
    for (std::size_t i = 0; i < nTable; ++i) {
        table[i] = readU32LE(data_.data() + 6 + 4 * i);
    }
    if (table[0] != firstOff) {
        error_ = "first offset inconsistent";
        return false;
    }
    // Trailing end sentinel equal to the file size (verified on all 5 DATs).
    if (!table.empty() && table.back() == data_.size()) {
        table.pop_back();
    }
    if (table.empty()) {
        error_ = "no entries after removing sentinel";
        return false;
    }
    for (std::size_t i = 1; i < table.size(); ++i) {
        if (table[i] <= table[i - 1]) {
            error_ = "offsets not strictly increasing";
            return false;
        }
    }
    if (table.back() >= data_.size()) {
        error_ = "last offset beyond file";
        return false;
    }
    offsets_ = std::move(table);
    return true;
}
