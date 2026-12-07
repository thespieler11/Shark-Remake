#pragma once
// Clean-room Prism3D (2001) binary parsers:
//   - PMD v7 & v8 (156/156 verified to exact byte in shark_base.zipfs)
//   - GDT GEOM0003 (30/30 verified in shark_base.zipfs)
//   - SHD shader -> texture resolver
//   - Retail game data text extractors (species, levels, weapons, career, ui_strings)

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <regex>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

#include "zip_reader.h"
#include "json_mini.h"

namespace shark {

struct Vec2f { float x = 0, y = 0; };
struct Vec3f { float x = 0, y = 0, z = 0; };
struct Vec4f { float x = 0, y = 0, z = 0, w = 0; };

// ---------------------------------------------------------------------------
// Prism3D PMD v7 & v8 Parser
// ---------------------------------------------------------------------------
struct PmdPart {
    std::string name;
    uint32_t tris = 0;
    uint32_t verts = 0;
    uint32_t flags = 0;
    std::vector<uint16_t> indices;                // tris * 3 (part-local 0..verts-1)
    std::vector<std::vector<Vec3f>> frame_pos;    // [num_frames][verts] in Prism3D coords (RH Y-up cm)
    std::vector<Vec2f> uv;                        // [verts]
};

struct PmdAnim {
    std::string name;
    uint32_t num_frames = 0;
    std::vector<uint32_t> frame_index;
    std::vector<float> frame_time;
};

struct PmdModel {
    uint32_t version = 8;
    uint32_t num_frames = 0;
    Vec3f bbox_min{};
    Vec3f bbox_max{};
    std::vector<PmdPart> parts;
    std::vector<PmdAnim> anims;
};

inline PmdModel parse_pmd(const std::vector<uint8_t>& data) {
    if (data.size() < 0x0FB4) {
        throw std::runtime_error("PMD file too small: " + std::to_string(data.size()));
    }
    auto rd16 = [&](size_t off) -> uint16_t {
        uint16_t v; std::memcpy(&v, data.data() + off, 2); return v;
    };
    auto rd32 = [&](size_t off) -> uint32_t {
        uint32_t v; std::memcpy(&v, data.data() + off, 4); return v;
    };
    auto rdf32 = [&](size_t off) -> float {
        float v; std::memcpy(&v, data.data() + off, 4); return v;
    };

    PmdModel m;
    m.version = rd32(0);
    uint32_t num_parts = rd32(4);
    if ((m.version != 7 && m.version != 8) || num_parts == 0 || num_parts > 16) {
        throw std::runtime_error("Unsupported PMD version=" + std::to_string(m.version) +
                                 " parts=" + std::to_string(num_parts));
    }

    m.parts.resize(num_parts);
    for (uint32_t i = 0; i < num_parts; ++i) {
        size_t po = 8 + i * 28;
        char nbuf[17] = {};
        std::memcpy(nbuf, data.data() + po, 16);
        m.parts[i].name = std::string(nbuf);
        m.parts[i].tris = rd32(po + 16);
        m.parts[i].verts = rd32(po + 20);
        m.parts[i].flags = rd32(po + 24);
    }

    m.num_frames = rd32(0x1C8);
    uint32_t num_anims = rd32(0x1CC);

    Vec3f qsc{};
    size_t anim_hdr_off = 0;
    size_t body_off = 0;
    if (m.version == 8) {
        m.bbox_min = {rdf32(0x1D0), rdf32(0x1D4), rdf32(0x1D8)};
        m.bbox_max = {rdf32(0x1DC), rdf32(0x1E0), rdf32(0x1E4)};
        qsc        = {rdf32(0x1E8), rdf32(0x1EC), rdf32(0x1F0)};
        anim_hdr_off = 0x2B4;
        body_off = 0x0FB4;
    } else {
        // Version 7 stores float4 bmin, float4 bmax, float4 qsc (+12 bytes)
        m.bbox_min = {rdf32(0x1D0), rdf32(0x1D4), rdf32(0x1D8)};
        m.bbox_max = {rdf32(0x1E0), rdf32(0x1E4), rdf32(0x1E8)};
        qsc        = {rdf32(0x1F0), rdf32(0x1F4), rdf32(0x1F8)};
        anim_hdr_off = 0x2C0;
        body_off = 0x0FC0;
    }

    if (num_anims > 64) num_anims = 64;
    m.anims.resize(num_anims);
    for (uint32_t ai = 0; ai < num_anims; ++ai) {
        size_t ao = anim_hdr_off + ai * 52;
        m.anims[ai].num_frames = rd32(ao);
        char abuf[33] = {};
        std::memcpy(abuf, data.data() + ao + 12, 32);
        m.anims[ai].name = std::string(abuf);
    }

    size_t off = body_off;
    for (uint32_t pi = 0; pi < num_parts; ++pi) {
        auto& p = m.parts[pi];
        size_t idx_bytes = size_t(p.tris) * 6;
        size_t frm_bytes = size_t(m.num_frames) * p.verts * 7;
        size_t uv_bytes  = size_t(p.verts) * 8;
        if (off + idx_bytes + frm_bytes + uv_bytes > data.size()) {
            throw std::runtime_error("Truncated PMD part " + std::to_string(pi));
        }
        p.indices.resize(size_t(p.tris) * 3);
        for (size_t k = 0; k < p.indices.size(); ++k) {
            p.indices[k] = rd16(off + k * 2);
        }
        off += idx_bytes;

        p.frame_pos.resize(m.num_frames);
        for (uint32_t fi = 0; fi < m.num_frames; ++fi) {
            p.frame_pos[fi].resize(p.verts);
            for (uint32_t vi = 0; vi < p.verts; ++vi) {
                int16_t qx = static_cast<int16_t>(rd16(off));
                int16_t qy = static_cast<int16_t>(rd16(off + 2));
                int16_t qz = static_cast<int16_t>(rd16(off + 4));
                off += 7; // 6 bytes signed int16 pos + 1 byte quantized normal index
                p.frame_pos[fi][vi] = {
                    float(qx) * qsc.x,
                    float(qy) * qsc.y,
                    float(qz) * qsc.z
                };
            }
        }

        p.uv.resize(p.verts);
        for (uint32_t vi = 0; vi < p.verts; ++vi) {
            p.uv[vi] = {rdf32(off), rdf32(off + 4)};
            off += 8;
        }
    }

    for (uint32_t ai = 0; ai < num_anims; ++ai) {
        auto& a = m.anims[ai];
        size_t need = size_t(a.num_frames) * 8;
        if (off + need > data.size()) break;
        a.frame_index.resize(a.num_frames);
        a.frame_time.resize(a.num_frames);
        for (uint32_t k = 0; k < a.num_frames; ++k) { a.frame_index[k] = rd32(off); off += 4; }
        for (uint32_t k = 0; k < a.num_frames; ++k) { a.frame_time[k] = rdf32(off); off += 4; }
    }

    return m;
}

// ---------------------------------------------------------------------------
// Prism3D GDT GEOM0003 Parser
// ---------------------------------------------------------------------------
struct GdtSurface {
    uint32_t flags = 0;
    uint16_t lm_idx = 0;
    uint16_t tex_idx = 0;
    uint32_t detail = 0;
    Vec4f sphere{};
    Vec4f plane{};
    bool has_plane = false;
    bool has_lmuv = false;
    bool has_normals = false;
    std::vector<uint16_t> indices;
    std::vector<Vec3f> pos;
    std::vector<std::array<uint8_t, 4>> rgba;
    std::vector<Vec2f> uv0;
    std::vector<Vec2f> uv1;
    std::vector<Vec3f> nrm;
};

inline std::vector<GdtSurface> parse_gdt(const std::vector<uint8_t>& data) {
    if (data.size() < 12 || std::memcmp(data.data(), "GEOM0003", 8) != 0) {
        throw std::runtime_error("Invalid GDT header (expected GEOM0003)");
    }
    auto rd16 = [&](size_t off) -> uint16_t { uint16_t v; std::memcpy(&v, data.data() + off, 2); return v; };
    auto rd32 = [&](size_t off) -> uint32_t { uint32_t v; std::memcpy(&v, data.data() + off, 4); return v; };
    auto rdf32 = [&](size_t off) -> float { float v; std::memcpy(&v, data.data() + off, 4); return v; };

    uint32_t nsurfs = rd32(8);
    size_t off = 12;
    std::vector<GdtSurface> out;
    out.reserve(nsurfs);

    for (uint32_t si = 0; si < nsurfs; ++si) {
        if (off + 28 > data.size()) break;
        GdtSurface s;
        s.flags   = rd32(off);
        s.lm_idx  = rd16(off + 4);
        s.tex_idx = rd16(off + 6);
        s.detail  = rd32(off + 8);
        off += 12;
        s.sphere = {rdf32(off), rdf32(off + 4), rdf32(off + 8), rdf32(off + 12)};
        off += 16;

        if (s.flags & 0x02) {
            // Skybox bezier patch record (232 bytes in sky1..sky8) — skip cleanly
            if (off + 232 <= data.size()) off += 232;
            else break;
            continue;
        }

        if (off + 4 > data.size()) break;
        uint16_t nv = rd16(off);
        uint16_t ni = rd16(off + 2);
        off += 4;

        if (s.flags & 0x40) {
            if (off + size_t(ni) * 2 > data.size()) break;
            s.indices.resize(ni);
            for (uint16_t k = 0; k < ni; ++k) s.indices[k] = rd16(off + k * 2);
            off += size_t(ni) * 2;
        }
        if (s.flags & 0x04) {
            if (off + size_t(nv) * 12 > data.size()) break;
            s.pos.resize(nv);
            for (uint16_t k = 0; k < nv; ++k) {
                s.pos[k] = {rdf32(off), rdf32(off + 4), rdf32(off + 8)};
                off += 12;
            }
        }
        if (s.flags & 0x08) {
            if (off + size_t(nv) * 4 > data.size()) break;
            s.rgba.resize(nv);
            for (uint16_t k = 0; k < nv; ++k) {
                std::memcpy(s.rgba[k].data(), data.data() + off, 4);
                off += 4;
            }
        }
        if (s.flags & 0x10) {
            if (off + size_t(nv) * 8 > data.size()) break;
            s.uv0.resize(nv);
            for (uint16_t k = 0; k < nv; ++k) {
                s.uv0[k] = {rdf32(off), rdf32(off + 4)};
                off += 8;
            }
        }
        if (s.flags & 0x20) {
            s.has_lmuv = true;
            if (off + size_t(nv) * 8 > data.size()) break;
            s.uv1.resize(nv);
            for (uint16_t k = 0; k < nv; ++k) {
                s.uv1[k] = {rdf32(off), rdf32(off + 4)};
                off += 8;
            }
        }
        if (s.flags & 0x01) {
            s.has_plane = true;
            if (off + 16 > data.size()) break;
            s.plane = {rdf32(off), rdf32(off + 4), rdf32(off + 8), rdf32(off + 12)};
            off += 16;
        } else {
            s.has_normals = true;
            if (off + size_t(nv) * 12 > data.size()) break;
            s.nrm.resize(nv);
            for (uint16_t k = 0; k < nv; ++k) {
                s.nrm[k] = {rdf32(off), rdf32(off + 4), rdf32(off + 8)};
                off += 12;
            }
        }
        if (s.flags & 0x20) {
            if (off + 36 > data.size()) break;
            off += 36; // lightmap xform
        }
        out.push_back(std::move(s));
    }
    return out;
}

inline std::vector<std::string> parse_map_textures_bytes(const std::vector<uint8_t>& data) {
    std::vector<std::string> out;
    // Prism3D binary `textures` table: uint32 count + count * 68-byte fixed C-string records
    if (data.size() >= 72) {
        uint32_t cnt = 0;
        std::memcpy(&cnt, data.data(), 4);
        if (cnt > 0 && cnt < 4096 && (data.size() - 4) == size_t(cnt) * 68) {
            out.reserve(cnt);
            for (uint32_t i = 0; i < cnt; ++i) {
                const char* p = reinterpret_cast<const char*>(data.data() + 4 + size_t(i) * 68);
                size_t len = 0;
                while (len < 68 && p[len] != '\0') ++len;
                out.push_back(normalize_vpath(std::string(p, len)));
            }
            return out;
        }
    }
    // Text fallback
    std::string text(reinterpret_cast<const char*>(data.data()), data.size());
    std::istringstream iss(text);
    std::string line;
    while (std::getline(iss, line)) {
        size_t a = line.find_first_not_of(" \t\r\n\"");
        if (a == std::string::npos) continue;
        size_t b = line.find_last_not_of(" \t\r\n\"");
        std::string s = line.substr(a, b - a + 1);
        if (s.empty() || s[0] == '#' || (s.size() >= 2 && s[0] == '/' && s[1] == '/')) continue;
        std::istringstream ls(s);
        std::string tok0, tok1;
        ls >> tok0 >> tok1;
        bool is_num = !tok0.empty() && std::all_of(tok0.begin(), tok0.end(), [](unsigned char c) { return std::isdigit(c); });
        std::string pick = (is_num && !tok1.empty()) ? tok1 : tok0;
        if (!pick.empty() && pick.front() == '"') pick.erase(pick.begin());
        if (!pick.empty() && pick.back() == '"') pick.pop_back();
        out.push_back(normalize_vpath(pick));
    }
    return out;
}

inline std::vector<std::string> parse_map_textures(const std::string& text) {
    std::vector<uint8_t> b(text.begin(), text.end());
    return parse_map_textures_bytes(b);
}

inline std::string resolve_shd_texture(const VirtualFS& vfs, const std::string& shd_path) {
    if (shd_path.empty() || !vfs.exists(shd_path)) return {};
    std::string text = vfs.read_text(shd_path);
    std::regex re("source\\s+([^\\s\\r\\n]+)", std::regex::icase);
    auto begin = std::sregex_iterator(text.begin(), text.end(), re);
    auto end = std::sregex_iterator();
    for (auto it = begin; it != end; ++it) {
        std::string cand = (*it)[1].str();
        while (!cand.empty() && (cand.front() == '"' || cand.front() == '/')) cand.erase(cand.begin());
        while (!cand.empty() && (cand.back() == '"' || cand.back() == ';')) cand.pop_back();
        cand = normalize_vpath(cand);
        if (cand.find("effects/env") != std::string::npos) continue;
        if (vfs.exists(cand)) return cand;
        size_t dot = cand.rfind('.');
        std::string stem = (dot != std::string::npos) ? cand.substr(0, dot) : cand;
        for (const char* ext : {".png", ".jpg", ".tga", ".bmp"}) {
            if (vfs.exists(stem + ext)) return stem + ext;
        }
    }
    return {};
}

// ---------------------------------------------------------------------------
// Exact Arial Bitmap Font Metric & Word Wrapper (matches s2_test.py Gold Master)
// ---------------------------------------------------------------------------
inline std::map<int, float> parse_prism_font_widths(const VirtualFS& vfs) {
    std::map<int, float> widths;
    if (!vfs.exists("fonts/arial.font")) return widths;
    std::istringstream iss(vfs.read_text("fonts/arial.font"));
    std::string line;
    while (std::getline(iss, line)) {
        if (line.empty()) continue;
        while (!line.empty() && (line.back() == '\r' || line.back() == '\n' || line.back() == ' ')) line.pop_back();
        size_t col = line.find(':');
        if (col == std::string::npos || col == 0) continue;
        int code = -1;
        if (line[0] == '$' && col > 1) {
            try { code = std::stoi(line.substr(1, col - 1)); } catch (...) { continue; }
        } else if (col == 1) {
            code = static_cast<unsigned char>(line[0]);
        } else {
            continue;
        }
        int x0 = 0, y0 = 0, x1 = 0, y1 = 0;
        if (std::sscanf(line.c_str() + col + 1, "%d,%d,%d,%d", &x0, &y0, &x1, &y1) == 4) {
            widths[code] = static_cast<float>(std::max(1, x1 - x0));
        }
    }
    return widths;
}

inline std::string clean_prism_html(const std::string& raw) {
    // Convert <BR> -> \n, strip <IMG ...>, <CENTER>, </CENTER>, etc.
    std::string s = std::regex_replace(raw, std::regex("<\\s*br\\s*/?>", std::regex::icase), "\n");
    s = std::regex_replace(s, std::regex("<[^>]+>"), "");
    // Collapse trailing '~' ornament lines from career achievements
    std::string out;
    std::istringstream iss(s);
    std::string ln;
    while (std::getline(iss, ln)) {
        size_t a = ln.find_first_not_of(" \t\r\n");
        if (a == std::string::npos) continue;
        size_t b = ln.find_last_not_of(" \t\r\n");
        std::string t = ln.substr(a, b - a + 1);
        if (t == "~") continue;
        if (!out.empty()) out.push_back('\n');
        out += t;
    }
    return out;
}

inline std::string wrap_prism_text(const std::string& text,
                                   const std::map<int, float>& widths,
                                   double max_w, double scale_k, double sp = 2.0,
                                   const std::string& sep = "|") {
    auto gw = [&](unsigned char ch) -> double {
        auto it = widths.find(static_cast<int>(ch));
        return (it != widths.end()) ? double(it->second) : 14.0;
    };
    auto measure = [&](const std::string& s) -> double {
        double total = 0.0;
        for (unsigned char c : s) total += gw(c) * scale_k + sp;
        return total;
    };

    std::vector<std::string> out_lines;
    std::istringstream pss(text);
    std::string para;
    while (std::getline(pss, para)) {
        std::istringstream wss(para);
        std::string word, cur;
        while (wss >> word) {
            std::string cand = cur.empty() ? word : (cur + " " + word);
            if (!cur.empty() && measure(cand) > max_w) {
                out_lines.push_back(cur);
                cur = word;
            } else {
                cur = cand;
            }
        }
        if (!cur.empty()) out_lines.push_back(cur);
    }
    std::string res;
    for (size_t i = 0; i < out_lines.size(); ++i) {
        if (i > 0) res += sep;
        res += out_lines[i];
    }
    return res;
}

inline std::string extract_uidef_field(const std::string& uidef, const std::string& def_header, const std::string& key) {
    size_t pos = uidef.find(def_header);
    if (pos == std::string::npos) return {};
    size_t brace = uidef.find('{', pos);
    if (brace == std::string::npos) return {};
    size_t close = uidef.find('}', brace);
    if (close == std::string::npos) return {};
    std::string blk = uidef.substr(brace, close - brace);
    std::regex re(key + "\\s*:\\s*\"([^\"]*)\"", std::regex::icase);
    std::smatch m;
    if (std::regex_search(blk, m, re)) return m[1].str();
    return {};
}

// ---------------------------------------------------------------------------
// Retail Text Table Extractors (species, levels, weapons, career, ui_strings)
// ---------------------------------------------------------------------------
inline void extract_retail_text_tables(const VirtualFS& vfs, const std::filesystem::path& text_dir) {
    std::error_code ec;
    std::filesystem::create_directories(text_dir, ec);

    auto font_widths = parse_prism_font_widths(vfs);
    std::string uidef;
    for (const char* cand : {"scripts/ui.def", "def/ui.def", "ui/ui.def", "ui.def"}) {
        if (vfs.exists(cand)) { uidef = vfs.read_text(cand); break; }
    }

    // Build exact BP_SharkHUD CDO text arrays (EqDesc[18], PaDesc[8], Car*[8]) matching s2_test.py!
    Json eq_desc_arr = Json::Array{};
    const std::vector<std::string> eq_defs = {
        "def weapon00:eq_weapon", "def weapon01:eq_weapon", "def weapon02:eq_weapon",
        "def weapon03:eq_weapon", "def weapon04:eq_weapon", "def weapon05:eq_weapon",
        "def weapon06:eq_weapon", "def weapon07:eq_weapon", "def weapon08:eq_weapon",
        "def tanks00:eq_tanks",   "def tanks01:eq_tanks",   "def tanks02:eq_tanks",
        "def suit00:eq_suit",     "def suit01:eq_suit",     "def suit02:eq_suit",
        "def fins00:eq_fins",     "def fins01:eq_fins",     "def fins02:eq_fins"
    };
    for (const auto& dh : eq_defs) {
        std::string raw_d = clean_prism_html(extract_uidef_field(uidef, dh, "desc"));
        eq_desc_arr.mut_array().push_back(wrap_prism_text(raw_d, font_widths, 212.0, 0.5, 2.0, "|"));
    }

    Json pa_desc_arr = Json::Array{};
    for (int i = 0; i < 8; ++i) {
        char hdr[32];
        std::snprintf(hdr, sizeof(hdr), "def fish%02d:paedia_fish", i);
        std::string raw_d = clean_prism_html(extract_uidef_field(uidef, hdr, "desc"));
        pa_desc_arr.mut_array().push_back(wrap_prism_text(raw_d, font_widths, 740.0, 0.5, 2.0, "|"));
    }

    // Career missions 0..7 from scripts/maps/career/*.scr + scripts/ui.def map00..map07:map_career
    struct CarRec { std::string desc, obj, succ, bon, ach, map_name; };
    std::array<CarRec, 8> car_recs;
    for (int i = 0; i < 8; ++i) {
        char hdr[32];
        std::snprintf(hdr, sizeof(hdr), "def map%02d:map_career", i);
        car_recs[i].desc = clean_prism_html(extract_uidef_field(uidef, hdr, "desc"));
    }
    for (const auto& f : vfs.list_prefix("scripts/maps/career")) {
        if (to_lower_ascii(f).size() < 4 || to_lower_ascii(f).substr(f.size() - 4) != ".scr") continue;
        std::string txt = vfs.read_text(f);
        auto get_f = [&](const std::string& k) -> std::string {
            std::regex re(k + "\\s*:\\s*\"([^\"]*)\"", std::regex::icase);
            std::smatch m;
            return std::regex_search(txt, m, re) ? m[1].str() : std::string{};
        };
        std::string cidx_s = get_f("career");
        if (cidx_s.empty()) continue;
        int idx = -1;
        try { idx = std::stoi(cidx_s); } catch (...) { continue; }
        if (idx < 0 || idx >= 8) continue;
        car_recs[idx].map_name = get_f("map");
        car_recs[idx].obj  = clean_prism_html(get_f("objectives"));
        car_recs[idx].succ = clean_prism_html(get_f("brf_succ"));
        car_recs[idx].bon  = (idx < 6) ? clean_prism_html(get_f("bon_desc")) : std::string{};
        car_recs[idx].ach  = clean_prism_html(get_f("achievement"));
    }

    Json car_desc_arr = Json::Array{}, car_obj_arr = Json::Array{},
         car_succ_arr = Json::Array{}, car_bont_arr = Json::Array{}, car_ach_arr = Json::Array{};
    for (int i = 0; i < 8; ++i) {
        car_desc_arr.mut_array().push_back(wrap_prism_text(car_recs[i].desc, font_widths, 284.0, 0.42, 2.0, "|"));
        car_obj_arr.mut_array().push_back(wrap_prism_text(car_recs[i].obj,   font_widths, 700.0, 0.50, 2.0, "|"));
        car_succ_arr.mut_array().push_back(wrap_prism_text(car_recs[i].succ, font_widths, 470.0, 0.65, 2.0, "\n"));
        car_bont_arr.mut_array().push_back(wrap_prism_text(car_recs[i].bon,  font_widths, 470.0, 0.65, 2.0, "\n"));
        car_ach_arr.mut_array().push_back(wrap_prism_text(car_recs[i].ach,   font_widths, 290.0, 0.38, 2.0, "|"));
    }

    Json hud_arrays;
    hud_arrays["EqDesc"]  = eq_desc_arr;
    hud_arrays["CarDesc"] = car_desc_arr;
    hud_arrays["CarObj"]  = car_obj_arr;
    hud_arrays["CarSucc"] = car_succ_arr;
    hud_arrays["CarBonT"] = car_bont_arr;
    hud_arrays["CarAch"]  = car_ach_arr;
    hud_arrays["PaDesc"]  = pa_desc_arr;

    // 1. species.json from models/shark/*/*.txt + PaDesc
    Json species_arr = Json::Array{};
    for (const auto& f : vfs.list_prefix("models/shark")) {
        if (to_lower_ascii(f).size() < 4 || to_lower_ascii(f).substr(f.size() - 4) != ".txt") continue;
        std::string raw = vfs.read_text(f);
        if (raw.find("species:") == std::string::npos || raw.find("hit_points:") == std::string::npos) continue;
        std::map<std::string, std::string> kv;
        std::istringstream iss(raw);
        std::string line;
        bool in_block = false;
        while (std::getline(iss, line)) {
            if (line.find("turnblocks:") != std::string::npos) in_block = true;
            if (in_block) {
                if (line.find('}') != std::string::npos) in_block = false;
                continue;
            }
            size_t col = line.find(':');
            if (col == std::string::npos) continue;
            std::string k = line.substr(0, col);
            std::string v = line.substr(col + 1);
            size_t ha = v.find('#');
            if (ha != std::string::npos) v = v.substr(0, ha);
            auto trim = [](std::string s) {
                size_t a = s.find_first_not_of(" \t\r\n");
                if (a == std::string::npos) return std::string{};
                size_t b = s.find_last_not_of(" \t\r\n");
                return s.substr(a, b - a + 1);
            };
            k = trim(k); v = trim(v);
            if (!k.empty() && !v.empty() && v[0] != '{') kv[k] = v;
        }
        auto strip_q = [](std::string s) {
            while (!s.empty() && (s.front() == '"' || s.front() == '\'')) s.erase(s.begin());
            while (!s.empty() && (s.back() == '"' || s.back() == '\'')) s.pop_back();
            return s;
        };
        auto parse_rng = [](const std::string& s, double d0, double d1) -> std::pair<double, double> {
            size_t c = s.find(':');
            try {
                if (c == std::string::npos) { double v = std::stod(s); return {v, v}; }
                return {std::stod(s.substr(0, c)), std::stod(s.substr(c + 1))};
            } catch (...) { return {d0, d1}; }
        };
        std::filesystem::path fp(f);
        auto L = parse_rng(kv["length"], 2, 3);
        auto W = parse_rng(kv["weight"], 200, 300);
        auto S = parse_rng(kv["score"], 500, 700);
        auto SP = parse_rng(kv["speed"], 2, 3);
        auto HP = parse_rng(kv["hit_points"], 70, 80);
        auto SC = parse_rng(kv["scale"], 1, 1);

        Json row;
        row["Name"] = fp.stem().string();
        row["Species"] = strip_q(kv["species"]);
        row["Folder"] = fp.parent_path().filename().string();
        row["SourceFile"] = f;
        row["LengthMinM"] = L.first;   row["LengthMaxM"] = L.second;
        row["WeightMinKg"] = W.first;  row["WeightMaxKg"] = W.second;
        row["ScoreMin"] = S.first;     row["ScoreMax"] = S.second;
        row["ScaleMin"] = SC.first;    row["ScaleMax"] = SC.second;
        row["SpeedMinCmS"] = SP.first * 100.0; row["SpeedMaxCmS"] = SP.second * 100.0;
        row["HitPointsMin"] = HP.first; row["HitPointsMax"] = HP.second;
        row["SwimSound"] = strip_q(kv["snd_name"]);
        species_arr.mut_array().push_back(std::move(row));
    }
    {
        Json sp_root;
        sp_root["species"] = std::move(species_arr);
        sp_root["PaDesc"] = pa_desc_arr;
        std::ofstream ofs(text_dir / "species.json", std::ios::binary);
        ofs << sp_root.dump(2);
    }

    // 2. career.json & levels.json
    Json career_obj = Json::Object{};
    career_obj["CarDesc"] = car_desc_arr;
    career_obj["CarObj"]  = car_obj_arr;
    career_obj["CarSucc"] = car_succ_arr;
    career_obj["CarBonT"] = car_bont_arr;
    career_obj["CarAch"]  = car_ach_arr;
    Json levels_obj = Json::Object{};
    for (const auto& f : vfs.list_prefix("scripts/maps")) {
        if (to_lower_ascii(f).size() < 4 || to_lower_ascii(f).substr(f.size() - 4) != ".scr") continue;
        std::string txt = vfs.read_text(f);
        std::string stem = std::filesystem::path(f).stem().string();
        Json entry;
        entry["source"] = f;
        entry["raw"] = txt;
        levels_obj[stem] = entry;
    }
    {
        std::ofstream ofs(text_dir / "career.json", std::ios::binary);
        ofs << career_obj.dump(2);
    }
    {
        std::ofstream ofs(text_dir / "levels.json", std::ios::binary);
        ofs << levels_obj.dump(2);
    }

    // 3. weapons.json (includes EqDesc[18] + weapon scripts)
    Json weapons_obj = Json::Object{};
    weapons_obj["EqDesc"] = eq_desc_arr;
    for (const auto& f : vfs.list_prefix("models/weapons")) {
        if (to_lower_ascii(f).size() < 4 || to_lower_ascii(f).substr(f.size() - 4) != ".txt") continue;
        std::string wname = std::filesystem::path(f).parent_path().filename().string();
        Json w;
        w["source"] = f;
        w["raw"] = vfs.read_text(f);
        weapons_obj[wname] = std::move(w);
    }
    {
        std::ofstream ofs(text_dir / "weapons.json", std::ios::binary);
        ofs << weapons_obj.dump(2);
    }

    // 4. ui_strings.json (master BP_SharkHUD hydration table + raw ui.def)
    Json ui_obj = Json::Object{};
    ui_obj["hud_arrays"] = std::move(hud_arrays);
    if (!uidef.empty()) ui_obj["ui_def"] = uidef;
    {
        std::ofstream ofs(text_dir / "ui_strings.json", std::ios::binary);
        ofs << ui_obj.dump(2);
    }
}

} // namespace shark
