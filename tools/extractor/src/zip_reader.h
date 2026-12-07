#pragma once
// Clean-room SHA-256, CRC-32, RFC 1951 DEFLATE, ZIP32/ZIP64 reader, and VirtualFS
// Zero external dependencies (C++20 standard library only).

#include <algorithm>
#include <array>
#include <cctype>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <functional>
#include <map>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

namespace shark {

// ---------------------------------------------------------------------------
// CRC-32 (IEEE 802.3)
// ---------------------------------------------------------------------------
inline uint32_t crc32_bytes(const uint8_t* data, size_t len, uint32_t seed = 0) {
    static const std::array<uint32_t, 256> table = []() {
        std::array<uint32_t, 256> t{};
        for (uint32_t i = 0; i < 256; ++i) {
            uint32_t c = i;
            for (int k = 0; k < 8; ++k) {
                c = (c & 1) ? (0xEDB88320u ^ (c >> 1)) : (c >> 1);
            }
            t[i] = c;
        }
        return t;
    }();
    uint32_t c = ~seed;
    for (size_t i = 0; i < len; ++i) {
        c = table[(c ^ data[i]) & 0xFFu] ^ (c >> 8);
    }
    return ~c;
}

// ---------------------------------------------------------------------------
// SHA-256 (FIPS 180-4)
// ---------------------------------------------------------------------------
class Sha256 {
public:
    Sha256() { reset(); }

    void reset() {
        h_ = {
            0x6a09e667u, 0xbb67ae85u, 0x3c6ef372u, 0xa54ff53au,
            0x510e527fu, 0x9b05688cu, 0x1f83d9abu, 0x5be0cd19u
        };
        bitlen_ = 0;
        buf_len_ = 0;
    }

    void update(const uint8_t* data, size_t len) {
        size_t i = 0;
        while (i < len) {
            size_t take = std::min(len - i, 64 - buf_len_);
            std::memcpy(buf_.data() + buf_len_, data + i, take);
            buf_len_ += take;
            i += take;
            if (buf_len_ == 64) {
                transform(buf_.data());
                bitlen_ += 512;
                buf_len_ = 0;
            }
        }
    }

    void update(const std::string& s) {
        update(reinterpret_cast<const uint8_t*>(s.data()), s.size());
    }

    std::string final_hex() {
        uint64_t total_bits = bitlen_ + static_cast<uint64_t>(buf_len_) * 8;
        buf_[buf_len_++] = 0x80;
        if (buf_len_ > 56) {
            std::memset(buf_.data() + buf_len_, 0, 64 - buf_len_);
            transform(buf_.data());
            buf_len_ = 0;
        }
        std::memset(buf_.data() + buf_len_, 0, 56 - buf_len_);
        for (int i = 0; i < 8; ++i) {
            buf_[56 + i] = static_cast<uint8_t>((total_bits >> ((7 - i) * 8)) & 0xFFu);
        }
        transform(buf_.data());

        static const char hex[] = "0123456789abcdef";
        std::string out(64, '0');
        for (int i = 0; i < 8; ++i) {
            for (int j = 0; j < 8; ++j) {
                out[i * 8 + j] = hex[(h_[i] >> ((7 - j) * 4)) & 0xFu];
            }
        }
        return out;
    }

private:
    static inline uint32_t rotr(uint32_t x, uint32_t n) { return (x >> n) | (x << (32 - n)); }

