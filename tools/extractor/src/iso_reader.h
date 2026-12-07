#pragma once
// Clean-room ISO-9660 + Joliet (UCS-2BE) + Raw Mode-1/Mode-2 2352-byte CD image reader
// Zero external dependencies, zero OS mounting / zero admin privileges required.
// Supports both file-backed .iso/.bin/.img and in-memory .iso buffers (e.g. .iso inside .zip).

#include <algorithm>
#include <cctype>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <map>
#include <memory>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>

#include "zip_reader.h"

namespace shark {

struct IsoExtent {
    uint32_t lba = 0;
    uint32_t size = 0;
};

struct IsoEntry {
    std::string name; // normalized forward-slash relative path
    uint64_t size = 0;
    std::vector<IsoExtent> extents; // single extent for 99.9% of files; multi-extent supported
};

class IsoArchive {
public:
    bool open(const std::filesystem::path& path) {
        is_memory_ = false;
        path_ = path;
        mem_.clear();
        std::ifstream ifs(path, std::ios::binary | std::ios::ate);
        if (!ifs) return false;
        file_size_ = static_cast<uint64_t>(ifs.tellg());
        return parse_from_stream(&ifs);
    }

    bool open_memory(std::vector<uint8_t> data, const std::string& label = "<memory.iso>") {
        is_memory_ = true;
        path_ = std::filesystem::path(label);
        mem_ = std::move(data);
        file_size_ = mem_.size();
        return parse_from_stream(nullptr);
    }

    const std::vector<IsoEntry>& entries() const { return entries_; }
    const std::filesystem::path& path() const { return path_; }
    uint32_t sector_size() const { return sector_size_; }
    uint32_t data_offset() const { return data_offset_; }
    bool is_memory() const { return is_memory_; }

    // True when a single-extent entry sits contiguously on disk at (lba * 2048) for zero-copy streaming
    bool can_direct_slice(const IsoEntry& e, uint64_t& out_offset, uint64_t& out_size) const {
        if (is_memory_ || sector_size_ != 2048 || data_offset_ != 0) return false;
        if (e.extents.size() != 1) return false;
        out_offset = uint64_t(e.extents[0].lba) * 2048ULL;
        out_size = e.size;
        return (out_offset + out_size <= file_size_);
    }

    // Read first `max_bytes` of an ISO entry (used for fast PKZIP magic probing on 8.3 ISO-9660 images)
    std::vector<uint8_t> read_prefix(const IsoEntry& e, size_t max_bytes) const {
        size_t want = static_cast<size_t>(std::min<uint64_t>(e.size, max_bytes));
        std::vector<uint8_t> out;
        out.reserve(want);
        if (want == 0) return out;

        std::unique_ptr<std::ifstream> ifs;
        if (!is_memory_) {
            ifs = std::make_unique<std::ifstream>(path_, std::ios::binary);
            if (!(*ifs)) return out;
        }
        uint8_t sec[2048];
        for (const auto& ex : e.extents) {
            uint32_t rem = ex.size;
            uint32_t lba = ex.lba;
            while (rem > 0 && out.size() < want) {
                if (!read_sector(ifs.get(), lba++, sec)) return out;
                size_t chunk = std::min<size_t>({2048u, rem, want - out.size()});
                out.insert(out.end(), sec, sec + chunk);
                rem -= static_cast<uint32_t>(chunk);
            }
            if (out.size() >= want) break;
        }
        return out;
    }

    // Read full bytes of an ISO entry (thread-safe: opens its own stream when file-backed)
    std::vector<uint8_t> read_entry(const IsoEntry& e) const {
        if (e.size > (1024ULL << 20)) {
            throw std::runtime_error("ISO entry exceeds 1 GiB safety limit: " + e.name);
        }
        std::vector<uint8_t> out;
        out.reserve(static_cast<size_t>(e.size));
        if (e.size == 0) return out;

        std::unique_ptr<std::ifstream> ifs;
        if (!is_memory_) {
            ifs = std::make_unique<std::ifstream>(path_, std::ios::binary);
            if (!(*ifs)) throw std::runtime_error("Cannot open ISO image: " + path_.string());
        }

        // Fast path for contiguous 2048-byte sector disk images
        uint64_t off = 0, sz = 0;
        if (can_direct_slice(e, off, sz)) {
            out.resize(static_cast<size_t>(sz));
            ifs->seekg(static_cast<std::streamoff>(off));
            ifs->read(reinterpret_cast<char*>(out.data()), static_cast<std::streamsize>(sz));
            if (static_cast<uint64_t>(ifs->gcount()) != sz) {
                throw std::runtime_error("Truncated ISO entry: " + e.name);
            }
            return out;
        }

        uint8_t sec[2048];
        for (const auto& ex : e.extents) {
            uint32_t rem = ex.size;
            uint32_t lba = ex.lba;
            while (rem > 0) {
                if (!read_sector(ifs.get(), lba++, sec)) {
                    throw std::runtime_error("Truncated ISO sector for: " + e.name);
                }
                size_t chunk = std::min<size_t>(2048u, rem);
                out.insert(out.end(), sec, sec + chunk);
                rem -= static_cast<uint32_t>(chunk);
            }
        }
        return out;
    }

private:
    static uint32_t rd32_le(const uint8_t* p) {
        return uint32_t(p[0]) | (uint32_t(p[1]) << 8) | (uint32_t(p[2]) << 16) | (uint32_t(p[3]) << 24);
    }

