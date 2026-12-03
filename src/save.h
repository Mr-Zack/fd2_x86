#pragma once
// SaveFile: byte-compatible FD2.SAV reader/writer (F9).
// Format (verified 2026-12-03, see verification/f9-save/F9-ANALYSIS.md):
//   22987 bytes (0x59CB), whole file XOR-encrypted (FUN_0004df28) with a
//   32-bit checksum (FUN_0004df09) stored LE at 0x59c7:
//     checksum = sum(decrypted[0:0x59c7]) mod 2^32.
//   Cipher: dx starts 0x00a5; per byte dx += 0x9014, dx = rol16(dx,3),
//   byte ^= dl. Symmetric; one continuous stream over the whole file.
//   Layout: HEAD [0,0x3104) = full snapshot (opaque block [0x3a55],
//   roster [0x3bf7] at +0x08a3, live units [0x3a45] at +0x12a3,
//   [0x3ad5] at +0x30a3, 18 singles at +0x30c3), then 4 slots x 2600 B
//   at 0x312b + k*0xA28 (roster copy + chapter/count/u32/4 option bytes
//   + 30 B never-written tail), then a 35 B stale footer + checksum.
//   A slot is empty iff its chapter byte (slot+0xA00) == 0xFF.
//   Unit record is 0x50 bytes, identical to the runtime layout
//   (0x3a45 + unit*0x50); see SaveUnit below.
// This class performs NO semantic conversion: opaque regions (the
// [0x3a55] block, slot tails, footer) are round-tripped verbatim.
// Callers interpret fields through the accessors.

#include <array>
#include <cstddef>
#include <cstdint>
#include <string>

class SaveFile {
public:
    static constexpr std::size_t kSize = 0x59CB;         // 22987
    static constexpr std::size_t kChecksumOff = 0x59C7;  // u32 LE
    static constexpr std::size_t kHeadSinglesOff = 0x30C3;
    static constexpr std::size_t kRosterOff = 0x08A3;    // head roster
    static constexpr std::size_t kLiveOff = 0x12A3;      // head live units
    static constexpr std::size_t kSlotBase = 0x312B;
    static constexpr std::size_t kSlotSize = 0xA28;      // 2600
    static constexpr std::size_t kSlotCount = 4;
    static constexpr std::size_t kUnitSize = 0x50;       // 80
    static constexpr std::size_t kMaxUnits = 32;

    // --- Cipher / checksum (operate on raw file bytes) ----------------
    // Decrypts/encrypts len bytes in place (same operation, symmetric).
    static void crypt(std::uint8_t* data, std::size_t len);
    // Sum of the first kChecksumOff decrypted bytes, mod 2^32.
    static std::uint32_t checksum(const std::uint8_t* decrypted,
                                  std::size_t len);
    static std::uint16_t rol16(std::uint16_t v, unsigned n) {
        return static_cast<std::uint16_t>((v << n) | (v >> (16 - n)));
    }

    // --- Load / save ---------------------------------------------------
    // Loads path, decrypts, checks size. Returns false (and sets
    // error_) if the file is unreadable or not exactly kSize bytes.
    // A bad checksum does NOT fail the load: checksumOk() reports it,
    // and save() refuses to write until it is fixed by recompute().
    bool load(const std::string& path);
    // Recomputes the checksum, encrypts, writes the whole file.
    // Returns false (sets error_) if checksumOk() is false or the
    // write fails. Call recomputeChecksum() first to fix a bad input.
    bool save(const std::string& path);
    // Recompute the stored checksum from the current decrypted bytes.
    void recomputeChecksum();

    const std::string& error() const { return error_; }
    bool checksumOk() const;
    std::uint32_t storedChecksum() const;
    std::uint32_t computedChecksum() const;

    // Decrypted bytes (read-only view for byte-level comparisons).
    const std::uint8_t* data() const { return data_.data(); }
    std::size_t size() const { return data_.size(); }

    // --- HEAD singles (offsets are file offsets into the head) --------
    std::uint8_t headByte(std::size_t off) const { return data_.at(off); }
    std::uint8_t chapter() const { return data_[kHeadSinglesOff + 2]; }
    std::uint8_t liveCount() const { return data_[kHeadSinglesOff + 1]; }
    std::uint8_t rosterCount() const { return data_[kHeadSinglesOff + 9]; }
    std::uint32_t field3bf3() const { return u32(kHeadSinglesOff + 10); }
    std::uint8_t cameraX() const { return data_[kHeadSinglesOff + 3]; }
    std::uint8_t cameraY() const { return data_[kHeadSinglesOff + 4]; }
    std::uint8_t cursorX() const { return data_[kHeadSinglesOff + 5]; }
    std::uint8_t cursorY() const { return data_[kHeadSinglesOff + 6]; }
    std::uint8_t cursorViewX() const { return data_[kHeadSinglesOff + 7]; }
    std::uint8_t cursorViewY() const { return data_[kHeadSinglesOff + 8]; }
    // Options (also in slots at +0xA06..0xA09): 0x1aab, 0x3af9, 0x1e61,
    // 0x1e62 in slot order; head order is 0x3af9, 0x1aab, 0x1e61, 0x1e62.
    std::uint8_t option(std::size_t i) const {
        return data_[kHeadSinglesOff + 14 + i];
    }