    void transform(const uint8_t block[64]) {
        static const uint32_t K[64] = {
            0x428a2f98u,0x71374491u,0xb5c0fbcfu,0xe9b5dba5u,0x3956c25bu,0x59f111f1u,0x923f82a4u,0xab1c5ed5u,
            0xd807aa98u,0x12835b01u,0x243185beu,0x550c7dc3u,0x72be5d74u,0x80deb1feu,0x9bdc06a7u,0xc19bf174u,
            0xe49b69c1u,0xefbe4786u,0x0fc19dc6u,0x240ca1ccu,0x2de92c6fu,0x4a7484aau,0x5cb0a9dcu,0x76f988dau,
            0x983e5152u,0xa831c66du,0xb00327c8u,0xbf597fc7u,0xc6e00bf3u,0xd5a79147u,0x06ca6351u,0x14292967u,
            0x27b70a85u,0x2e1b2138u,0x4d2c6dfcu,0x53380d13u,0x650a7354u,0x766a0abbu,0x81c2c92eu,0x92722c85u,
            0xa2bfe8a1u,0xa81a664bu,0xc24b8b70u,0xc76c51a3u,0xd192e819u,0xd6990624u,0xf40e3585u,0x106aa070u,
            0x19a4c116u,0x1e376c08u,0x2748774cu,0x34b0bcb5u,0x391c0cb3u,0x4ed8aa4au,0x5b9cca4fu,0x682e6ff3u,
            0x748f82eeu,0x78a5636fu,0x84c87814u,0x8cc70208u,0x90befffau,0xa4506cebu,0xbef9a3f7u,0xc67178f2u
        };
        uint32_t w[64];
        for (int i = 0; i < 16; ++i) {
            w[i] = (uint32_t(block[i * 4]) << 24) | (uint32_t(block[i * 4 + 1]) << 16) |
                   (uint32_t(block[i * 4 + 2]) << 8) | uint32_t(block[i * 4 + 3]);
        }
        for (int i = 16; i < 64; ++i) {
            uint32_t s0 = rotr(w[i - 15], 7) ^ rotr(w[i - 15], 18) ^ (w[i - 15] >> 3);
            uint32_t s1 = rotr(w[i - 2], 17) ^ rotr(w[i - 2], 19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16] + s0 + w[i - 7] + s1;
        }
        uint32_t a = h_[0], b = h_[1], c = h_[2], d = h_[3];
        uint32_t e = h_[4], f = h_[5], g = h_[6], h = h_[7];
        for (int i = 0; i < 64; ++i) {
            uint32_t S1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
            uint32_t ch = (e & f) ^ ((~e) & g);
            uint32_t temp1 = h + S1 + ch + K[i] + w[i];
            uint32_t S0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
            uint32_t maj = (a & b) ^ (a & c) ^ (b & c);
            uint32_t temp2 = S0 + maj;
            h = g; g = f; f = e; e = d + temp1;
            d = c; c = b; b = a; a = temp1 + temp2;
        }
        h_[0] += a; h_[1] += b; h_[2] += c; h_[3] += d;
        h_[4] += e; h_[5] += f; h_[6] += g; h_[7] += h;
    }

    std::array<uint32_t, 8> h_{};
    uint64_t bitlen_ = 0;
    std::array<uint8_t, 64> buf_{};
    size_t buf_len_ = 0;
};

inline std::string sha256_file(const std::filesystem::path& p) {
    std::ifstream ifs(p, std::ios::binary);
    if (!ifs) throw std::runtime_error("Cannot open file for SHA-256: " + p.string());
    Sha256 hasher;
    std::vector<uint8_t> buf(1 << 18);
    while (ifs) {
        ifs.read(reinterpret_cast<char*>(buf.data()), static_cast<std::streamsize>(buf.size()));
        std::streamsize got = ifs.gcount();
        if (got > 0) hasher.update(buf.data(), static_cast<size_t>(got));
    }
    return hasher.final_hex();
}

// ---------------------------------------------------------------------------
// RFC 1951 Raw DEFLATE Decompressor (clean-room)
// ---------------------------------------------------------------------------
namespace detail {

struct BitStream {
    const uint8_t* data;
    size_t size;
    size_t byte_pos = 0;
    uint64_t bit_buf = 0;
    int bit_cnt = 0;

