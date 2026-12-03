// SaveFile: byte-compatible FD2.SAV reader/writer (F9).
// See save.h and verification/f9-save/F9-ANALYSIS.md for the format.

#include "save.h"

#include <cstdio>
#include <fstream>

void SaveFile::crypt(std::uint8_t* data, std::size_t len) {
    // FUN_0004df28: dx starts 0x00a5; per byte dx += 0x9014,
    // dx = rol16(dx,3), byte ^= dl. Symmetric.
    std::uint16_t dx = 0x00A5;
    for (std::size_t i = 0; i < len; ++i) {
        dx = static_cast<std::uint16_t>(dx + 0x9014);
        dx = rol16(dx, 3);
        data[i] ^= static_cast<std::uint8_t>(dx & 0xFF);
    }
}

std::uint32_t SaveFile::checksum(const std::uint8_t* decrypted,
                                 std::size_t len) {
    // FUN_0004df09: sum of decrypted[0:kChecksumOff], mod 2^32.
    std::uint32_t sum = 0;
    std::size_t n = len < kChecksumOff ? len : kChecksumOff;
    for (std::size_t i = 0; i < n; ++i) sum += decrypted[i];
    return sum;
}

bool SaveFile::load(const std::string& path) {
    std::ifstream f(path, std::ios::binary | std::ios::ate);
    if (!f) {
        error_ = "cannot open " + path;
        return false;
    }
    std::streamoff sz = f.tellg();
    if (sz != static_cast<std::streamoff>(kSize)) {
        error_ = "bad size " + std::to_string(sz) + " (want " +
                 std::to_string(kSize) + ") in " + path;
        return false;
    }
    f.seekg(0, std::ios::beg);
    if (!f.read(reinterpret_cast<char*>(data_.data()),
                static_cast<std::streamsize>(kSize))) {
        error_ = "cannot read " + path;
        return false;
    }
    crypt(data_.data(), data_.size());
    return true;
}

bool SaveFile::save(const std::string& path) {
    if (!checksumOk()) {
        error_ = "refusing to write: stored checksum mismatch "
                 "(call recomputeChecksum() first)";
        return false;
    }
    std::array<std::uint8_t, kSize> out = data_;
    crypt(out.data(), out.size());
    std::ofstream f(path, std::ios::binary | std::ios::trunc);
    if (!f) {
        error_ = "cannot open " + path + " for writing";
        return false;
    }
    f.write(reinterpret_cast<const char*>(out.data()),
            static_cast<std::streamsize>(out.size()));
    if (!f) {
        error_ = "cannot write " + path;
        return false;
    }
    return true;
}

void SaveFile::recomputeChecksum() {
    std::uint32_t sum = computedChecksum();
    data_[kChecksumOff] = static_cast<std::uint8_t>(sum & 0xFF);
    data_[kChecksumOff + 1] = static_cast<std::uint8_t>((sum >> 8) & 0xFF);
    data_[kChecksumOff + 2] = static_cast<std::uint8_t>((sum >> 16) & 0xFF);
    data_[kChecksumOff + 3] = static_cast<std::uint8_t>((sum >> 24) & 0xFF);
}

bool SaveFile::checksumOk() const {
    return storedChecksum() == computedChecksum();
}

std::uint32_t SaveFile::storedChecksum() const {
    return u32(kChecksumOff);
}

std::uint32_t SaveFile::computedChecksum() const {
    return checksum(data_.data(), data_.size());
}

void SaveFile::setCursor(std::uint8_t x, std::uint8_t y, int camX,
                         int camY) {
    if (camX < 0) camX = cameraX();
    if (camY < 0) camY = cameraY();
    data_[kHeadSinglesOff + 3] = static_cast<std::uint8_t>(camX);
    data_[kHeadSinglesOff + 4] = static_cast<std::uint8_t>(camY);
    data_[kHeadSinglesOff + 5] = x;
    data_[kHeadSinglesOff + 6] = y;
    data_[kHeadSinglesOff + 7] =
        static_cast<std::uint8_t>(x - camX);  // viewport = cursor-camera
    data_[kHeadSinglesOff + 8] =
        static_cast<std::uint8_t>(y - camY);
}

int SaveUnit::equippedWeapon() const {
    // FUN_0001b83d(param==0): first slot with flags bit 0x40 and id<0x80.
    for (std::size_t i = 0; i < 8; ++i)
        if ((itemFlags(i) & 0x40) && itemId(i) < 0x80)
            return static_cast<int>(itemId(i));
    return -1;
}

int SaveUnit::equippedArmor() const {
    // FUN_0001b83d(param!=0): first slot with flags bit 0x40 and id>0x7f.
    for (std::size_t i = 0; i < 8; ++i)
        if ((itemFlags(i) & 0x40) && itemId(i) > 0x7F)
            return static_cast<int>(itemId(i));
    return -1;
}

int SaveUnit::carriedCount() const {
    // FUN_0001b8a6 / FUN_0001b9de: slots with flags bit 0x80 clear.
    int n = 0;
    for (std::size_t i = 0; i < 8; ++i)
        if ((itemFlags(i) & 0x80) == 0) ++n;
    return n;
}