    // --- Units ----------------------------------------------------------
    // Live unit i (0 <= i < liveCount()); roster unit i (0 <= i < 32).
    // The returned pointer aliases this object's decrypted bytes.
    const std::uint8_t* liveUnitRaw(std::size_t i) const {
        return data_.data() + kLiveOff + i * kUnitSize;
    }
    const std::uint8_t* rosterUnitRaw(std::size_t i) const {
        return data_.data() + kRosterOff + i * kUnitSize;
    }
    std::uint8_t* liveUnitRawMut(std::size_t i) {
        return data_.data() + kLiveOff + i * kUnitSize;
    }

    // --- Slots ----------------------------------------------------------
    bool slotEmpty(std::size_t k) const {
        return slotChapter(k) == 0xFF;
    }
    std::uint8_t slotChapter(std::size_t k) const {
        return data_[slotOff(k) + 0xA00];
    }
    std::uint8_t slotCount(std::size_t k) const {
        return data_[slotOff(k) + 0xA01];
    }
    std::uint32_t slotField3bf3(std::size_t k) const {
        return u32(slotOff(k) + 0xA02);
    }
    std::uint8_t slotOption(std::size_t k, std::size_t i) const {
        return data_[slotOff(k) + 0xA06 + i];
    }
    const std::uint8_t* slotRosterRaw(std::size_t k, std::size_t i) const {
        return data_.data() + slotOff(k) + i * kUnitSize;
    }
    static std::size_t slotOff(std::size_t k) {
        return kSlotBase + k * kSlotSize;
    }

    // --- Mutators (head singles) ---------------------------------------
    // Sets the map cursor and keeps camera/viewport consistent:
    // camera defaults to the current camera; viewport = cursor-camera.
    // Pass explicit camX/camY to reproduce an observed state exactly
    // (e.g. L6: cursor (13,17), camera (4,11), viewport (9,6)).
    void setCursor(std::uint8_t x, std::uint8_t y, int camX = -1,
                   int camY = -1);

    // --- Little-endian helpers -----------------------------------------
    std::uint16_t u16(std::size_t off) const {
        return static_cast<std::uint16_t>(data_[off] |
                                          (data_[off + 1] << 8));
    }
    std::uint32_t u32(std::size_t off) const {
        return static_cast<std::uint32_t>(data_[off]) |
               (static_cast<std::uint32_t>(data_[off + 1]) << 8) |
               (static_cast<std::uint32_t>(data_[off + 2]) << 16) |
               (static_cast<std::uint32_t>(data_[off + 3]) << 24);
    }

private:
    std::array<std::uint8_t, kSize> data_{};
    std::string error_;
};

// SaveUnit: field accessors over one 0x50-byte unit record (runtime
// layout 0x3a45 + unit*0x50; identical in the save file). The pointer
// is borrowed; the record is not copied.
struct SaveUnit {
    const std::uint8_t* p = nullptr;  // 0x50 bytes

    bool valid() const { return p != nullptr; }
    std::uint8_t x() const { return p[0x00]; }
    std::uint8_t y() const { return p[0x01]; }
    std::uint8_t icon() const { return p[0x02]; }
    std::uint8_t facing() const { return p[0x03]; }
    std::uint8_t flags() const { return p[0x05]; }
    std::uint8_t faction() const { return p[0x06]; }  // 2 friend, 0 enemy
    std::uint8_t cls() const { return p[0x07]; }
    // Item/weapon slots +0x0a..0x19: 8 x [flags, id].
    std::uint8_t itemFlags(std::size_t i) const { return p[0x0A + 2 * i]; }
    std::uint8_t itemId(std::size_t i) const { return p[0x0B + 2 * i]; }
    // First slot with flags bit 0x40 and id < 0x80 (weapon), or -1.
    int equippedWeapon() const;
    // First slot with flags bit 0x40 and id >= 0x80 (armor), or -1.
    int equippedArmor() const;
    // Slots with flags bit 0x80 clear (carried/displayed items).
    int carriedCount() const;
    std::uint8_t critIdx() const { return p[0x20]; }
    std::uint8_t lv() const { return p[0x21]; }
    std::uint8_t mv() const { return p[0x3B]; }
    std::uint8_t ex() const { return p[0x3C]; }
    std::uint8_t baseAp() const { return p[0x37]; }
    std::uint8_t baseDp() const { return p[0x39]; }
    std::uint8_t baseEv() const { return p[0x3E]; }
    std::uint16_t u16At(std::size_t off) const {
        return static_cast<std::uint16_t>(p[off] | (p[off + 1] << 8));
    }
    std::uint16_t hp() const { return u16At(0x40); }
    std::uint16_t maxHp() const { return u16At(0x42); }
    std::uint16_t mp() const { return u16At(0x44); }
    std::uint16_t maxMp() const { return u16At(0x46); }
    std::uint16_t ap() const { return u16At(0x48); }
    std::uint16_t dp() const { return u16At(0x4A); }
    std::uint16_t hit() const { return u16At(0x4C); }
    std::uint16_t ev() const { return u16At(0x4E); }
};