    void fill(int need) {
        while (bit_cnt < need && byte_pos < size) {
            bit_buf |= static_cast<uint64_t>(data[byte_pos++]) << bit_cnt;
            bit_cnt += 8;
        }
    }
    uint32_t read_bits(int n) {
        if (n == 0) return 0;
        fill(n);
        if (bit_cnt < n) throw std::runtime_error("DEFLATE: unexpected EOF");
        uint32_t v = static_cast<uint32_t>(bit_buf & ((1ULL << n) - 1ULL));
        bit_buf >>= n;
        bit_cnt -= n;
        return v;
    }
    void align_byte() {
        int drop = bit_cnt & 7;
        bit_buf >>= drop;
        bit_cnt -= drop;
    }
    uint16_t read_u16_aligned() {
        align_byte();
        uint16_t lo = static_cast<uint16_t>(read_bits(8));
        uint16_t hi = static_cast<uint16_t>(read_bits(8));
        return static_cast<uint16_t>(lo | (hi << 8));
    }
};

struct HuffTable {
    static constexpr int MAX_BITS = 15;
    std::array<int, MAX_BITS + 1> count{};
    std::vector<int> symbols;

    void build(const int* lengths, int num_syms) {
        count.fill(0);
        for (int i = 0; i < num_syms; ++i) {
            if (lengths[i] < 0 || lengths[i] > MAX_BITS)
                throw std::runtime_error("DEFLATE: invalid code length");
            count[lengths[i]]++;
        }
        count[0] = 0;
        std::array<int, MAX_BITS + 1> offs{};
        int total = 0;
        for (int b = 1; b <= MAX_BITS; ++b) {
            offs[b] = total;
            total += count[b];
        }
        symbols.assign(total, 0);
        for (int s = 0; s < num_syms; ++s) {
            int len = lengths[s];
            if (len > 0) {
                symbols[offs[len]++] = s;
            }
        }
    }