    bool read_sector(std::ifstream* ifs, uint32_t lba, uint8_t out2048[2048]) const {
        uint64_t pos = uint64_t(lba) * uint64_t(sector_size_) + uint64_t(data_offset_);
        if (pos + 2048ULL > file_size_) return false;
        if (is_memory_) {
            std::memcpy(out2048, mem_.data() + pos, 2048);
            return true;
        }
        if (!ifs) return false;
        ifs->clear();
        ifs->seekg(static_cast<std::streamoff>(pos));
        ifs->read(reinterpret_cast<char*>(out2048), 2048);
        return ifs->gcount() == 2048;
    }

    bool detect_sector_geometry(std::ifstream* ifs) {
        struct Geom { uint32_t sec; uint32_t off; };
        static const Geom kGeoms[] = {
            {2048, 0},   // Standard ISO-9660
            {2352, 16},  // Raw Mode 1 / 2352
            {2352, 24},  // Raw Mode 2 XA Form 1 / 2352
            {2336, 8},   // Mode 2 / 2336
        };
        uint8_t sec[2048];
        for (const auto& g : kGeoms) {
            sector_size_ = g.sec;
            data_offset_ = g.off;
            if (read_sector(ifs, 16, sec) && std::memcmp(sec + 1, "CD001", 5) == 0) {
                return true;
            }
        }
        return false;
    }

    static std::string decode_iso_name(const uint8_t* raw, size_t len, bool is_joliet) {
        std::string s;
        if (is_joliet) {
            // UCS-2BE / UTF-16BE -> UTF-8 (ASCII-safe for Prism3D paths)
            for (size_t i = 0; i + 1 < len; i += 2) {
                uint16_t ch = (uint16_t(raw[i]) << 8) | uint16_t(raw[i + 1]);
                if (ch == 0) break;
                if (ch < 0x80) {
                    s.push_back(static_cast<char>(ch));
                } else if (ch < 0x800) {
                    s.push_back(static_cast<char>(0xC0 | (ch >> 6)));
                    s.push_back(static_cast<char>(0x80 | (ch & 0x3F)));
                } else {
                    s.push_back(static_cast<char>(0xE0 | (ch >> 12)));
                    s.push_back(static_cast<char>(0x80 | ((ch >> 6) & 0x3F)));
                    s.push_back(static_cast<char>(0x80 | (ch & 0x3F)));
                }
            }
        } else {
            s.assign(reinterpret_cast<const char*>(raw), len);
        }
        // Strip ISO-9660 file version suffix ";1" and trailing bare "."
        size_t semi = s.find(';');
        if (semi != std::string::npos) s.resize(semi);
        while (!s.empty() && s.back() == '.') s.pop_back();
        return s;
    }