    int decode(BitStream& bs) const {
        int code = 0;
        int first = 0;
        int index = 0;
        for (int len = 1; len <= MAX_BITS; ++len) {
            code |= static_cast<int>(bs.read_bits(1));
            int c = count[len];
            if (code - c < first) {
                return symbols[index + (code - first)];
            }
            index += c;
            first = (first + c) << 1;
            code <<= 1;
        }
        throw std::runtime_error("DEFLATE: invalid Huffman code");
    }
};

inline void inflate_huffman_block(BitStream& bs, const HuffTable& litlen, const HuffTable& dist,
                                  std::vector<uint8_t>& out) {
    static const uint16_t len_base[29] = {
        3,4,5,6,7,8,9,10,11,13,15,17,19,23,27,31,35,43,51,59,67,83,99,115,131,163,195,227,258
    };
    static const uint8_t len_extra[29] = {
        0,0,0,0,0,0,0,0,1,1,1,1,2,2,2,2,3,3,3,3,4,4,4,4,5,5,5,5,0
    };
    static const uint16_t dist_base[30] = {
        1,2,3,4,5,7,9,13,17,25,33,49,65,97,129,193,257,385,513,769,
        1025,1537,2049,3073,4097,6145,8193,12289,16385,24577
    };
    static const uint8_t dist_extra[30] = {
        0,0,0,0,1,1,2,2,3,3,4,4,5,5,6,6,7,7,8,8,9,9,10,10,11,11,12,12,13,13
    };

    for (;;) {
        int sym = litlen.decode(bs);
        if (sym < 256) {
            out.push_back(static_cast<uint8_t>(sym));
        } else if (sym == 256) {
            break;
        } else {
            int lidx = sym - 257;
            if (lidx < 0 || lidx >= 29) throw std::runtime_error("DEFLATE: invalid length symbol");
            size_t length = len_base[lidx] + bs.read_bits(len_extra[lidx]);
            int dsym = dist.decode(bs);
            if (dsym < 0 || dsym >= 30) throw std::runtime_error("DEFLATE: invalid distance symbol");
            size_t distance = dist_base[dsym] + bs.read_bits(dist_extra[dsym]);
            if (distance == 0 || distance > out.size())
                throw std::runtime_error("DEFLATE: distance out of bounds");
            size_t start = out.size() - distance;
            out.reserve(out.size() + length);
            for (size_t i = 0; i < length; ++i) {
                out.push_back(out[start + i]);
            }
        }
    }
}

} // namespace detail

inline std::vector<uint8_t> inflate_raw(const uint8_t* src, size_t src_len, size_t expected_out = 0) {
    detail::BitStream bs{src, src_len};
    std::vector<uint8_t> out;
    if (expected_out > 0 && expected_out < (512ULL << 20)) {
        out.reserve(expected_out);
    }

    static const detail::HuffTable fixed_litlen = []() {
        int lens[288];
        for (int i = 0; i <= 143; ++i) lens[i] = 8;
        for (int i = 144; i <= 255; ++i) lens[i] = 9;
        for (int i = 256; i <= 279; ++i) lens[i] = 7;
        for (int i = 280; i <= 287; ++i) lens[i] = 8;
        detail::HuffTable t;
        t.build(lens, 288);
        return t;
    }();
    static const detail::HuffTable fixed_dist = []() {
        int lens[32];
        for (int i = 0; i < 32; ++i) lens[i] = 5;
        detail::HuffTable t;
        t.build(lens, 32);
        return t;
    }();

    uint32_t bfinal = 0;
    do {
        bfinal = bs.read_bits(1);
        uint32_t btype = bs.read_bits(2);
        if (btype == 0) {
            uint16_t len = bs.read_u16_aligned();
            uint16_t nlen = bs.read_u16_aligned();
            if (static_cast<uint16_t>(len ^ 0xFFFFu) != nlen)
                throw std::runtime_error("DEFLATE: stored block length mismatch");
            // Drain any remaining aligned bytes from bit_buf first
            for (uint16_t i = 0; i < len; ++i) {
                out.push_back(static_cast<uint8_t>(bs.read_bits(8)));
            }
        } else if (btype == 1) {
            detail::inflate_huffman_block(bs, fixed_litlen, fixed_dist, out);
        } else if (btype == 2) {
            static const int cl_order[19] = {16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15};
            int hlit = static_cast<int>(bs.read_bits(5)) + 257;
            int hdist = static_cast<int>(bs.read_bits(5)) + 1;
            int hclen = static_cast<int>(bs.read_bits(4)) + 4;
            if (hlit > 286 || hdist > 30) throw std::runtime_error("DEFLATE: invalid dynamic header");
            int cl_lens[19] = {};
            for (int i = 0; i < hclen; ++i) {
                cl_lens[cl_order[i]] = static_cast<int>(bs.read_bits(3));
            }
            detail::HuffTable cl_tab;
            cl_tab.build(cl_lens, 19);

            std::vector<int> lens(hlit + hdist, 0);
            int idx = 0;
            while (idx < hlit + hdist) {
                int sym = cl_tab.decode(bs);
                if (sym < 16) {
                    lens[idx++] = sym;
                } else if (sym == 16) {
                    if (idx == 0) throw std::runtime_error("DEFLATE: repeat with no previous length");
                    int rep = static_cast<int>(bs.read_bits(2)) + 3;
                    int prev = lens[idx - 1];
                    for (int r = 0; r < rep && idx < hlit + hdist; ++r) lens[idx++] = prev;
                } else if (sym == 17) {
                    int rep = static_cast<int>(bs.read_bits(3)) + 3;
                    for (int r = 0; r < rep && idx < hlit + hdist; ++r) lens[idx++] = 0;
                } else if (sym == 18) {
                    int rep = static_cast<int>(bs.read_bits(7)) + 11;
                    for (int r = 0; r < rep && idx < hlit + hdist; ++r) lens[idx++] = 0;
                } else {
                    throw std::runtime_error("DEFLATE: invalid code length symbol");
                }
            }
            detail::HuffTable litlen, dist;
            litlen.build(lens.data(), hlit);
            dist.build(lens.data() + hlit, hdist);
            detail::inflate_huffman_block(bs, litlen, dist, out);
        } else {
            throw std::runtime_error("DEFLATE: reserved block type 3");
        }
    } while (!bfinal);

    return out;
}

// ---------------------------------------------------------------------------
// ZIP Archive Reader (supports Store=0 and Deflate=8, ZIP32 & basic ZIP64)
// ---------------------------------------------------------------------------
struct ZipEntry {
    std::string name;         // normalized forward-slash relative path
    std::string archive_path; // owning .scs file
    uint16_t method = 0;
    uint32_t crc32 = 0;
    uint64_t comp_size = 0;
    uint64_t uncomp_size = 0;
    uint64_t local_header_offset = 0;
};

inline std::string normalize_vpath(std::string s) {
    for (char& c : s) {
        if (c == '\\') c = '/';
    }
    while (!s.empty() && s.front() == '/') s.erase(s.begin());
    while (!s.empty() && s.back() == '/') s.pop_back();
    return s;
}

inline std::string to_lower_ascii(std::string s) {
    for (char& c : s) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return s;
}

inline bool is_safe_relpath(const std::string& p) {
    if (p.empty() || p.find(':') != std::string::npos) return false;
    size_t start = 0;
    while (start < p.size()) {
        size_t slash = p.find('/', start);
        std::string seg = (slash == std::string::npos) ? p.substr(start) : p.substr(start, slash - start);
        if (seg == ".." || seg == ".") return false;
        if (slash == std::string::npos) break;
        start = slash + 1;
    }
    return true;
}

class ZipArchive {
public:
    bool open(const std::filesystem::path& path, uint64_t base_offset = 0, uint64_t slice_size = 0) {
        is_memory_ = false;
        mem_.clear();
        path_ = path;
        base_offset_ = base_offset;
        std::ifstream ifs(path, std::ios::binary | std::ios::ate);
        if (!ifs) return false;
        uint64_t total_size = static_cast<uint64_t>(ifs.tellg());
        if (base_offset > total_size) return false;
        uint64_t avail = total_size - base_offset;
        slice_size_ = (slice_size > 0 && slice_size <= avail) ? slice_size : avail;
        return parse_central_directory(&ifs);
    }

    bool open_memory(std::vector<uint8_t> data, const std::string& label = "<memory.zip>") {
        is_memory_ = true;
        path_ = std::filesystem::path(label);
        mem_ = std::move(data);
        base_offset_ = 0;
        slice_size_ = mem_.size();
        return parse_central_directory(nullptr);
    }

    const std::vector<ZipEntry>& entries() const { return entries_; }

    std::vector<uint8_t> read_entry(const ZipEntry& ze) const {
        std::unique_ptr<std::ifstream> ifs;
        if (!is_memory_) {
            ifs = std::make_unique<std::ifstream>(path_, std::ios::binary);
            if (!(*ifs)) throw std::runtime_error("Cannot open archive: " + path_.string());
        }
        uint8_t lh[30];
        if (!read_slice(ifs.get(), ze.local_header_offset, lh, 30) ||
            lh[0] != 0x50 || lh[1] != 0x4B || lh[2] != 0x03 || lh[3] != 0x04) {
            throw std::runtime_error("Invalid ZIP local header for " + ze.name);
        }
        uint16_t nlen = uint16_t(lh[26]) | (uint16_t(lh[27]) << 8);
        uint16_t elen = uint16_t(lh[28]) | (uint16_t(lh[29]) << 8);
        uint64_t data_off = ze.local_header_offset + 30 + nlen + elen;

        std::vector<uint8_t> comp(static_cast<size_t>(ze.comp_size));
        if (ze.comp_size > 0) {
            if (!read_slice(ifs.get(), data_off, comp.data(), static_cast<size_t>(ze.comp_size))) {
                throw std::runtime_error("Truncated ZIP entry: " + ze.name);
            }
        }

        std::vector<uint8_t> out;
        if (ze.method == 0) {
            out = std::move(comp);
        } else if (ze.method == 8) {
            out = inflate_raw(comp.data(), comp.size(), static_cast<size_t>(ze.uncomp_size));
        } else {
            throw std::runtime_error("Unsupported ZIP compression method " + std::to_string(ze.method) + " for " + ze.name);
        }

        if (ze.crc32 != 0 && crc32_bytes(out.data(), out.size()) != ze.crc32) {
            throw std::runtime_error("CRC-32 mismatch for ZIP entry: " + ze.name);
        }
        return out;
    }

private:
    bool read_slice(std::ifstream* ifs, uint64_t rel_off, void* dst, size_t len) const {
        if (rel_off + len > slice_size_) return false;
        if (len == 0) return true;
        if (is_memory_) {
            std::memcpy(dst, mem_.data() + rel_off, len);
            return true;
        }
        if (!ifs) return false;
        ifs->clear();
        ifs->seekg(static_cast<std::streamoff>(base_offset_ + rel_off));
        ifs->read(reinterpret_cast<char*>(dst), static_cast<std::streamsize>(len));
        return static_cast<size_t>(ifs->gcount()) == len;
    }