    bool parse_directory(std::ifstream* ifs, uint32_t dir_lba, uint32_t dir_size,
                         const std::string& prefix, bool is_joliet, int depth,
                         std::set<uint32_t>& visited_lbas,
                         std::vector<IsoEntry>& out_entries) const {
        if (depth > 24 || dir_size == 0 || dir_size > (32u << 20)) return true;
        if (!visited_lbas.insert(dir_lba).second) return true; // cycle guard

        uint32_t num_secs = (dir_size + 2047u) / 2048u;
        std::vector<uint8_t> buf(size_t(num_secs) * 2048u);
        for (uint32_t s = 0; s < num_secs; ++s) {
            if (!read_sector(ifs, dir_lba + s, buf.data() + size_t(s) * 2048u)) {
                return false;
            }
        }

        // Accumulate multi-extent entries within this directory by lowercase path
        std::map<std::string, size_t> pending_idx;

        size_t pos = 0;
        while (pos < dir_size) {
            uint8_t rec_len = buf[pos];
            if (rec_len == 0) {
                // Zero padding to next 2048-byte sector boundary
                size_t next_sec = ((pos / 2048u) + 1u) * 2048u;
                if (next_sec <= pos || next_sec >= dir_size) break;
                pos = next_sec;
                continue;
            }
            if (pos + rec_len > buf.size() || rec_len < 34) break;

            const uint8_t* r = buf.data() + pos;
            uint32_t ext_lba = rd32_le(r + 2);
            uint32_t ext_size = rd32_le(r + 10);
            uint8_t flags = r[25];
            uint8_t id_len = r[32];
            pos += rec_len;

            if (33u + id_len > rec_len) continue;
            // Skip "." (0x00) and ".." (0x01) self/parent directory entries
            if (id_len == 1 && (r[33] == 0x00 || r[33] == 0x01)) continue;

            std::string name = decode_iso_name(r + 33, id_len, is_joliet);
            if (name.empty() || name == "." || name == "..") continue;

            std::string full = prefix.empty() ? name : (prefix + "/" + name);
            full = normalize_vpath(full);
            if (!is_safe_relpath(full)) continue;

            bool is_dir = (flags & 0x02) != 0;
            if (is_dir) {
                parse_directory(ifs, ext_lba, ext_size, full, is_joliet, depth + 1, visited_lbas, out_entries);
            } else {
                std::string key = to_lower_ascii(full);
                auto it = pending_idx.find(key);
                if (it != pending_idx.end()) {
                    auto& ie = out_entries[it->second];
                    ie.extents.push_back({ext_lba, ext_size});
                    ie.size += ext_size;
                } else {
                    IsoEntry ie;
                    ie.name = full;
                    ie.size = ext_size;
                    ie.extents.push_back({ext_lba, ext_size});
                    pending_idx[key] = out_entries.size();
                    out_entries.push_back(std::move(ie));
                }
            }
        }
        return true;
    }

    bool parse_from_stream(std::ifstream* ifs) {
        entries_.clear();
        if (file_size_ < 17ULL * 2048ULL) return false;
        if (!detect_sector_geometry(ifs)) return false;

        bool has_pvd = false, has_joliet = false;
        uint32_t pvd_root_lba = 0, pvd_root_size = 0;
        uint32_t jol_root_lba = 0, jol_root_size = 0;

        uint8_t vd[2048];
        for (uint32_t lba = 16; lba < 64; ++lba) {
            if (!read_sector(ifs, lba, vd)) break;
            if (std::memcmp(vd + 1, "CD001", 5) != 0) break;
            uint8_t vtype = vd[0];
            if (vtype == 0xFF) break; // Volume Descriptor Set Terminator
            if (vtype == 0x01 && !has_pvd) {
                has_pvd = true;
                pvd_root_lba = rd32_le(vd + 156 + 2);
                pvd_root_size = rd32_le(vd + 156 + 10);
            } else if (vtype == 0x02) {
                // Check Joliet UCS-2 escape sequence at offset 88: 25 2F (40|43|45)
                if (vd[88] == 0x25 && vd[89] == 0x2F &&
                    (vd[90] == 0x40 || vd[90] == 0x43 || vd[90] == 0x45)) {
                    has_joliet = true;
                    jol_root_lba = rd32_le(vd + 156 + 2);
                    jol_root_size = rd32_le(vd + 156 + 10);
                }
            }
        }

        if (has_joliet && jol_root_lba > 0 && jol_root_size > 0) {
            std::set<uint32_t> vis;
            parse_directory(ifs, jol_root_lba, jol_root_size, "", true, 0, vis, entries_);
        }
        if (entries_.empty() && has_pvd && pvd_root_lba > 0 && pvd_root_size > 0) {
            std::set<uint32_t> vis;
            parse_directory(ifs, pvd_root_lba, pvd_root_size, "", false, 0, vis, entries_);
        }
        return !entries_.empty();
    }

    bool is_memory_ = false;
    std::filesystem::path path_;
    std::vector<uint8_t> mem_;
    uint64_t file_size_ = 0;
    uint32_t sector_size_ = 2048;
    uint32_t data_offset_ = 0;
    std::vector<IsoEntry> entries_;
};

} // namespace shark