    bool parse_central_directory(std::ifstream* ifs) {
        uint64_t file_size = slice_size_;
        if (file_size < 22) return false;

        // Locate End of Central Directory (EOCD)
        size_t search_len = static_cast<size_t>(std::min<uint64_t>(file_size, 65557));
        std::vector<uint8_t> tail(search_len);
        if (!read_slice(ifs, file_size - search_len, tail.data(), search_len)) return false;

        int eocd_pos = -1;
        for (int i = static_cast<int>(search_len) - 22; i >= 0; --i) {
            if (tail[i] == 0x50 && tail[i + 1] == 0x4B && tail[i + 2] == 0x05 && tail[i + 3] == 0x06) {
                eocd_pos = i;
                break;
            }
        }
        if (eocd_pos < 0) return false;

        auto rd16 = [](const uint8_t* p) -> uint16_t { return uint16_t(p[0]) | (uint16_t(p[1]) << 8); };
        auto rd32 = [](const uint8_t* p) -> uint32_t {
            return uint32_t(p[0]) | (uint32_t(p[1]) << 8) | (uint32_t(p[2]) << 16) | (uint32_t(p[3]) << 24);
        };
        auto rd64 = [](const uint8_t* p) -> uint64_t {
            uint64_t v = 0;
            for (int k = 0; k < 8; ++k) v |= uint64_t(p[k]) << (k * 8);
            return v;
        };

        const uint8_t* eocd = tail.data() + eocd_pos;
        uint64_t cd_entries = rd16(eocd + 10);
        uint64_t cd_size = rd32(eocd + 12);
        uint64_t cd_offset = rd32(eocd + 16);

        // Check ZIP64 EOCD locator if needed
        if (cd_entries == 0xFFFF || cd_size == 0xFFFFFFFFu || cd_offset == 0xFFFFFFFFu) {
            if (eocd_pos >= 20) {
                const uint8_t* loc = eocd - 20;
                if (loc[0] == 0x50 && loc[1] == 0x4B && loc[2] == 0x06 && loc[3] == 0x07) {
                    uint64_t z64_off = rd64(loc + 8);
                    if (z64_off + 56 <= file_size) {
                        uint8_t z64[56];
                        if (read_slice(ifs, z64_off, z64, 56) &&
                            z64[0] == 0x50 && z64[1] == 0x4B && z64[2] == 0x06 && z64[3] == 0x06) {
                            cd_entries = rd64(z64 + 32);
                            cd_size = rd64(z64 + 40);
                            cd_offset = rd64(z64 + 48);
                        }
                    }
                }
            }
        }

        if (cd_offset + cd_size > file_size) return false;

        std::vector<uint8_t> cd(static_cast<size_t>(cd_size));
        if (!read_slice(ifs, cd_offset, cd.data(), static_cast<size_t>(cd_size))) return false;

        entries_.clear();
        size_t pos = 0;
        for (uint64_t e = 0; e < cd_entries && pos + 46 <= cd.size(); ++e) {
            const uint8_t* h = cd.data() + pos;
            if (h[0] != 0x50 || h[1] != 0x4B || h[2] != 0x01 || h[3] != 0x02) break;
            uint16_t method = rd16(h + 10);
            uint32_t crc = rd32(h + 16);
            uint64_t comp = rd32(h + 20);
            uint64_t uncomp = rd32(h + 24);
            uint16_t nlen = rd16(h + 28);
            uint16_t elen = rd16(h + 30);
            uint16_t clen = rd16(h + 32);
            uint64_t lhoff = rd32(h + 42);
            if (pos + 46 + nlen + elen + clen > cd.size()) break;

            std::string raw_name(reinterpret_cast<const char*>(h + 46), nlen);
            // Parse ZIP64 extra field if any
            const uint8_t* ex = h + 46 + nlen;
            size_t ep = 0;
            while (ep + 4 <= elen) {
                uint16_t tag = rd16(ex + ep);
                uint16_t sz = rd16(ex + ep + 2);
                ep += 4;
                if (tag == 0x0001 && ep + sz <= elen) {
                    size_t zp = ep;
                    if (uncomp == 0xFFFFFFFFu && zp + 8 <= ep + sz) { uncomp = rd64(ex + zp); zp += 8; }
                    if (comp == 0xFFFFFFFFu && zp + 8 <= ep + sz) { comp = rd64(ex + zp); zp += 8; }
                    if (lhoff == 0xFFFFFFFFu && zp + 8 <= ep + sz) { lhoff = rd64(ex + zp); zp += 8; }
                }
                ep += sz;
            }

            pos += 46 + nlen + elen + clen;

            if (!raw_name.empty() && (raw_name.back() == '/' || raw_name.back() == '\\')) continue;
            std::string norm = normalize_vpath(raw_name);
            if (!is_safe_relpath(norm)) continue;

            ZipEntry ze;
            ze.name = norm;
            ze.archive_path = path_.string();
            ze.method = method;
            ze.crc32 = crc;
            ze.comp_size = comp;
            ze.uncomp_size = uncomp;
            ze.local_header_offset = lhoff;
            entries_.push_back(std::move(ze));
        }
        return !entries_.empty();
    }

    bool is_memory_ = false;
    std::filesystem::path path_;
    std::vector<uint8_t> mem_;
    uint64_t base_offset_ = 0;
    uint64_t slice_size_ = 0;
    std::vector<ZipEntry> entries_;
};

// ---------------------------------------------------------------------------
// Unified VirtualFS over .zipfs/.scs/.zip/.iso archives + unpacked retail dirs
// ---------------------------------------------------------------------------
class VirtualFS {
public:
    enum class SourceKind { Zip, Disk, Callback };

    struct Source {
        SourceKind kind = SourceKind::Zip;
        std::filesystem::path disk_path;
        size_t archive_idx = 0;
        ZipEntry zip_entry;
        std::function<std::vector<uint8_t>()> reader_fn;
        std::string canonical_name;
    };

    bool mount_zip_archive(std::unique_ptr<ZipArchive> za, const std::filesystem::path& label,
                           const std::string& strip_prefix = "") {
        if (!za || za->entries().empty()) return false;
        std::string pfx = to_lower_ascii(normalize_vpath(strip_prefix));
        if (!pfx.empty() && pfx.back() != '/') pfx.push_back('/');
        size_t aidx = archives_.size();
        size_t mounted = 0;
        for (const auto& ze : za->entries()) {
            std::string rel = ze.name;
            if (!pfx.empty()) {
                std::string lo = to_lower_ascii(rel);
                if (lo.rfind(pfx, 0) != 0) continue;
                rel = rel.substr(pfx.size());
                if (rel.empty()) continue;
            }
            std::string key = to_lower_ascii(rel);
            Source s;
            s.kind = SourceKind::Zip;
            s.archive_idx = aidx;
            s.zip_entry = ze;
            s.canonical_name = rel;
            files_[key] = std::move(s);
            ++mounted;
        }
        if (mounted == 0) return false;
        archives_.push_back(std::move(za));
        mounted_archives_.push_back(label);
        return true;
    }

    bool mount_zip(const std::filesystem::path& zip_path, const std::string& strip_prefix = "") {
        auto za = std::make_unique<ZipArchive>();
        if (!za->open(zip_path)) return false;
        return mount_zip_archive(std::move(za), zip_path, strip_prefix);
    }

    bool mount_zip_slice(const std::filesystem::path& host_path, uint64_t offset, uint64_t size,
                         const std::filesystem::path& label, const std::string& strip_prefix = "") {
        auto za = std::make_unique<ZipArchive>();
        if (!za->open(host_path, offset, size)) return false;
        return mount_zip_archive(std::move(za), label, strip_prefix);
    }

    bool mount_zip_memory(std::vector<uint8_t> data, const std::string& label,
                          const std::string& strip_prefix = "") {
        auto za = std::make_unique<ZipArchive>();
        if (!za->open_memory(std::move(data), label)) return false;
        return mount_zip_archive(std::move(za), std::filesystem::path(label), strip_prefix);
    }

    void mount_custom_file(const std::string& rel_name, std::function<std::vector<uint8_t>()> reader) {
        std::string norm = normalize_vpath(rel_name);
        if (!is_safe_relpath(norm)) return;
        std::string key = to_lower_ascii(norm);
        Source s;
        s.kind = SourceKind::Callback;
        s.reader_fn = std::move(reader);
        s.canonical_name = norm;
        files_[key] = std::move(s);
    }

    size_t mount_dir(const std::filesystem::path& root_dir) {
        namespace fs = std::filesystem;
        size_t count = 0;
        std::error_code ec;
        for (auto it = fs::recursive_directory_iterator(root_dir, fs::directory_options::skip_permission_denied, ec);
             it != fs::recursive_directory_iterator(); it.increment(ec)) {
            if (ec) continue;
            if (!it->is_regular_file(ec)) continue;
            auto rel = fs::relative(it->path(), root_dir, ec);
            if (ec) continue;
            std::string norm = normalize_vpath(rel.generic_string());
            if (!is_safe_relpath(norm)) continue;
            std::string key = to_lower_ascii(norm);
            if (files_.find(key) == files_.end()) {
                Source s;
                s.kind = SourceKind::Disk;
                s.disk_path = it->path();
                s.canonical_name = norm;
                files_[key] = std::move(s);
                ++count;
            }
        }
        return count;
    }

    bool exists(const std::string& rel) const {
        return files_.find(to_lower_ascii(normalize_vpath(rel))) != files_.end();
    }

    std::vector<uint8_t> read_bytes(const std::string& rel) const {
        auto it = files_.find(to_lower_ascii(normalize_vpath(rel)));
        if (it == files_.end()) throw std::runtime_error("VirtualFS file not found: " + rel);
        const Source& s = it->second;
        if (s.kind == SourceKind::Disk) {
            std::ifstream ifs(s.disk_path, std::ios::binary | std::ios::ate);
            if (!ifs) throw std::runtime_error("Cannot open disk file: " + s.disk_path.string());
            auto sz = ifs.tellg();
            ifs.seekg(0);
            std::vector<uint8_t> buf(static_cast<size_t>(sz));
            if (sz > 0) ifs.read(reinterpret_cast<char*>(buf.data()), sz);
            return buf;
        }
        if (s.kind == SourceKind::Callback) {
            return s.reader_fn();
        }
        return archives_[s.archive_idx]->read_entry(s.zip_entry);
    }

    std::string read_text(const std::string& rel) const {
        auto b = read_bytes(rel);
        return std::string(reinterpret_cast<const char*>(b.data()), b.size());
    }

    std::vector<std::string> list_prefix(const std::string& prefix) const {
        std::string p = to_lower_ascii(normalize_vpath(prefix));
        if (!p.empty() && p.back() != '/') p.push_back('/');
        std::vector<std::string> out;
        for (const auto& [k, v] : files_) {
            if (p.empty() || k.rfind(p, 0) == 0) {
                out.push_back(v.canonical_name);
            }
        }
        return out;
    }

    size_t file_count() const { return files_.size(); }
    const std::vector<std::filesystem::path>& mounted_archives() const { return mounted_archives_; }

private:
    std::vector<std::unique_ptr<ZipArchive>> archives_;
    std::vector<std::filesystem::path> mounted_archives_;
    std::map<std::string, Source> files_;
};

} // namespace shark
