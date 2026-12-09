#pragma once
// Clean-room SRM1 (.srmesh) and SRS1 (.srskel) binary writers + geometry recipes (v2)
// Exact UE5 LH Z-up coordinate system & front-face winding verified against Gold Master cand75:
//   - Prism3D (RH Y-up cm) -> UE5 (LH Z-up cm): UE(X, Y, Z) = (Prism_X * S, Prism_Z * S, Prism_Y * S)
//   - Because Y<->Z swap already reflects handedness (det = -1), UNREVERSED (i0, i1, i2) yields
//     exact UE5 front-face CW winding with Cross(v2 - v0, v1 - v0) == +OutwardNormal!

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <limits>
#include <map>
#include <queue>
#include <random>
#include <set>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include "prism3d_parsers.h"

namespace shark {

inline Vec3f v3_sub(Vec3f a, Vec3f b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
inline Vec3f v3_add(Vec3f a, Vec3f b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
inline Vec3f v3_mul(Vec3f a, float s) { return {a.x * s, a.y * s, a.z * s}; }
inline float v3_dot(Vec3f a, Vec3f b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
inline Vec3f v3_cross(Vec3f a, Vec3f b) {
    return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}
inline Vec3f v3_norm(Vec3f v, Vec3f fallback = {0.0f, 0.0f, 1.0f}) {
    float l = std::sqrt(v3_dot(v, v));
    if (l < 1e-8f || !std::isfinite(l)) return fallback;
    return {v.x / l, v.y / l, v.z / l};
}

inline Vec3f prism_to_ue(Vec3f p, float scale) {
    return {p.x * scale, p.z * scale, p.y * scale};
}
inline Vec3f prism_nrm_to_ue(Vec3f n) {
    return v3_norm({n.x, n.z, n.y});
}

// Compute smooth LH front-face vertex normals: Cross(v2 - v0, v1 - v0) points +Outward in UE5
inline std::vector<Vec3f> compute_lh_normals(const std::vector<Vec3f>& pos,
                                             const std::vector<uint32_t>& indices) {
    std::vector<Vec3f> nrm(pos.size(), {0, 0, 0});
    for (size_t i = 0; i + 2 < indices.size(); i += 3) {
        uint32_t a = indices[i], b = indices[i + 1], c = indices[i + 2];
        if (a >= pos.size() || b >= pos.size() || c >= pos.size()) continue;
        Vec3f fn = v3_cross(v3_sub(pos[c], pos[a]), v3_sub(pos[b], pos[a]));
        nrm[a] = v3_add(nrm[a], fn);
        nrm[b] = v3_add(nrm[b], fn);
        nrm[c] = v3_add(nrm[c], fn);
    }
    for (auto& n : nrm) n = v3_norm(n, {0.0f, 0.0f, 1.0f});
    return nrm;
}

inline std::vector<Vec4f> compute_tangents(const std::vector<Vec3f>& pos,
                                           const std::vector<Vec3f>& nrm,
                                           const std::vector<Vec2f>& uv,
                                           const std::vector<uint32_t>& indices) {
    std::vector<Vec3f> tan1(pos.size(), {0, 0, 0});
    std::vector<Vec3f> tan2(pos.size(), {0, 0, 0});
    for (size_t i = 0; i + 2 < indices.size(); i += 3) {
        uint32_t i0 = indices[i], i1 = indices[i + 1], i2 = indices[i + 2];
        if (i0 >= pos.size() || i1 >= pos.size() || i2 >= pos.size()) continue;
        Vec3f e1 = v3_sub(pos[i1], pos[i0]);
        Vec3f e2 = v3_sub(pos[i2], pos[i0]);
        float du1 = uv[i1].x - uv[i0].x, dv1 = uv[i1].y - uv[i0].y;
        float du2 = uv[i2].x - uv[i0].x, dv2 = uv[i2].y - uv[i0].y;
        float det = du1 * dv2 - du2 * dv1;
        if (std::fabs(det) < 1e-8f) continue;
        float inv = 1.0f / det;
        Vec3f sdir = {(dv2 * e1.x - dv1 * e2.x) * inv, (dv2 * e1.y - dv1 * e2.y) * inv, (dv2 * e1.z - dv1 * e2.z) * inv};
        Vec3f tdir = {(du1 * e2.x - du2 * e1.x) * inv, (du1 * e2.y - du2 * e1.y) * inv, (du1 * e2.z - du2 * e1.z) * inv};
        tan1[i0] = v3_add(tan1[i0], sdir); tan1[i1] = v3_add(tan1[i1], sdir); tan1[i2] = v3_add(tan1[i2], sdir);
        tan2[i0] = v3_add(tan2[i0], tdir); tan2[i1] = v3_add(tan2[i1], tdir); tan2[i2] = v3_add(tan2[i2], tdir);
    }

    std::vector<Vec4f> out(pos.size());
    for (size_t i = 0; i < pos.size(); ++i) {
        Vec3f n = nrm[i];
        Vec3f t = tan1[i];
        Vec3f ortho = v3_sub(t, v3_mul(n, v3_dot(n, t)));
        if (v3_dot(ortho, ortho) < 1e-10f) {
            Vec3f ref = (std::fabs(n.z) < 0.9f) ? Vec3f{0, 0, 1} : Vec3f{1, 0, 0};
            ortho = v3_cross(ref, n);
        }
        ortho = v3_norm(ortho, {1.0f, 0.0f, 0.0f});
        float sign = (v3_dot(v3_cross(n, ortho), tan2[i]) < 0.0f) ? -1.0f : 1.0f;
        out[i] = {ortho.x, ortho.y, ortho.z, sign};
    }
    return out;
}

// ---------------------------------------------------------------------------
// SRM1 (.srmesh) Binary Format
// ---------------------------------------------------------------------------
struct SrMeshSection {
    uint32_t material_index = 0;
    uint32_t first_index = 0;
    uint32_t num_triangles = 0;
    uint32_t min_vertex_index = 0;
    uint32_t max_vertex_index = 0;
};

struct SrMeshData {
    uint32_t flags = 0;
    std::vector<SrMeshSection> sections;
    std::vector<Vec3f> positions;
    std::vector<Vec3f> normals;
    std::vector<Vec4f> tangents;
    std::vector<Vec2f> uv0;
    std::vector<Vec2f> uv1;
    std::vector<std::array<uint8_t, 4>> colors_bgra;
    std::vector<uint32_t> indices;
};

inline bool write_srmesh_file(const std::filesystem::path& path, const SrMeshData& m) {
    if (m.positions.empty() || m.indices.empty() || m.sections.empty()) return false;
    std::error_code ec;
    std::filesystem::create_directories(path.parent_path(), ec);
    std::ofstream ofs(path, std::ios::binary);
    if (!ofs) return false;

    Vec3f bmin{1e30f, 1e30f, 1e30f}, bmax{-1e30f, -1e30f, -1e30f};
    for (const auto& p : m.positions) {
        bmin.x = std::min(bmin.x, p.x); bmin.y = std::min(bmin.y, p.y); bmin.z = std::min(bmin.z, p.z);
        bmax.x = std::max(bmax.x, p.x); bmax.y = std::max(bmax.y, p.y); bmax.z = std::max(bmax.z, p.z);
    }

    uint32_t version = 1;
    uint32_t flags = m.flags;
    if (m.uv1.size() == m.positions.size()) flags |= 1u; else flags &= ~1u;
    if (m.colors_bgra.size() == m.positions.size()) flags |= 2u; else flags &= ~2u;
    uint32_t vcnt = static_cast<uint32_t>(m.positions.size());
    uint32_t icnt = static_cast<uint32_t>(m.indices.size());
    uint32_t scnt = static_cast<uint32_t>(m.sections.size());

    ofs.write("SRM1", 4);
    ofs.write(reinterpret_cast<const char*>(&version), 4);
    ofs.write(reinterpret_cast<const char*>(&flags), 4);
    ofs.write(reinterpret_cast<const char*>(&vcnt), 4);
    ofs.write(reinterpret_cast<const char*>(&icnt), 4);
    ofs.write(reinterpret_cast<const char*>(&scnt), 4);
    ofs.write(reinterpret_cast<const char*>(&bmin), 12);
    ofs.write(reinterpret_cast<const char*>(&bmax), 12);

    for (const auto& s : m.sections) {
        ofs.write(reinterpret_cast<const char*>(&s.material_index), 4);
        ofs.write(reinterpret_cast<const char*>(&s.first_index), 4);
        ofs.write(reinterpret_cast<const char*>(&s.num_triangles), 4);
        ofs.write(reinterpret_cast<const char*>(&s.min_vertex_index), 4);
        ofs.write(reinterpret_cast<const char*>(&s.max_vertex_index), 4);
    }

    ofs.write(reinterpret_cast<const char*>(m.positions.data()), static_cast<std::streamsize>(vcnt * sizeof(Vec3f)));
    ofs.write(reinterpret_cast<const char*>(m.normals.data()), static_cast<std::streamsize>(vcnt * sizeof(Vec3f)));
    ofs.write(reinterpret_cast<const char*>(m.tangents.data()), static_cast<std::streamsize>(vcnt * sizeof(Vec4f)));
    ofs.write(reinterpret_cast<const char*>(m.uv0.data()), static_cast<std::streamsize>(vcnt * sizeof(Vec2f)));
    if (flags & 1u) ofs.write(reinterpret_cast<const char*>(m.uv1.data()), static_cast<std::streamsize>(vcnt * sizeof(Vec2f)));
    if (flags & 2u) ofs.write(reinterpret_cast<const char*>(m.colors_bgra.data()), static_cast<std::streamsize>(vcnt * 4));
    ofs.write(reinterpret_cast<const char*>(m.indices.data()), static_cast<std::streamsize>(icnt * sizeof(uint32_t)));
    return ofs.good();
}

// ---------------------------------------------------------------------------
// SRS1 (.srskel) Binary Format
// ---------------------------------------------------------------------------
struct SrSkelSection {
    uint32_t material_index = 0;
    uint32_t first_index = 0;
    uint32_t num_triangles = 0;
    uint32_t base_vertex_index = 0;
    uint32_t num_vertices = 0;
};

struct SrMorphDelta { uint32_t vert_idx = 0; Vec3f dpos{}; Vec3f dnorm{}; };
struct SrMorphTarget { std::string name; std::vector<SrMorphDelta> deltas; };

struct SrSkelData {
    std::vector<std::string> bone_names;
    std::vector<SrSkelSection> sections;
    std::vector<Vec3f> positions;
    std::vector<Vec3f> normals;
    std::vector<Vec4f> tangents;
    std::vector<Vec2f> uv0;
    std::vector<std::array<uint8_t, 4>> bone_indices;
    std::vector<std::array<uint8_t, 4>> bone_weights;
    std::vector<uint32_t> indices;
    std::vector<SrMorphTarget> morphs;
};

inline bool write_srskel_file(const std::filesystem::path& path, const SrSkelData& m) {
    if (m.positions.empty() || m.indices.empty() || m.sections.empty() || m.bone_names.empty()) return false;
    std::error_code ec;
    std::filesystem::create_directories(path.parent_path(), ec);
    std::ofstream ofs(path, std::ios::binary);
    if (!ofs) return false;

    Vec3f bmin{1e30f, 1e30f, 1e30f}, bmax{-1e30f, -1e30f, -1e30f};
    for (const auto& p : m.positions) {
        bmin.x = std::min(bmin.x, p.x); bmin.y = std::min(bmin.y, p.y); bmin.z = std::min(bmin.z, p.z);
        bmax.x = std::max(bmax.x, p.x); bmax.y = std::max(bmax.y, p.y); bmax.z = std::max(bmax.z, p.z);
    }

    uint32_t version = 1;
    uint32_t flags = m.morphs.empty() ? 0u : 1u;
    uint32_t vcnt = static_cast<uint32_t>(m.positions.size());
    uint32_t icnt = static_cast<uint32_t>(m.indices.size());
    uint32_t scnt = static_cast<uint32_t>(m.sections.size());
    uint32_t bcnt = static_cast<uint32_t>(m.bone_names.size());
    uint32_t mcnt = static_cast<uint32_t>(m.morphs.size());

    ofs.write("SRS1", 4);
    ofs.write(reinterpret_cast<const char*>(&version), 4);
    ofs.write(reinterpret_cast<const char*>(&flags), 4);
    ofs.write(reinterpret_cast<const char*>(&vcnt), 4);
    ofs.write(reinterpret_cast<const char*>(&icnt), 4);
    ofs.write(reinterpret_cast<const char*>(&scnt), 4);
    ofs.write(reinterpret_cast<const char*>(&bcnt), 4);
    ofs.write(reinterpret_cast<const char*>(&mcnt), 4);
    ofs.write(reinterpret_cast<const char*>(&bmin), 12);
    ofs.write(reinterpret_cast<const char*>(&bmax), 12);

    for (const auto& bn : m.bone_names) {
        uint16_t len = static_cast<uint16_t>(bn.size());
        ofs.write(reinterpret_cast<const char*>(&len), 2);
        ofs.write(bn.data(), len);
    }
    for (const auto& s : m.sections) {
        ofs.write(reinterpret_cast<const char*>(&s.material_index), 4);
        ofs.write(reinterpret_cast<const char*>(&s.first_index), 4);
        ofs.write(reinterpret_cast<const char*>(&s.num_triangles), 4);
        ofs.write(reinterpret_cast<const char*>(&s.base_vertex_index), 4);
        ofs.write(reinterpret_cast<const char*>(&s.num_vertices), 4);
    }
    ofs.write(reinterpret_cast<const char*>(m.positions.data()), static_cast<std::streamsize>(vcnt * sizeof(Vec3f)));
    ofs.write(reinterpret_cast<const char*>(m.normals.data()), static_cast<std::streamsize>(vcnt * sizeof(Vec3f)));
    ofs.write(reinterpret_cast<const char*>(m.tangents.data()), static_cast<std::streamsize>(vcnt * sizeof(Vec4f)));
    ofs.write(reinterpret_cast<const char*>(m.uv0.data()), static_cast<std::streamsize>(vcnt * sizeof(Vec2f)));
    ofs.write(reinterpret_cast<const char*>(m.bone_indices.data()), static_cast<std::streamsize>(vcnt * 4));
    ofs.write(reinterpret_cast<const char*>(m.bone_weights.data()), static_cast<std::streamsize>(vcnt * 4));
    ofs.write(reinterpret_cast<const char*>(m.indices.data()), static_cast<std::streamsize>(icnt * sizeof(uint32_t)));

    for (const auto& mt : m.morphs) {
        uint16_t nlen = static_cast<uint16_t>(mt.name.size());
        ofs.write(reinterpret_cast<const char*>(&nlen), 2);
        ofs.write(mt.name.data(), nlen);
        uint32_t dcnt = static_cast<uint32_t>(mt.deltas.size());
        ofs.write(reinterpret_cast<const char*>(&dcnt), 4);
        for (const auto& d : mt.deltas) {
            ofs.write(reinterpret_cast<const char*>(&d.vert_idx), 4);
            ofs.write(reinterpret_cast<const char*>(&d.dpos), 12);
            ofs.write(reinterpret_cast<const char*>(&d.dnorm), 12);
        }
    }
    return ofs.good();
}

// ---------------------------------------------------------------------------
// Material Slot Matcher Helper (exact export_ue5.py `M_<folder>_<stem>` parity!)
// ---------------------------------------------------------------------------
inline std::string sanitize_shader_key(const std::string& shd) {
    std::string s = to_lower_ascii(shd);
    size_t dot = s.rfind('.');
    if (dot != std::string::npos) s = s.substr(0, dot);
    std::string out;
    for (char c : s) {
        if (std::isalnum(static_cast<unsigned char>(c))) out.push_back(c);
        else out.push_back('_');
    }
    return out;
}

inline std::string export_ue5_mat_name(const std::string& shd) {
    std::string s = to_lower_ascii(shd);
    if (s.rfind("shaders/", 0) == 0) s = s.substr(8);
    else if (s.rfind("models/", 0) == 0) s = s.substr(7);
    size_t dot = s.rfind('.');
    if (dot != std::string::npos) s = s.substr(0, dot);
    std::string out = "m_";
    bool prev_u = true;
    for (char c : s) {
        if (std::isalnum(static_cast<unsigned char>(c))) { out.push_back(c); prev_u = false; }
        else if (!prev_u) { out.push_back('_'); prev_u = true; }
    }
    while (!out.empty() && out.back() == '_') out.pop_back();
    return out;
}

inline uint32_t match_material_slot(const std::string& shd_path,
                                    const std::vector<std::string>& slot_names,
                                    uint32_t fallback_idx) {
    if (slot_names.empty()) return fallback_idx;
    std::string ue_mn = export_ue5_mat_name(shd_path);
    std::string ue_body = (ue_mn.size() > 2) ? ue_mn.substr(2) : ue_mn; // e.g. "palau_stone2"
    std::string stem = to_lower_ascii(std::filesystem::path(shd_path).stem().string());

    // 1. Exact export_ue5.py material name match (e.g. shaders/brush/wood1.shd -> M_brush_wood1 / MI_brush_wood1)
    for (uint32_t i = 0; i < slot_names.size(); ++i) {
        std::string sl = to_lower_ascii(slot_names[i]);
        if (sl == ue_mn || sl == ("mi_" + ue_body)) return i;
    }
    // 1b. Exact folder+stem suffix match (e.g. MI_Mystery_palau_stone2 -> palau_stone2)
    if (!ue_body.empty()) {
        std::string suf = "_" + ue_body;
        for (uint32_t i = 0; i < slot_names.size(); ++i) {
            std::string sl = to_lower_ascii(slot_names[i]);
            if (sl.size() >= suf.size() && sl.compare(sl.size() - suf.size(), suf.size(), suf) == 0) return i;
        }
    }
    // 2. Exact stem match
    for (uint32_t i = 0; i < slot_names.size(); ++i) {
        std::string sl = to_lower_ascii(slot_names[i]);
        if (sl == stem || sl == ("m_" + stem) || sl == ("mi_" + stem)) return i;
    }
    // 3. Longest suffix/substring match (prefer full ue_body before bare stem)
    int best_idx = -1;
    size_t best_score = 0;
    for (uint32_t i = 0; i < slot_names.size(); ++i) {
        std::string sl = to_lower_ascii(slot_names[i]);
        if (!ue_body.empty() && sl.find(ue_body) != std::string::npos && ue_body.size() + 100 > best_score) {
            best_score = ue_body.size() + 100;
            best_idx = static_cast<int>(i);
        } else if (!stem.empty() && sl.find(stem) != std::string::npos && stem.size() > best_score) {
            best_score = stem.size();
            best_idx = static_cast<int>(i);
        }
    }
    if (best_idx >= 0) return static_cast<uint32_t>(best_idx);
    return fallback_idx % static_cast<uint32_t>(slot_names.size());
}

// ---------------------------------------------------------------------------
// Recipe: GDT Terrain / CaribicWreck Split / Skybox Face -> SrMeshData
// ---------------------------------------------------------------------------
inline SrMeshData build_gdt_mesh(const VirtualFS& vfs,
                                 const std::string& gdt_relpath,
                                 float world_scale,
                                 const std::vector<std::string>& static_materials,
                                 const std::string& recipe,
                                 bool complex_collision = true,
                                 const std::string& sky_face_filter = "") {
    auto bytes = vfs.read_bytes(gdt_relpath);
    auto surfs = parse_gdt(bytes);

    std::string map_dir = std::filesystem::path(gdt_relpath).parent_path().generic_string();
    std::vector<std::string> tex_list;
    if (vfs.exists(map_dir + "/textures")) {
        tex_list = parse_map_textures_bytes(vfs.read_bytes(map_dir + "/textures"));
    }

    std::string sf_lo = to_lower_ascii(sky_face_filter);
    std::map<uint32_t, std::vector<const GdtSurface*>> groups;
    std::map<std::string, uint32_t> shader_to_slot;
    uint32_t next_fallback = 0;

    for (size_t si = 0; si < surfs.size(); ++si) {
        const auto& s = surfs[si];
        if (s.pos.empty() || s.indices.size() < 3) continue;
        std::string shd = (s.tex_idx < tex_list.size()) ? tex_list[s.tex_idx] : "";
        std::string shd_lo = to_lower_ascii(shd);

        // Skip invisible clip walls & surface ceiling (shaders/helpers/invis.shd)!
        if (shd_lo.find("helpers/invis") != std::string::npos || shd_lo.find("/invis") != std::string::npos) {
            continue;
        }
        // L_Mystery terrain skips properties/net2 matching cand75's SM_Mystery_Terrain (12,844 tris)
        if (to_lower_ascii(gdt_relpath).find("/mystery/") != std::string::npos &&
            shd_lo.find("net2") != std::string::npos) {
            continue;
        }
        if (recipe == "gdt_skybox_face" && !sf_lo.empty()) {
            if (shd_lo.find(sf_lo) == std::string::npos) continue;
        }
        bool is_hull = (shd_lo.find("ship") != std::string::npos ||
                        shd_lo.find("hull") != std::string::npos ||
                        shd_lo.find("wreck") != std::string::npos ||
                        shd_lo.find("metal") != std::string::npos ||
                        shd_lo.find("rust") != std::string::npos ||
                        shd_lo.find("iron") != std::string::npos);
        if (recipe == "gdt_caribic_hull" && !is_hull) continue;
        if (recipe == "gdt_caribic_nohull" && is_hull) continue;

        uint32_t slot = 0;
        if (recipe == "gdt_skybox_face") {
            slot = 0;
        } else {
            auto it = shader_to_slot.find(shd);
            if (it != shader_to_slot.end()) {
                slot = it->second;
            } else {
                slot = match_material_slot(shd, static_materials, next_fallback++);
                shader_to_slot[shd] = slot;
            }
        }
        groups[slot].push_back(&s);
    }

    if (groups.empty() && !surfs.empty()) {
        for (const auto& s : surfs) {
            if (!s.pos.empty() && s.indices.size() >= 3) {
                groups[0].push_back(&s);
                if (recipe == "gdt_skybox_face" && !sf_lo.empty()) break;
            }
        }
    }

    SrMeshData out;
    out.flags = 1u | 2u | (complex_collision ? 4u : 0u);

    for (const auto& [slot_idx, slist] : groups) {
        uint32_t first_idx = static_cast<uint32_t>(out.indices.size());
        uint32_t min_v = static_cast<uint32_t>(out.positions.size());

        for (const GdtSurface* sp : slist) {
            uint32_t vbase = static_cast<uint32_t>(out.positions.size());
            size_t nv = sp->pos.size();
            for (size_t vi = 0; vi < nv; ++vi) {
                out.positions.push_back(prism_to_ue(sp->pos[vi], world_scale));
                Vec3f n = (sp->has_normals && vi < sp->nrm.size())
                              ? prism_nrm_to_ue(sp->nrm[vi])
                              : prism_nrm_to_ue({sp->plane.x, sp->plane.y, sp->plane.z});
                out.normals.push_back(n);
                out.uv0.push_back(vi < sp->uv0.size() ? sp->uv0[vi] : Vec2f{0, 0});
                out.uv1.push_back((sp->has_lmuv && vi < sp->uv1.size()) ? sp->uv1[vi] : Vec2f{0, 0});
                if (vi < sp->rgba.size()) {
                    const auto& c = sp->rgba[vi];
                    out.colors_bgra.push_back({c[2], c[1], c[0], c[3]});
                } else {
                    out.colors_bgra.push_back({255, 255, 255, 255});
                }
            }
            size_t ntris = sp->indices.size() / 3;
            for (size_t ti = 0; ti < ntris; ++ti) {
                uint32_t i0 = sp->indices[ti * 3 + 0];
                uint32_t i1 = sp->indices[ti * 3 + 1];
                uint32_t i2 = sp->indices[ti * 3 + 2];
                if (i0 < nv && i1 < nv && i2 < nv) {
                    // UNREVERSED (i0, i1, i2) -> exact UE5 front-face CW under (x, z, y) reflection!
                    out.indices.push_back(vbase + i0);
                    out.indices.push_back(vbase + i1);
                    out.indices.push_back(vbase + i2);
                }
            }
        }

        uint32_t added_idx = static_cast<uint32_t>(out.indices.size()) - first_idx;
        if (added_idx >= 3) {
            SrMeshSection sec;
            sec.material_index = slot_idx;
            sec.first_index = first_idx;
            sec.num_triangles = added_idx / 3;
            sec.min_vertex_index = min_v;
            sec.max_vertex_index = static_cast<uint32_t>(out.positions.size()) - 1;
            out.sections.push_back(sec);
        }
    }

    if (out.positions.empty()) return out;
    out.tangents = compute_tangents(out.positions, out.normals, out.uv0, out.indices);
    return out;
}

// ---------------------------------------------------------------------------
// v1.0.7 Clean-Room CaribicWreck B5 Shipwreck Hull Builder (exact cand75 parity!):
//   1. Adaptive subdivision (edge > 35u, linear interp, NO Taubin Play-Doh melt!)
//   2. Midship jagged split across Y_local in [78..132]
//   3. Bow rigid-body transform (Y_local > 110, pivot (576, 150, -700):
//      Pitch +7.2 deg X, Roll -4.8 deg Y, Yaw -1.2 deg Z, Translate (-3, -16, -34))
//   4. Cut Breach 1 (Port/West Bow Career Secret swim-in tunnel) & Breach 3 (Starboard Aft)
//   5. Generate Slot 5 (M_FidWreckInner) reversed-winding interior steel lining (-3.5u along -N)
//   6. Localized M_FidWreckRust vertex colors (R:0.12..0.48, G:0.04..0.32, B:0..0.06, A:0.50..0.80)
// ---------------------------------------------------------------------------
inline void build_caribic_wreck_hull_v107(SrMeshData& m, const std::vector<std::string>& static_materials) {
    if (m.positions.empty() || m.indices.empty() || m.sections.empty()) return;

    struct HVert {
        Vec3f pos, nrm;
        Vec2f uv0, uv1;
    };
    struct HTri {
        uint32_t slot;
        HVert v[3];
    };

    auto v_lerp = [](const HVert& a, const HVert& b) -> HVert {
        HVert r;
        r.pos = v3_mul(v3_add(a.pos, b.pos), 0.5f);
        r.nrm = v3_norm(v3_add(a.nrm, b.nrm), a.nrm);
        r.uv0 = {0.5f * (a.uv0.x + b.uv0.x), 0.5f * (a.uv0.y + b.uv0.y)};
        r.uv1 = {0.5f * (a.uv1.x + b.uv1.x), 0.5f * (a.uv1.y + b.uv1.y)};
        return r;
    };
    auto edge_len = [](const Vec3f& a, const Vec3f& b) -> float {
        Vec3f d = v3_sub(b, a);
        return std::sqrt(v3_dot(d, d));
    };

    // 1. Adaptive longest-edge subdivision (max edge <= 35u, exact flat planes & crisp normals!)
    std::vector<HTri> sub_tris;
    sub_tris.reserve(m.indices.size() * 2);

    struct WorkItem { HTri tri; int depth; };
    std::vector<WorkItem> stack;
    stack.reserve(64);

    for (const auto& sec : m.sections) {
        uint32_t end_i = std::min<uint32_t>(sec.first_index + sec.num_triangles * 3,
                                            static_cast<uint32_t>(m.indices.size()));
        for (uint32_t ii = sec.first_index; ii + 2 < end_i; ii += 3) {
            uint32_t i0 = m.indices[ii], i1 = m.indices[ii + 1], i2 = m.indices[ii + 2];
            if (i0 >= m.positions.size() || i1 >= m.positions.size() || i2 >= m.positions.size()) continue;
            auto make_hv = [&](uint32_t idx) -> HVert {
                return {
                    m.positions[idx],
                    (idx < m.normals.size()) ? m.normals[idx] : Vec3f{0, 0, 1},
                    (idx < m.uv0.size()) ? m.uv0[idx] : Vec2f{0, 0},
                    (idx < m.uv1.size()) ? m.uv1[idx] : Vec2f{0, 0}
                };
            };
            stack.push_back({{sec.material_index, {make_hv(i0), make_hv(i1), make_hv(i2)}}, 0});
            while (!stack.empty()) {
                WorkItem cur = stack.back();
                stack.pop_back();
                float l01 = edge_len(cur.tri.v[0].pos, cur.tri.v[1].pos);
                float l12 = edge_len(cur.tri.v[1].pos, cur.tri.v[2].pos);
                float l20 = edge_len(cur.tri.v[2].pos, cur.tri.v[0].pos);
                float lmax = std::max({l01, l12, l20});
                if (lmax <= 35.0f || cur.depth >= 5) {
                    sub_tris.push_back(cur.tri);
                    continue;
                }
                if (l01 >= l12 && l01 >= l20) {
                    HVert mid = v_lerp(cur.tri.v[0], cur.tri.v[1]);
                    stack.push_back({{cur.tri.slot, {cur.tri.v[0], mid, cur.tri.v[2]}}, cur.depth + 1});
                    stack.push_back({{cur.tri.slot, {mid, cur.tri.v[1], cur.tri.v[2]}}, cur.depth + 1});
                } else if (l12 >= l20) {
                    HVert mid = v_lerp(cur.tri.v[1], cur.tri.v[2]);
                    stack.push_back({{cur.tri.slot, {cur.tri.v[0], cur.tri.v[1], mid}}, cur.depth + 1});
                    stack.push_back({{cur.tri.slot, {cur.tri.v[0], mid, cur.tri.v[2]}}, cur.depth + 1});
                } else {
                    HVert mid = v_lerp(cur.tri.v[2], cur.tri.v[0]);
                    stack.push_back({{cur.tri.slot, {cur.tri.v[0], cur.tri.v[1], mid}}, cur.depth + 1});
                    stack.push_back({{cur.tri.slot, {mid, cur.tri.v[1], cur.tri.v[2]}}, cur.depth + 1});
                }
            }
        }
    }

    // 2 & 3. Midship split (Y_local in [78..132] +- 12u jag) + Bow rigid-body transform (Y_local > 110)
    constexpr float kDeg2Rad = 3.14159265358979323846f / 180.0f;
    const float cp = std::cos(7.2f * kDeg2Rad),  sp = std::sin(7.2f * kDeg2Rad);
    const float cr = std::cos(-4.8f * kDeg2Rad), sr = std::sin(-4.8f * kDeg2Rad);
    const float cy_r = std::cos(-1.2f * kDeg2Rad), sy_r = std::sin(-1.2f * kDeg2Rad);
    const Vec3f kPivot{576.0f, 150.0f, -700.0f};
    const Vec3f kTrans{-3.0f, -16.0f, -34.0f};

    auto rot_bow = [&](const Vec3f& d) -> Vec3f {
        // Pitch +7.2 deg about X
        float x1 = d.x;
        float y1 = d.y * cp - d.z * sp;
        float z1 = d.y * sp + d.z * cp;
        // Roll -4.8 deg about Y (starboard down)
        float x2 = x1 * cr - z1 * sr;
        float y2 = y1;
        float z2 = z1 * cr + x1 * sr;
        // Yaw -1.2 deg about Z
        float x3 = x2 * cy_r - y2 * sy_r;
        float y3 = x2 * sy_r + y2 * cy_r;
        float z3 = z2;
        return {x3, y3, z3};
    };

    std::vector<HTri> final_tris;
    final_tris.reserve(sub_tris.size() * 2);

    // Find slot 5 (M_FidWreckInner)
    uint32_t slot_inner = 5u;
    for (uint32_t i = 0; i < static_materials.size(); ++i) {
        if (to_lower_ascii(static_materials[i]).find("inner") != std::string::npos) {
            slot_inner = i;
            break;
        }
    }
    bool emit_inner = (static_materials.empty() || slot_inner < static_materials.size());

    for (auto t : sub_tris) {
        float cx = (t.v[0].pos.x + t.v[1].pos.x + t.v[2].pos.x) / 3.0f;
        float cy = (t.v[0].pos.y + t.v[1].pos.y + t.v[2].pos.y) / 3.0f;
        float cz = (t.v[0].pos.z + t.v[1].pos.z + t.v[2].pos.z) / 3.0f;

        // 2. Midship jagged split chasm
        float jag = std::clamp(8.5f * std::sin(cx * 0.025f + cz * 0.031f) +
                               4.5f * std::cos(cx * 0.055f - cz * 0.043f), -12.0f, 12.0f);
        float y_min = std::min({t.v[0].pos.y, t.v[1].pos.y, t.v[2].pos.y});
        float y_max = std::max({t.v[0].pos.y, t.v[1].pos.y, t.v[2].pos.y});
        if ((cy >= 78.0f + jag && cy <= 132.0f + jag) || (y_min < 78.0f + jag && y_max > 132.0f + jag)) {
            continue;
        }

        // 3. Bow rigid-body transform (all bow triangles Y_local > 110)
        if (cy > 110.0f) {
            for (int k = 0; k < 3; ++k) {
                Vec3f d = v3_sub(t.v[k].pos, kPivot);
                t.v[k].pos = v3_add(v3_add(kPivot, rot_bow(d)), kTrans);
                t.v[k].nrm = v3_norm(rot_bow(t.v[k].nrm), {0, 0, 1});
            }
            cx = (t.v[0].pos.x + t.v[1].pos.x + t.v[2].pos.x) / 3.0f;
            cy = (t.v[0].pos.y + t.v[1].pos.y + t.v[2].pos.y) / 3.0f;
            cz = (t.v[0].pos.z + t.v[1].pos.z + t.v[2].pos.z) / 3.0f;
            // Re-trim bow edge after pitch/translate so pitched bow deck never slides back into midship chasm!
            float jag_post = std::clamp(8.5f * std::sin(cx * 0.025f + cz * 0.031f) +
                                        4.5f * std::cos(cx * 0.055f - cz * 0.043f), -12.0f, 12.0f);
            if (cy <= 125.0f + jag_post) {
                continue;
            }
        }

        // 4a. Breach 1 (Port/West Bow — Career Secret swim-in tunnel to SM_Deathdiver / VOL[3]!)
        //     Preserves forecastle deck roof (Z > -395), keel floor (Z < -590), starboard shell (X > 760)
        float b1_j = 5.5f * std::sin(cy * 0.045f + cz * 0.055f);
        if (cx < 730.0f &&
            cy >= (370.0f + b1_j) && cy <= (665.0f + b1_j) &&
            cz >= (-565.0f - b1_j) && cz <= (-405.0f + b1_j)) {
            continue;
        }

        // 4b. Breach 3 (Starboard/East Aft hole)
        float b3_j = 5.5f * std::sin(cy * 0.050f - cz * 0.060f);
        if (cx > 650.0f &&
            cy >= (-255.0f + b3_j) && cy <= (-45.0f + b3_j) &&
            cz >= (-705.0f - b3_j) && cz <= (-540.0f + b3_j)) {
            continue;
        }

        final_tris.push_back(t);

        // 5. Slot 5 (M_FidWreckInner): reversed-winding interior lining (-3.5u along -normal)
        if (emit_inner && cy >= -360.0f) {
            HTri in_t;
            in_t.slot = slot_inner;
            for (int k = 0; k < 3; ++k) {
                HVert hv = t.v[k];
                hv.pos = v3_sub(hv.pos, v3_mul(hv.nrm, 3.5f));
                hv.nrm = v3_mul(hv.nrm, -1.0f);
                in_t.v[k] = hv;
            }
            std::swap(in_t.v[1], in_t.v[2]); // reverse winding so interior walls face inward!
            final_tris.push_back(in_t);
        }
    }

    if (final_tris.empty()) return;

    // Group surviving triangles by material slot and emit clean SRM1 buffers with localized M_FidWreckRust VC
    std::map<uint32_t, std::vector<const HTri*>> by_slot;
    for (const auto& t : final_tris) by_slot[t.slot].push_back(&t);

    SrMeshData out;
    out.flags = m.flags | 1u | 2u; // UV1 + VertexColors + preserve complex_collision (bit2=4)
    out.positions.reserve(final_tris.size() * 3);
    out.normals.reserve(final_tris.size() * 3);
    out.uv0.reserve(final_tris.size() * 3);
    out.uv1.reserve(final_tris.size() * 3);
    out.colors_bgra.reserve(final_tris.size() * 3);
    out.indices.reserve(final_tris.size() * 3);

    for (const auto& [slot_idx, tlist] : by_slot) {
        uint32_t first_idx = static_cast<uint32_t>(out.indices.size());
        uint32_t min_v = static_cast<uint32_t>(out.positions.size());
        bool is_inner = (slot_idx == slot_inner);

        for (const HTri* tp : tlist) {
            uint32_t vbase = static_cast<uint32_t>(out.positions.size());
            for (int k = 0; k < 3; ++k) {
                const auto& hv = tp->v[k];
                const Vec3f& p = hv.pos;
                const Vec3f& n = hv.nrm;
                out.positions.push_back(p);
                out.normals.push_back(n);
                out.uv0.push_back(hv.uv0);
                out.uv1.push_back(hv.uv1);

                // 6. Localized M_FidWreckRust vertex colors (BGRA):
                //    R: 0.12..0.48 (rust concentrated at seams/breach rims/keel — keeps T_metal* plates crisp!)
                //    G: 0.04..0.32 (upward-facing deck sea moss), B: 0.00..0.06, A: 0.50..0.80 (crevice AO)
                float h_norm = std::clamp((p.z + 835.0f) / 560.0f, 0.0f, 1.0f);
                float up_k = std::clamp(n.z, 0.0f, 1.0f);
                float n1 = 0.5f + 0.5f * std::sin(p.x * 0.021f + p.y * 0.017f) * std::cos(p.y * 0.027f - p.z * 0.033f);
                float n2 = 0.5f + 0.5f * std::cos(p.x * 0.053f - p.z * 0.047f);

                // Boost rust near midship split & breach edges
                float d_split = std::fabs(p.y - 105.0f);
                float rim_split = std::clamp(1.0f - d_split / 90.0f, 0.0f, 1.0f);
                float d_b1 = std::hypot(std::max(0.0f, std::fabs(p.y - 517.0f) - 145.0f),
                                        std::max(0.0f, std::fabs(p.z + 485.0f) - 80.0f));
                float rim_b1 = (p.x < 750.0f) ? std::clamp(1.0f - d_b1 / 75.0f, 0.0f, 1.0f) : 0.0f;
                float rim_k = std::max(rim_split, rim_b1);

                float r_f, g_f, b_f, a_f;
                if (is_inner) {
                    r_f = std::clamp(0.36f + 0.14f * n1, 0.34f, 0.52f);
                    g_f = std::clamp(0.04f + 0.08f * n2, 0.04f, 0.14f);
                    b_f = std::clamp(0.01f + 0.02f * n2, 0.00f, 0.04f);
                    a_f = std::clamp(0.84f - 0.10f * h_norm, 0.70f, 0.88f);
                } else {
                    r_f = std::clamp(0.14f + 0.14f * n1 + 0.14f * rim_k + 0.08f * (1.0f - h_norm), 0.12f, 0.48f);
                    g_f = std::clamp(0.04f + 0.22f * up_k * (0.45f + 0.55f * n2) + 0.05f * (1.0f - h_norm), 0.04f, 0.32f);
                    b_f = std::clamp(0.01f + 0.04f * up_k * n2, 0.00f, 0.06f);
                    a_f = std::clamp(0.76f - 0.22f * h_norm - 0.06f * up_k + 0.06f * rim_k, 0.50f, 0.80f);
                }
                uint8_t cr = static_cast<uint8_t>(std::lround(r_f * 255.0f));
                uint8_t cg = static_cast<uint8_t>(std::lround(g_f * 255.0f));
                uint8_t cb = static_cast<uint8_t>(std::lround(b_f * 255.0f));
                uint8_t ca = static_cast<uint8_t>(std::lround(a_f * 255.0f));
                out.colors_bgra.push_back({cb, cg, cr, ca});
            }
            out.indices.push_back(vbase + 0);
            out.indices.push_back(vbase + 1);
            out.indices.push_back(vbase + 2);
        }

        uint32_t added_idx = static_cast<uint32_t>(out.indices.size()) - first_idx;
        if (added_idx >= 3) {
            out.sections.push_back({slot_idx, first_idx, added_idx / 3,
                                    min_v, static_cast<uint32_t>(out.positions.size() - 1)});
        }
    }

    out.tangents = compute_tangents(out.positions, out.normals, out.uv0, out.indices);
    m = std::move(out);
}

// ---------------------------------------------------------------------------
// Recipe: Canonical 300,000 x 300,000 x 153,000 cm Skybox Dome Panel
// ---------------------------------------------------------------------------
// Recipe: Skybox Face (`gdt_skybox_face`) -> 1:1 Exact Gold Master `SM_SkyBox_sky1..9.glb`!
// Every Gold Master skybox (sky1..sky9) uses this exact canonical box (glTF->UE5 `(x, z, y)*100`):
//   side1: X=+R, Y:-R->+R, Z:Z0->Z1, inward -X, UV=(0,0.51)->(1,0.51)->(1,0)->(0,0)
//   side2: Y=+R, X:+R->-R, Z:Z0->Z1, inward -Y, UV=(0,0.51)->(1,0.51)->(1,0)->(0,0)
//   side3: X=-R, Y:+R->-R, Z:Z0->Z1, inward +X, UV=(0,0.51)->(1,0.51)->(1,0)->(0,0)
//   side4: Y=-R, X:-R->+R, Z:Z0->Z1, inward +Y, UV=(0,0.51)->(1,0.51)->(1,0)->(0,0)
//   top:   Z=+R, (-R,-R)->(+R,-R)->(+R,+R)->(-R,+R), inward -Z, UV=(0,0)->(1,0)->(1,1)->(0,1)
// Note: V=0.51 at Z0=-3000 matches Gold Master exactly (clips the lower 49% horizon padding
// on MI_EnhSky_* & sky*_side* textures and guarantees 0 corner seams across all 16 levels!).
// ---------------------------------------------------------------------------
inline SrMeshData build_skybox_face_mesh(const VirtualFS& /*vfs*/,
                                         const std::string& /*gdt_relpath*/,
                                         const std::string& sky_face) {
    SrMeshData out;
    out.flags = 0; // no UV1/colors/collision needed on skybox panel
    constexpr float R = 150000.0f;
    constexpr float Z0 = -3000.0f;
    constexpr float Z1 = 150000.0f;
    std::string f = to_lower_ascii(sky_face);

    Vec3f p0, p1, p2, p3, n;
    Vec2f u0{0.0f, 0.51f}, u1{1.0f, 0.51f}, u2{1.0f, 0.0f}, u3{0.0f, 0.0f};
    if (f == "side1") {
        p0 = { R, -R, Z0}; p1 = { R,  R, Z0}; p2 = { R,  R, Z1}; p3 = { R, -R, Z1}; n = {-1.0f, 0.0f, 0.0f};
    } else if (f == "side2") {
        p0 = { R,  R, Z0}; p1 = {-R,  R, Z0}; p2 = {-R,  R, Z1}; p3 = { R,  R, Z1}; n = {0.0f, -1.0f, 0.0f};
    } else if (f == "side3") {
        p0 = {-R,  R, Z0}; p1 = {-R, -R, Z0}; p2 = {-R, -R, Z1}; p3 = {-R,  R, Z1}; n = {1.0f, 0.0f, 0.0f};
    } else if (f == "side4") {
        p0 = {-R, -R, Z0}; p1 = { R, -R, Z0}; p2 = { R, -R, Z1}; p3 = {-R, -R, Z1}; n = {0.0f, 1.0f, 0.0f};
    } else {
        // top: exact SM_SkyBox_sky1..9.glb vertex order (-R,-R)->(+R,-R)->(+R,+R)->(-R,+R)
        p0 = {-R, -R, Z1}; p1 = { R, -R, Z1}; p2 = { R,  R, Z1}; p3 = {-R,  R, Z1}; n = {0.0f, 0.0f, -1.0f};
        u0 = {0.0f, 0.0f}; u1 = {1.0f, 0.0f}; u2 = {1.0f, 1.0f}; u3 = {0.0f, 1.0f};
    }

    out.positions = {p0, p1, p2, p3};
    out.normals = {n, n, n, n};
    out.uv0 = {u0, u1, u2, u3};
    // Exact UE5 LH CW inward-facing winding: Cross(p2 - p0, p1 - p0) · n >= 0
    Vec3f e1 = v3_sub(p2, p0), e2 = v3_sub(p1, p0);
    out.indices = (v3_dot(v3_cross(e1, e2), n) >= 0.0f) ? std::vector<uint32_t>{0, 1, 2, 0, 2, 3}
                                                        : std::vector<uint32_t>{0, 2, 1, 0, 3, 2};
    out.tangents = compute_tangents(out.positions, out.normals, out.uv0, out.indices);
    out.sections.push_back({0, 0, 2, 0, 3});
    return out;
}

// ---------------------------------------------------------------------------
// Recipe: R33 Watertight Zero-Seam Multi-Material EdgeMirror Skirt
// Faithful C++ port of SharkRemake_GitHub/scripts/stage/r33/r33_polish_edge_seams.py:
//   - Transforms terrain triangles into exact .umap WORLD SPACE (tlx,tly,tlz,tsx,tsy,tsz)
//   - Filters upward-facing ground slots (nz_u > 0.25) & remaps blend tiles to solid base slots
//   - Flood-fills exterior ocean grid (CELL=180, EXTEND=8500), 2-ring weld collar (-2/-24cm),
//     Dijkstra exact nearest-boundary height mirroring + underwater gentle waves + 4-pass smooth!
// ---------------------------------------------------------------------------
struct EdgeMirrorParams {
    std::string map_name; // e.g. "mystery", "caribic_wreck"
    std::string terrain_mesh; // exact UE path of Terrain static mesh (e.g. SM_FidCW_TerrainNoHull)
    float tlx = 0.0f, tly = 0.0f, tlz = 0.0f;
    float tsx = 1.0f, tsy = 1.0f, tsz = 1.0f;
    bool has_pb = false;
    float bx0 = 0.0f, bx1 = 0.0f, by0 = 0.0f, by1 = 0.0f;
    int32_t fallback_ground_slot = -1;
    std::vector<uint8_t> slot_ground;
    std::vector<int32_t> solid_remap;
};

inline bool em_is_ground_slot_name(const std::string& mat_name) {
    std::string n = to_lower_ascii(mat_name);
    static const char* kNonGround[] = {
        "vol_light", "hull", "metal", "wood", "net", "fence", "plank",
        "rope", "cloth", "window", "glass", "door", "sign", "ladder", "pipe", "cable",
        "tree", "bilboard", "billboard", "caution"
    };
    for (const char* kw : kNonGround) {
        if (n.find(kw) != std::string::npos) return false;
    }
    return true;
}

inline bool em_bary_tri_z(float px, float py,
                          float ax, float ay, float az,
                          float bx, float by, float bz,
                          float cx, float cy, float cz,
                          float& out_z) {
    float v0x = cx - ax, v0y = cy - ay;
    float v1x = bx - ax, v1y = by - ay;
    float v2x = px - ax, v2y = py - ay;
    float d00 = v0x * v0x + v0y * v0y;
    float d01 = v0x * v1x + v0y * v1y;
    float d02 = v0x * v2x + v0y * v2y;
    float d11 = v1x * v1x + v1y * v1y;
    float d12 = v1x * v2x + v1y * v2y;
    float denom = d00 * d11 - d01 * d01;
    if (std::fabs(denom) < 1e-9f) return false;
    float inv = 1.0f / denom;
    float u = (d11 * d02 - d01 * d12) * inv;
    float v = (d00 * d12 - d01 * d02) * inv;
    if (u >= -1e-4f && v >= -1e-4f && (u + v) <= 1.0f + 1e-4f) {
        out_z = az * (1.0f - u - v) + cz * u + bz * v;
        return true;
    }
    return false;
}

inline SrMeshData build_edge_mirror_mesh(const SrMeshData& terrain,
                                         const std::vector<std::string>& skirt_materials = {},
                                         const std::vector<std::string>& terrain_materials = {},
                                         const EdgeMirrorParams& params = {}) {
    SrMeshData out;
    if (terrain.positions.empty() || terrain.indices.empty()) return out;

    constexpr float WATER_Z = 37.5f;
    constexpr float CELL = 180.0f;
    constexpr float EXTEND = 8500.0f;
    constexpr float UV_SCALE = 0.0020f;
    constexpr float kUnset = -1e29f;

    // Parse "SkirtMat_<K>" -> map terrain material_index K to EdgeMirror slot index [0..N-1]
    std::unordered_map<uint32_t, uint32_t> terr_slot_to_skirt;
    for (uint32_t si = 0; si < skirt_materials.size(); ++si) {
        const std::string& sm = skirt_materials[si];
        size_t us = sm.rfind('_');
        if (us != std::string::npos && us + 1 < sm.size()) {
            try {
                uint32_t k = static_cast<uint32_t>(std::stoul(sm.substr(us + 1)));
                terr_slot_to_skirt[k] = si;
            } catch (...) {}
        }
    }

    uint32_t fallback_skirt_slot = 0;
    if (params.fallback_ground_slot >= 0) {
        if (auto it = terr_slot_to_skirt.find(uint32_t(params.fallback_ground_slot)); it != terr_slot_to_skirt.end()) {
            fallback_skirt_slot = it->second;
        }
    }
    std::vector<bool> slot_is_gnd(std::max<size_t>({terrain_materials.size(), params.slot_ground.size(), size_t(64)}), true);
    if (!params.slot_ground.empty()) {
        for (size_t i = 0; i < params.slot_ground.size(); ++i) slot_is_gnd[i] = (params.slot_ground[i] != 0);
    } else {
        for (size_t i = 0; i < terrain_materials.size(); ++i) {
            slot_is_gnd[i] = em_is_ground_slot_name(terrain_materials[i]);
        }
    }

    // Collect world-space terrain triangles (matching r33_polish_edge_seams.py:372-417)
    struct WTri {
        uint32_t skirt_slot;
        bool is_gnd;
        float nz_u;
        float ax, ay, az, bx, by, bz, cx, cy, cz;
    };
    std::vector<WTri> all_tris;
    all_tris.reserve(terrain.indices.size() / 3);
    float tx0 = 1e30f, tx1 = -1e30f, ty0 = 1e30f, ty1 = -1e30f;

    auto xf_pt = [&](const Vec3f& p) -> Vec3f {
        return { p.x * params.tsx + params.tlx, p.y * params.tsy + params.tly, p.z * params.tsz + params.tlz };
    };

    for (const auto& sec : terrain.sections) {
        bool is_gnd = (sec.material_index < slot_is_gnd.size()) ? slot_is_gnd[sec.material_index] : true;
        uint32_t clean_terr_slot = sec.material_index;
        if (sec.material_index < params.solid_remap.size() && params.solid_remap[sec.material_index] >= 0) {
            clean_terr_slot = uint32_t(params.solid_remap[sec.material_index]);
        }
        uint32_t sslot = fallback_skirt_slot;
        if (auto it = terr_slot_to_skirt.find(clean_terr_slot); it != terr_slot_to_skirt.end()) {
            sslot = it->second;
        } else if (auto it2 = terr_slot_to_skirt.find(sec.material_index); it2 != terr_slot_to_skirt.end()) {
            sslot = it2->second;
        }
        uint32_t end_i = std::min<uint32_t>(sec.first_index + sec.num_triangles * 3,
                                            static_cast<uint32_t>(terrain.indices.size()));
        for (uint32_t ii = sec.first_index; ii + 2 < end_i; ii += 3) {
            uint32_t i0 = terrain.indices[ii], i1 = terrain.indices[ii + 1], i2 = terrain.indices[ii + 2];
            if (i0 >= terrain.positions.size() || i1 >= terrain.positions.size() || i2 >= terrain.positions.size()) continue;
            Vec3f a = xf_pt(terrain.positions[i0]);
            Vec3f b = xf_pt(terrain.positions[i1]);
            Vec3f c = xf_pt(terrain.positions[i2]);
            Vec3f n = v3_cross(v3_sub(b, a), v3_sub(c, a));
            float nl = std::sqrt(v3_dot(n, n));
            if (nl < 1e-4f || !std::isfinite(nl)) continue;
            float nz_u = std::fabs(n.z) / nl;
            all_tris.push_back({sslot, is_gnd, nz_u, a.x, a.y, a.z, b.x, b.y, b.z, c.x, c.y, c.z});
            tx0 = std::min({tx0, a.x, b.x, c.x}); tx1 = std::max({tx1, a.x, b.x, c.x});
            ty0 = std::min({ty0, a.y, b.y, c.y}); ty1 = std::max({ty1, a.y, b.y, c.y});
        }
    }
    if (all_tris.empty()) return out;

    float bx0 = params.has_pb ? params.bx0 : tx0;
    float bx1 = params.has_pb ? params.bx1 : tx1;
    float by0 = params.has_pb ? params.by0 : ty0;
    float by1 = params.has_pb ? params.by1 : ty1;

    float gx_min = std::floor((std::min(tx0, bx0) - EXTEND) / CELL) * CELL;
    float gy_min = std::floor((std::min(ty0, by0) - EXTEND) / CELL) * CELL;
    float gx_max = std::ceil((std::max(tx1, bx1) + EXTEND) / CELL) * CELL;
    float gy_max = std::ceil((std::max(ty1, by1) + EXTEND) / CELL) * CELL;

    int W = std::clamp(int(std::lround((gx_max - gx_min) / CELL)) + 1, 16, 420);
    int H = std::clamp(int(std::lround((gy_max - gy_min) / CELL)) + 1, 16, 420);
    float cell_x = (gx_max - gx_min) / float(W - 1);
    float cell_y = (gy_max - gy_min) / float(H - 1);
    const size_t N = size_t(W) * H;

    std::vector<uint8_t> occ(N, 0);
    std::vector<float> h_gnd(N, kUnset);
    std::vector<float> h_any(N, kUnset);
    std::vector<int32_t> mat_gnd(N, -1);
    std::vector<float> gnd_nz(N, -1.0f);

    for (const auto& t : all_tris) {
        // [04]/[13]/[15]: Non-ground cards/props (trees2, trees2a, properties_stone2, nets, signs)
        // must NEVER populate occ/h_any or EdgeMirror shoots 22m straight up over coastal cliffs!
        if (!t.is_gnd) continue;
        int ix0 = std::max(0, int(std::floor((std::min({t.ax, t.bx, t.cx}) - gx_min) / cell_x)));
        int ix1 = std::min(W - 1, int(std::ceil((std::max({t.ax, t.bx, t.cx}) - gx_min) / cell_x)));
        int iy0 = std::max(0, int(std::floor((std::min({t.ay, t.by, t.cy}) - gy_min) / cell_y)));
        int iy1 = std::min(H - 1, int(std::ceil((std::max({t.ay, t.by, t.cy}) - gy_min) / cell_y)));
        for (int iy = iy0; iy <= iy1; ++iy) {
            float vy = gy_min + iy * cell_y;
            size_t row = size_t(iy) * W;
            for (int ix = ix0; ix <= ix1; ++ix) {
                float vx = gx_min + ix * cell_x;
                float z_hit = 0.0f;
                if (em_bary_tri_z(vx, vy, t.ax, t.ay, t.az, t.bx, t.by, t.bz, t.cx, t.cy, t.cz, z_hit)) {
                    size_t idx = row + ix;
                    occ[idx] = 1;
                    if (h_any[idx] <= kUnset * 0.5f || z_hit > h_any[idx]) h_any[idx] = z_hit;
                    if (t.is_gnd) {
                        bool unset = (h_gnd[idx] <= kUnset * 0.5f);
                        if (unset || (t.nz_u > 0.25f && gnd_nz[idx] <= 0.25f) ||
                            ((t.nz_u > 0.25f) == (gnd_nz[idx] > 0.25f) && z_hit > h_gnd[idx])) {
                            h_gnd[idx] = z_hit;
                            gnd_nz[idx] = t.nz_u;
                            mat_gnd[idx] = int32_t(t.skirt_slot);
                        }
                    }
                }
            }
        }
        // Edge rasterization so thin border faces never drop out
        const float edges[3][6] = {
            {t.ax, t.ay, t.az, t.bx, t.by, t.bz},
            {t.bx, t.by, t.bz, t.cx, t.cy, t.cz},
            {t.cx, t.cy, t.cz, t.ax, t.ay, t.az}
        };
        for (int e = 0; e < 3; ++e) {
            float elen = std::hypot(edges[e][3] - edges[e][0], edges[e][4] - edges[e][1]);
            int steps = std::max(1, int(std::ceil(elen / (0.45f * CELL))));
            for (int s = 0; s <= steps; ++s) {
                float u = float(s) / float(steps);
                float sx_ = edges[e][0] + (edges[e][3] - edges[e][0]) * u;
                float sy_ = edges[e][1] + (edges[e][4] - edges[e][1]) * u;
                float sz_ = edges[e][2] + (edges[e][5] - edges[e][2]) * u;
                int ix = int(std::lround((sx_ - gx_min) / cell_x));
                int iy = int(std::lround((sy_ - gy_min) / cell_y));
                if (ix >= 0 && ix < W && iy >= 0 && iy < H) {
                    size_t idx = size_t(iy) * W + ix;
                    occ[idx] = 1;
                    if (h_any[idx] <= kUnset * 0.5f || sz_ > h_any[idx]) h_any[idx] = sz_;
                    if (t.is_gnd && h_gnd[idx] <= kUnset * 0.5f) {
                        h_gnd[idx] = sz_;
                        mat_gnd[idx] = int32_t(t.skirt_slot);
                    }
                }
            }
        }
    }

    std::vector<float> h_orig(N, kUnset);
    for (size_t i = 0; i < N; ++i) {
        if (occ[i] == 1) h_orig[i] = (h_gnd[i] > kUnset * 0.5f) ? h_gnd[i] : h_any[i];
    }

    std::string lo_map = to_lower_ascii(params.map_name);
    bool is_abyss_map = (lo_map.find("mystery") != std::string::npos);

    // Block flood-fill from leaking into interior play area (r33_polish_edge_seams.py:481-491)
    if (params.has_pb && !is_abyss_map) {
        constexpr float m_pb = 300.0f;
        int p_ix0 = std::max(1, int(std::ceil((bx0 + m_pb - gx_min) / cell_x)));
        int p_ix1 = std::min(W - 2, int(std::floor((bx1 - m_pb - gx_min) / cell_x)));
        int p_iy0 = std::max(1, int(std::ceil((by0 + m_pb - gy_min) / cell_y)));
        int p_iy1 = std::min(H - 2, int(std::floor((by1 - m_pb - gy_min) / cell_y)));
        for (int iy = p_iy0; iy <= p_iy1; ++iy) {
            size_t row = size_t(iy) * W;
            for (int ix = p_ix0; ix <= p_ix1; ++ix) {
                if (occ[row + ix] == 0) occ[row + ix] = 3;
            }
        }
    }

    // BFS flood-fill exterior ocean cells (occ == 2) from outer grid frame
    std::queue<std::pair<int, int>> q;
    for (int ix = 0; ix < W; ++ix) {
        for (int iy : {0, H - 1}) {
            size_t idx = size_t(iy) * W + ix;
            if (occ[idx] == 0) { occ[idx] = 2; q.push({ix, iy}); }
        }
    }
    for (int iy = 1; iy < H - 1; ++iy) {
        for (int ix : {0, W - 1}) {
            size_t idx = size_t(iy) * W + ix;
            if (occ[idx] == 0) { occ[idx] = 2; q.push({ix, iy}); }
        }
    }
    static const int kD4[4][2] = {{1,0},{-1,0},{0,1},{0,-1}};
    while (!q.empty()) {
        auto [cx_i, cy_i] = q.front(); q.pop();
        for (const auto& d : kD4) {
            int nx_i = cx_i + d[0], ny_i = cy_i + d[1];
            if (nx_i >= 0 && nx_i < W && ny_i >= 0 && ny_i < H) {
                size_t nidx = size_t(ny_i) * W + nx_i;
                if (occ[nidx] == 0) { occ[nidx] = 2; q.push({nx_i, ny_i}); }
            }
        }
    }

    // Identify 2-ring collar on terrain perimeter
    struct BCell { int ix, iy; size_t idx; };
    std::vector<BCell> boundary_cells;
    std::vector<uint8_t> collar_ring(N, 0);
    for (int iy = 1; iy < H - 1; ++iy) {
        size_t row = size_t(iy) * W;
        for (int ix = 1; ix < W - 1; ++ix) {
            size_t idx = row + ix;
            if (occ[idx] != 1) continue;
            bool adj_ext = false;
            for (int dy = -1; dy <= 1 && !adj_ext; ++dy) {
                for (int dx = -1; dx <= 1; ++dx) {
                    if (dx == 0 && dy == 0) continue;
                    if (occ[size_t(iy + dy) * W + (ix + dx)] == 2) { adj_ext = true; break; }
                }
            }
            if (adj_ext) {
                collar_ring[idx] = 1;
                boundary_cells.push_back({ix, iy, idx});
            }
        }
    }
    for (int iy = 1; iy < H - 1; ++iy) {
        size_t row = size_t(iy) * W;
        for (int ix = 1; ix < W - 1; ++ix) {
            size_t idx = row + ix;
            if (occ[idx] != 1 || collar_ring[idx] != 0) continue;
            for (int dy = -1; dy <= 1 && collar_ring[idx] == 0; ++dy) {
                for (int dx = -1; dx <= 1; ++dx) {
                    if (collar_ring[size_t(iy + dy) * W + (ix + dx)] == 1) { collar_ring[idx] = 2; break; }
                }
            }
        }
    }

    // Fill any missing mat_gnd on boundary ring from nearest neighbors
    for (const auto& bc : boundary_cells) {
        if (mat_gnd[bc.idx] < 0) {
            int32_t found_m = -1;
            for (int r = 1; r <= 4 && found_m < 0; ++r) {
                for (int dy = -r; dy <= r && found_m < 0; ++dy) {
                    for (int dx = -r; dx <= r; ++dx) {
                        int nx_i = bc.ix + dx, ny_i = bc.iy + dy;
                        if (nx_i >= 0 && nx_i < W && ny_i >= 0 && ny_i < H) {
                            int32_t mc = mat_gnd[size_t(ny_i) * W + nx_i];
                            if (mc >= 0) { found_m = mc; break; }
                        }
                    }
                }
            }
            mat_gnd[bc.idx] = (found_m >= 0) ? found_m : int32_t(fallback_skirt_slot);
        }
    }

    // Multi-source Dijkstra for exact Euclidean nearest boundary cell
    std::vector<int32_t> nearest_b(N, -1);
    std::vector<float> dist_sq(N, 1e18f);
    struct PqNode {
        float d2; int cx, cy, bx, by; int32_t b_idx;
        bool operator>(const PqNode& o) const { return d2 > o.d2; }
    };
    std::priority_queue<PqNode, std::vector<PqNode>, std::greater<PqNode>> pq;
    for (const auto& bc : boundary_cells) {
        nearest_b[bc.idx] = int32_t(bc.idx);
        dist_sq[bc.idx] = 0.0f;
        pq.push({0.0f, bc.ix, bc.iy, bc.ix, bc.iy, int32_t(bc.idx)});
    }
    static const int kD8[8][2] = {{1,0},{-1,0},{0,1},{0,-1},{1,1},{-1,1},{1,-1},{-1,-1}};
    while (!pq.empty()) {
        auto cur = pq.top(); pq.pop();
        size_t c_idx = size_t(cur.cy) * W + cur.cx;
        if (cur.d2 > dist_sq[c_idx] + 1e-6f) continue;
        for (const auto& d : kD8) {
            int nx_i = cur.cx + d[0], ny_i = cur.cy + d[1];
            if (nx_i >= 0 && nx_i < W && ny_i >= 0 && ny_i < H) {
                size_t nidx = size_t(ny_i) * W + nx_i;
                if (occ[nidx] != 2) continue;
                float dx_ = float(nx_i - cur.bx), dy_ = float(ny_i - cur.by);
                float nd2 = dx_ * dx_ + dy_ * dy_;
                if (nd2 < dist_sq[nidx] - 1e-6f) {
                    dist_sq[nidx] = nd2;
                    nearest_b[nidx] = cur.b_idx;
                    pq.push({nd2, nx_i, ny_i, cur.bx, cur.by, cur.b_idx});
                }
            }
        }
    }
    for (int iy = 1; iy < H - 1; ++iy) {
        size_t row = size_t(iy) * W;
        for (int ix = 1; ix < W - 1; ++ix) {
            size_t idx = row + ix;
            if (collar_ring[idx] == 2) {
                for (int dy = -1; dy <= 1 && nearest_b[idx] < 0; ++dy) {
                    for (int dx = -1; dx <= 1; ++dx) {
                        size_t nidx = size_t(iy + dy) * W + (ix + dx);
                        if (collar_ring[nidx] == 1) { nearest_b[idx] = int32_t(nidx); break; }
                    }
                }
            }
        }
    }

    auto smoothstep = [](float e0, float e1, float x) -> float {
        float t = std::clamp((x - e0) / std::max(e1 - e0, 1e-6f), 0.0f, 1.0f);
        return t * t * (3.0f - 2.0f * t);
    };
    auto cap_uw_z = [&](float z) -> float {
        float knee = WATER_Z - 140.0f;
        return (z <= knee) ? z : (knee + 45.0f * std::tanh((z - knee) / 140.0f));
    };
    auto sample_h_orig = [&](float wx, float wy, float fallback_z) -> float {
        float fx = (wx - gx_min) / cell_x, fy = (wy - gy_min) / cell_y;
        int ix0 = int(std::floor(fx)), iy0 = int(std::floor(fy));
        float tx = fx - ix0, ty = fy - iy0;
        float vals = 0.0f, wts = 0.0f;
        for (int dx = 0; dx <= 1; ++dx) {
            float wx_ = dx ? tx : (1.0f - tx);
            for (int dy = 0; dy <= 1; ++dy) {
                float wy_ = dy ? ty : (1.0f - ty);
                int ix = ix0 + dx, iy = iy0 + dy;
                if (ix >= 0 && ix < W && iy >= 0 && iy < H) {
                    float h = h_orig[size_t(iy) * W + ix];
                    if (h > kUnset * 0.5f) { float w = wx_ * wy_; vals += h * w; wts += w; }
                }
            }
        }
        return (wts > 0.1f) ? (vals / wts) : fallback_z;
    };

    std::vector<float> z_grid(N, kUnset);
    for (int iy = 0; iy < H; ++iy) {
        float vy = gy_min + iy * cell_y;
        size_t row = size_t(iy) * W;
        for (int ix = 0; ix < W; ++ix) {
            size_t idx = row + ix;
            if (collar_ring[idx] == 1) {
                float hz = (h_orig[idx] > kUnset * 0.5f) ? h_orig[idx] : -400.0f;
                // Above-water coastal cliff collars recess deeper so EdgeMirror NEVER pokes through steep cliff faces!
                z_grid[idx] = (hz > WATER_Z + 60.0f) ? (hz - 32.0f) : (hz - 2.0f);
            } else if (collar_ring[idx] == 2) {
                float hz = (h_orig[idx] > kUnset * 0.5f) ? h_orig[idx] : -424.0f;
                z_grid[idx] = (hz > WATER_Z + 60.0f) ? (hz - 64.0f) : (hz - 24.0f);
            } else if (occ[idx] == 2) {
                int32_t b_idx = nearest_b[idx];
                if (b_idx < 0) continue;
                int bx_i = b_idx % W, by_i = b_idx / W;
                float bx = gx_min + bx_i * cell_x, by = gy_min + by_i * cell_y;
                float bz = (h_orig[b_idx] > kUnset * 0.5f) ? h_orig[b_idx] : -400.0f;
                float vx = gx_min + ix * cell_x;
                float d_w = std::hypot(vx - bx, vy - by);
                float ux = (vx - bx) / std::max(d_w, 1.0f);
                float uy = (vy - by) / std::max(d_w, 1.0f);

                float d_ref = std::min(d_w, 2400.0f);
                float h_in = sample_h_orig(bx - ux * d_ref, by - uy * d_ref, bz);
                float raw_delta = h_in - bz;
                float delta_mir = (is_abyss_map && bz < -900.0f)
                    ? std::clamp(raw_delta, -450.0f, 0.0f)
                    : std::clamp(raw_delta, -320.0f, 140.0f);
                float w_mir = std::exp(-std::pow(d_w / 3200.0f, 2.0f)) * smoothstep(180.0f, 650.0f, d_w);
                float wave = (16.0f * std::sin(vx / 820.0f + 0.6f) * std::cos(vy / 770.0f - 0.35f) +
                              9.0f * std::sin((vx + vy) / 1350.0f + 1.2f)) * smoothstep(450.0f, 2000.0f, d_w);
                float d_roll = std::max(0.0f, d_w - 300.0f);

                float z_raw;
                if (is_abyss_map && bz < -900.0f) {
                    z_raw = bz + delta_mir * w_mir - 0.135f * d_roll + wave * 0.5f;
                } else if (bz < WATER_Z - 15.0f) {
                    float z_uncapped = bz + delta_mir * w_mir - 0.048f * d_roll + wave;
                    float w_cap = smoothstep(550.0f, 2200.0f, d_w);
                    z_raw = z_uncapped * (1.0f - w_cap) + cap_uw_z(z_uncapped) * w_cap;
                } else {
                    // Above-water cliff/shore exterior rolls strictly downward behind cliff (never spikes over cliff face!)
                    z_raw = std::min(bz - 18.0f, bz + std::min(delta_mir, 25.0f) * w_mir * 0.30f - 0.035f * d_roll + wave * 0.3f);
                }
                z_grid[idx] = z_raw;
            }
        }
    }

    // 4-pass Laplacian smoothing on exterior skirt (pinned at collar!)
    for (int pass = 0; pass < 4; ++pass) {
        std::vector<float> z_next = z_grid;
        for (int iy = 1; iy < H - 1; ++iy) {
            size_t row = size_t(iy) * W;
            for (int ix = 1; ix < W - 1; ++ix) {
                size_t idx = row + ix;
                if (occ[idx] != 2 || z_grid[idx] <= kUnset * 0.5f) continue;
                float d_w = std::sqrt(dist_sq[idx]) * CELL;
                float alpha = 0.45f * smoothstep(350.0f, 950.0f, d_w);
                if (alpha < 1e-3f) continue;
                float s_z = 0.0f; int cnt = 0;
                for (size_t nidx : {idx - 1, idx + 1, idx - W, idx + W}) {
                    if (z_grid[nidx] > kUnset * 0.5f) { s_z += z_grid[nidx]; ++cnt; }
                }
                if (cnt >= 2) z_next[idx] = z_grid[idx] * (1.0f - alpha) + (s_z / float(cnt)) * alpha;
            }
        }
        z_grid = std::move(z_next);
    }

    // Emit vertices & triangles grouped by nearest boundary SkirtMat_<K> slot
    std::vector<int32_t> grid_vid(N, -1);
    for (int iy = 0; iy < H; ++iy) {
        float y = gy_min + iy * cell_y;
        size_t row = size_t(iy) * W;
        for (int ix = 0; ix < W; ++ix) {
            size_t idx = row + ix;
            if (z_grid[idx] <= kUnset * 0.5f) continue;
            float x = gx_min + ix * cell_x;
            grid_vid[idx] = static_cast<int32_t>(out.positions.size());
            out.positions.push_back({x, y, z_grid[idx]});
            out.uv0.push_back({x * UV_SCALE, y * UV_SCALE});
        }
    }

    std::map<uint32_t, std::vector<uint32_t>> slot_indices;
    for (int iy = 0; iy < H - 1; ++iy) {
        for (int ix = 0; ix < W - 1; ++ix) {
            size_t i00 = size_t(iy) * W + ix;
            size_t i10 = i00 + 1;
            size_t i01 = i00 + W;
            size_t i11 = i01 + 1;
            int32_t v00 = grid_vid[i00], v10 = grid_vid[i10], v01 = grid_vid[i01], v11 = grid_vid[i11];
            if (v00 < 0 || v10 < 0 || v01 < 0 || v11 < 0) continue;

            // Exact r33_polish_edge_seams.py:775-777 guard: NEVER emit interior collar_ring==2 cliff quads!
            bool has_ext = (occ[i00] == 2 || occ[i10] == 2 || occ[i01] == 2 || occ[i11] == 2);
            bool has_r1  = (collar_ring[i00] == 1 || collar_ring[i10] == 1 || collar_ring[i01] == 1 || collar_ring[i11] == 1);
            if (!(has_ext || has_r1)) continue;

            // Suppress steep above-water cliff-draping spikes (fixes CaliforniaBeach & AfricaReef green/brown curtains!)
            float z00 = z_grid[i00], z10 = z_grid[i10], z01 = z_grid[i01], z11 = z_grid[i11];
            float q_zmax = std::max({z00, z10, z01, z11});
            float q_zmin = std::min({z00, z10, z01, z11});
            bool touches_terr = (occ[i00] == 1 || occ[i10] == 1 || occ[i01] == 1 || occ[i11] == 1);
            if (touches_terr && q_zmax > WATER_Z + 80.0f && (q_zmax - q_zmin) > 200.0f) continue;
            // Also skip pure collar-only quads sitting high above water on steep coastal cliffs
            if (!has_ext && q_zmax > WATER_Z + 90.0f) continue;

            int32_t b_ref = -1;
            for (size_t ci : {i00, i10, i11, i01}) {
                int32_t bi = nearest_b[ci];
                if (bi >= 0 && mat_gnd[bi] >= 0) { b_ref = bi; break; }
            }
            uint32_t slot = (b_ref >= 0 && mat_gnd[b_ref] >= 0) ? uint32_t(mat_gnd[b_ref]) : fallback_skirt_slot;
            auto& dst_idx = slot_indices[slot];
            // Upward-facing UE5 LH CW winding: Cross(v2-v0, v1-v0) = +Z!
            dst_idx.push_back(v00); dst_idx.push_back(v01); dst_idx.push_back(v11);
            dst_idx.push_back(v00); dst_idx.push_back(v11); dst_idx.push_back(v10);
        }
    }

    // Compact 75cm underwater seam-seal flange (r33_polish_edge_seams.py:799-940) -> watertight seabed borders!
    {
        auto sample_z_skirt = [&](float wx, float wy, float fb) -> float {
            float fx = (wx - gx_min) / cell_x, fy = (wy - gy_min) / cell_y;
            int ix0 = int(std::floor(fx)), iy0 = int(std::floor(fy));
            float tx = fx - ix0, ty = fy - iy0;
            float vals = 0.0f, wts = 0.0f;
            for (int dx = 0; dx <= 1; ++dx) {
                float wx_ = dx ? tx : (1.0f - tx);
                for (int dy = 0; dy <= 1; ++dy) {
                    float wy_ = dy ? ty : (1.0f - ty);
                    int ix = ix0 + dx, iy = iy0 + dy;
                    if (ix >= 0 && ix < W && iy >= 0 && iy < H) {
                        float zv = z_grid[size_t(iy) * W + ix];
                        if (zv > kUnset * 0.5f) { float w = wx_ * wy_; vals += zv * w; wts += w; }
                    }
                }
            }
            return (wts > 0.1f) ? (vals / wts) : fb;
        };
        struct QPt { int64_t x, y, z; bool operator<(const QPt& o) const { return std::tie(x,y,z) < std::tie(o.x,o.y,o.z); } bool operator==(const QPt& o) const { return x==o.x && y==o.y && z==o.z; } };
        auto qv = [](const Vec3f& p) -> QPt { return {int64_t(std::llround(p.x * 2.0)), int64_t(std::llround(p.y * 2.0)), int64_t(std::llround(p.z * 2.0))}; };
        struct EdgeRec { int cnt = 0; Vec3f a, b, c; uint32_t slot = 0; };
        std::map<std::pair<QPt, QPt>, EdgeRec> edges;
        for (const auto& t : all_tris) {
            if (!t.is_gnd) continue;
            Vec3f pts[3] = {{t.ax, t.ay, t.az}, {t.bx, t.by, t.bz}, {t.cx, t.cy, t.cz}};
            QPt qs[3] = {qv(pts[0]), qv(pts[1]), qv(pts[2])};
            for (int e = 0; e < 3; ++e) {
                int e1 = (e + 1) % 3, e2 = (e + 2) % 3;
                if (qs[e] == qs[e1]) continue;
                auto ek = (qs[e] < qs[e1]) ? std::make_pair(qs[e], qs[e1]) : std::make_pair(qs[e1], qs[e]);
                auto& er = edges[ek];
                if (++er.cnt == 1) { er.a = pts[e]; er.b = pts[e1]; er.c = pts[e2]; er.slot = t.skirt_slot; }
            }
        }
        auto add_flange_tri = [&](uint32_t sl, const Vec3f& pA, const Vec3f& pB, const Vec3f& pC) {
            Vec3f e1 = v3_sub(pC, pA), e2 = v3_sub(pB, pA);
            Vec3f gn = v3_cross(e1, e2);
            if (v3_dot(gn, gn) < 1e-6f) return;
            uint32_t v0 = uint32_t(out.positions.size());
            out.positions.push_back(pA); out.uv0.push_back({pA.x * UV_SCALE, pA.y * UV_SCALE});
            out.positions.push_back(pB); out.uv0.push_back({pB.x * UV_SCALE, pB.y * UV_SCALE});
            out.positions.push_back(pC); out.uv0.push_back({pC.x * UV_SCALE, pC.y * UV_SCALE});
            auto& dst = slot_indices[sl];
            if (gn.z >= 0.0f) { dst.push_back(v0); dst.push_back(v0 + 1); dst.push_back(v0 + 2); }
            else              { dst.push_back(v0); dst.push_back(v0 + 2); dst.push_back(v0 + 1); }
        };
        for (const auto& [ek, er] : edges) {
            if (er.cnt != 1) continue;
            float elen = std::hypot(er.b.x - er.a.x, er.b.y - er.a.y);
            if (elen < 5.0f) continue;
            // Strictly underwater / near-waterline only (NEVER drape above-water cliffs!)
            if (std::max(er.a.z, er.b.z) > WATER_Z + 40.0f) continue;
            float mx = 0.5f * (er.a.x + er.b.x), my = 0.5f * (er.a.y + er.b.y);
            int ixm = int(std::lround((mx - gx_min) / cell_x)), iym = int(std::lround((my - gy_min) / cell_y));
            float best_d2 = 1e18f, ex_best = 0.0f, ey_best = 0.0f;
            int32_t best_sl = -1;
            bool found_ext = false;
            for (int dy = -3; dy <= 3; ++dy) {
                int ny_ = iym + dy; if (ny_ < 0 || ny_ >= H) continue;
                for (int dx = -3; dx <= 3; ++dx) {
                    int nx_ = ixm + dx; if (nx_ < 0 || nx_ >= W) continue;
                    size_t cidx = size_t(ny_) * W + nx_;
                    if (occ[cidx] == 2) {
                        float wx = gx_min + nx_ * cell_x, wy = gy_min + ny_ * cell_y;
                        float d2 = (wx - mx) * (wx - mx) + (wy - my) * (wy - my);
                        if (d2 < best_d2) {
                            best_d2 = d2; ex_best = wx; ey_best = wy; found_ext = true;
                            int32_t bi = nearest_b[cidx];
                            if (bi >= 0 && mat_gnd[bi] >= 0) best_sl = mat_gnd[bi];
                        }
                    }
                }
            }
            if (!found_ext) continue;
            float ux = -(er.b.y - er.a.y) / elen, uy = (er.b.x - er.a.x) / elen;
            if ((mx - er.c.x) * ux + (my - er.c.y) * uy < 0.0f) { ux = -ux; uy = -uy; }
            float dxe = ex_best - mx, dye = ey_best - my;
            if (dxe * ux + dye * uy < -0.15f * std::hypot(dxe, dye)) { ux = -ux; uy = -uy; }
            Vec3f pA_in  = {er.a.x - ux * 16.0f, er.a.y - uy * 16.0f, er.a.z - 3.5f};
            Vec3f pB_in  = {er.b.x - ux * 16.0f, er.b.y - uy * 16.0f, er.b.z - 3.5f};
            Vec3f pA_lip = {er.a.x + ux * 6.0f,  er.a.y + uy * 6.0f,  er.a.z - 1.5f};
            Vec3f pB_lip = {er.b.x + ux * 6.0f,  er.b.y + uy * 6.0f,  er.b.z - 1.5f};
            float ax_o = er.a.x + ux * 75.0f, ay_o = er.a.y + uy * 75.0f;
            float bx_o = er.b.x + ux * 75.0f, by_o = er.b.y + uy * 75.0f;
            float za_o = std::clamp(sample_z_skirt(ax_o, ay_o, er.a.z - 35.0f) - 8.0f, er.a.z - 180.0f, er.a.z - 5.0f);
            float zb_o = std::clamp(sample_z_skirt(bx_o, by_o, er.b.z - 35.0f) - 8.0f, er.b.z - 180.0f, er.b.z - 5.0f);
            Vec3f pA_out = {ax_o, ay_o, za_o};
            Vec3f pB_out = {bx_o, by_o, zb_o};
            uint32_t sl = (best_sl >= 0) ? uint32_t(best_sl) : er.slot;
            add_flange_tri(sl, pA_in, pB_in, pB_lip);
            add_flange_tri(sl, pA_in, pB_lip, pA_lip);
            add_flange_tri(sl, pA_lip, pB_lip, pB_out);
            add_flange_tri(sl, pA_lip, pB_out, pA_out);
        }
    }

    for (const auto& [slot, idxs] : slot_indices) {
        if (idxs.size() < 3) continue;
        uint32_t first_idx = static_cast<uint32_t>(out.indices.size());
        uint32_t min_v = UINT32_MAX, max_v = 0;
        for (uint32_t vi : idxs) {
            min_v = std::min(min_v, vi);
            max_v = std::max(max_v, vi);
            out.indices.push_back(vi);
        }
        out.sections.push_back({slot, first_idx, static_cast<uint32_t>(idxs.size() / 3), min_v, max_v});
    }

    if (out.indices.empty()) return out;
    out.flags = 0;
    out.normals = compute_lh_normals(out.positions, out.indices);
    out.tangents = compute_tangents(out.positions, out.normals, out.uv0, out.indices);
    return out;
}

// Welded Taubin smoothing (zero shrinkage, preserves open boundary edges)
inline void taubin_smooth_positions(std::vector<Vec3f>& pos, const std::vector<uint32_t>& idx,
                                    int iters = 3, float lam = 0.50f, float mu = -0.53f,
                                    bool pin_borders = true) {
    if (pos.empty() || idx.size() < 3) return;
    const size_t nv = pos.size();
    // Weld spatially coincident vertices (so UV seams stay watertight during smoothing!)
    struct PosKey {
        int64_t x, y, z;
        bool operator==(const PosKey& o) const { return x == o.x && y == o.y && z == o.z; }
    };
    struct PosKeyHash {
        size_t operator()(const PosKey& k) const {
            size_t h = std::hash<int64_t>{}(k.x);
            h ^= std::hash<int64_t>{}(k.y) + 0x9e3779b9 + (h << 6) + (h >> 2);
            h ^= std::hash<int64_t>{}(k.z) + 0x9e3779b9 + (h << 6) + (h >> 2);
            return h;
        }
    };
    std::unordered_map<PosKey, uint32_t, PosKeyHash> weld_map;
    std::vector<uint32_t> canon(nv);
    std::vector<Vec3f> wpos;
    for (size_t i = 0; i < nv; ++i) {
        PosKey k{int64_t(std::llround(pos[i].x * 100.0)),
                 int64_t(std::llround(pos[i].y * 100.0)),
                 int64_t(std::llround(pos[i].z * 100.0))};
        auto it = weld_map.find(k);
        if (it != weld_map.end()) {
            canon[i] = it->second;
        } else {
            uint32_t cid = static_cast<uint32_t>(wpos.size());
            weld_map[k] = cid;
            canon[i] = cid;
            wpos.push_back(pos[i]);
        }
    }
    const size_t nw = wpos.size();
    std::vector<std::vector<uint32_t>> adj(nw);
    std::unordered_map<uint64_t, uint32_t> edge_cnt;
    auto add_edge = [&](uint32_t a, uint32_t b) {
        if (a == b) return;
        adj[a].push_back(b); adj[b].push_back(a);
        uint64_t ek = (uint64_t(std::min(a, b)) << 32) | std::max(a, b);
        edge_cnt[ek]++;
    };
    for (size_t i = 0; i + 2 < idx.size(); i += 3) {
        uint32_t a = canon[idx[i]], b = canon[idx[i + 1]], c = canon[idx[i + 2]];
        add_edge(a, b); add_edge(b, c); add_edge(c, a);
    }
    for (auto& nb : adj) {
        std::sort(nb.begin(), nb.end());
        nb.erase(std::unique(nb.begin(), nb.end()), nb.end());
    }
    std::vector<uint8_t> is_border(nw, 0);
    if (pin_borders) {
        for (const auto& [ek, c] : edge_cnt) {
            if (c == 1) { is_border[ek >> 32] = 1; is_border[ek & 0xFFFFFFFFu] = 1; }
        }
    }
    std::vector<Vec3f> next_w(nw);
    for (int it = 0; it < iters; ++it) {
        for (float factor : {lam, mu}) {
            next_w = wpos;
            for (size_t i = 0; i < nw; ++i) {
                if ((pin_borders && is_border[i]) || adj[i].empty()) continue;
                Vec3f avg{0, 0, 0};
                for (uint32_t nb : adj[i]) avg = v3_add(avg, wpos[nb]);
                avg = v3_mul(avg, 1.0f / float(adj[i].size()));
                next_w[i] = v3_add(wpos[i], v3_mul(v3_sub(avg, wpos[i]), factor));
            }
            wpos.swap(next_w);
        }
    }
    for (size_t i = 0; i < nv; ++i) pos[i] = wpos[canon[i]];
}

inline void subdivide_mesh_midpoint(SrMeshData& mesh, int passes, bool relax = true) {
    for (int pass = 0; pass < passes; ++pass) {
        if (mesh.positions.empty() || mesh.indices.empty()) return;
        std::vector<Vec3f> new_pos = mesh.positions;
        std::vector<Vec2f> new_uv = mesh.uv0;
        std::vector<uint32_t> new_idx;
        std::vector<SrMeshSection> new_secs;
        new_idx.reserve(mesh.indices.size() * 4);

        auto edge_key = [](uint32_t a, uint32_t b) -> uint64_t {
            if (a > b) std::swap(a, b);
            return (uint64_t(a) << 32) | uint64_t(b);
        };
        std::unordered_map<uint64_t, uint32_t> mid_cache;
        auto get_mid = [&](uint32_t a, uint32_t b) -> uint32_t {
            uint64_t k = edge_key(a, b);
            auto it = mid_cache.find(k);
            if (it != mid_cache.end()) return it->second;
            uint32_t id = static_cast<uint32_t>(new_pos.size());
            new_pos.push_back(v3_mul(v3_add(new_pos[a], new_pos[b]), 0.5f));
            new_uv.push_back({0.5f * (new_uv[a].x + new_uv[b].x), 0.5f * (new_uv[a].y + new_uv[b].y)});
            mid_cache[k] = id;
            return id;
        };

        for (const auto& sec : mesh.sections) {
            uint32_t first_idx = static_cast<uint32_t>(new_idx.size());
            uint32_t min_v = UINT32_MAX, max_v = 0;
            uint32_t end_i = std::min<uint32_t>(sec.first_index + sec.num_triangles * 3,
                                                static_cast<uint32_t>(mesh.indices.size()));
            for (uint32_t i = sec.first_index; i + 2 < end_i; i += 3) {
                uint32_t v0 = mesh.indices[i], v1 = mesh.indices[i + 1], v2 = mesh.indices[i + 2];
                uint32_t m01 = get_mid(v0, v1), m12 = get_mid(v1, v2), m20 = get_mid(v2, v0);
                uint32_t tris[12] = {v0, m01, m20,  m01, v1, m12,  m20, m12, v2,  m01, m12, m20};
                for (uint32_t vi : tris) {
                    min_v = std::min(min_v, vi);
                    max_v = std::max(max_v, vi);
                    new_idx.push_back(vi);
                }
            }
            uint32_t added = static_cast<uint32_t>(new_idx.size()) - first_idx;
            if (added >= 3) {
                new_secs.push_back({sec.material_index, first_idx, added / 3, min_v, max_v});
            }
        }
        if (relax) {
            taubin_smooth_positions(new_pos, new_idx, 1, 0.40f, -0.42f, true);
        }
        mesh.positions = std::move(new_pos);
        mesh.uv0 = std::move(new_uv);
        mesh.indices = std::move(new_idx);
        mesh.sections = std::move(new_secs);
    }
}

// Faithful C++ port of cand75/stage/cb/s28v_dense2.py:
// High-detail organic foliage (blades: cupped/arched/twisted/rippled; bulky coral/anemone: welded Taubin smooth)
inline void enhance_foliage_dense2(SrMeshData& mesh, uint32_t seed) {
    if (mesh.positions.empty() || mesh.indices.size() < 3) return;
    size_t orig_tris = mesh.indices.size() / 3;
    // Match s28v_dense2.py triangle targets (8->512, 13->832, 20->1280, 70->1120, 171->2736)
    int passes = (orig_tris <= 32) ? 3 : ((orig_tris <= 320) ? 2 : 1);
    subdivide_mesh_midpoint(mesh, passes, false);

    const size_t nv = mesh.positions.size();
    // Connected islands via triangle connectivity + coincident vertex welding
    std::vector<uint32_t> par(nv);
    for (size_t i = 0; i < nv; ++i) par[i] = uint32_t(i);
    auto uf_find = [&](uint32_t i) {
        while (par[i] != i) { par[i] = par[par[i]]; i = par[i]; }
        return i;
    };
    auto uf_union = [&](uint32_t a, uint32_t b) {
        a = uf_find(a); b = uf_find(b);
        if (a != b) par[a] = b;
    };
    for (size_t i = 0; i + 2 < mesh.indices.size(); i += 3) {
        uf_union(mesh.indices[i], mesh.indices[i + 1]);
        uf_union(mesh.indices[i + 1], mesh.indices[i + 2]);
    }
    struct PKey { int64_t x, y, z; bool operator==(const PKey& o) const { return x==o.x && y==o.y && z==o.z; } };
    struct PKeyH { size_t operator()(const PKey& k) const { return size_t(k.x * 73856093LL ^ k.y * 19349663LL ^ k.z * 83492791LL); } };
    std::unordered_map<PKey, uint32_t, PKeyH> weld;
    for (size_t i = 0; i < nv; ++i) {
        PKey k{int64_t(std::llround(mesh.positions[i].x * 100.0)),
               int64_t(std::llround(mesh.positions[i].y * 100.0)),
               int64_t(std::llround(mesh.positions[i].z * 100.0))};
        auto it = weld.find(k);
        if (it != weld.end()) uf_union(uint32_t(i), it->second);
        else weld[k] = uint32_t(i);
    }
    std::unordered_map<uint32_t, std::vector<uint32_t>> groups;
    for (size_t i = 0; i < nv; ++i) groups[uf_find(uint32_t(i))].push_back(uint32_t(i));

    // Precompute adjacency + border flags for bulky islands
    std::vector<std::vector<uint32_t>> adj(nv);
    std::unordered_map<uint64_t, uint32_t> ecnt;
    for (size_t i = 0; i + 2 < mesh.indices.size(); i += 3) {
        uint32_t t[3] = {mesh.indices[i], mesh.indices[i + 1], mesh.indices[i + 2]};
        for (int e = 0; e < 3; ++e) {
            uint32_t a = t[e], b = t[(e + 1) % 3];
            adj[a].push_back(b); adj[b].push_back(a);
            ecnt[(uint64_t(std::min(a, b)) << 32) | std::max(a, b)]++;
        }
    }
    std::vector<uint8_t> border(nv, 0);
    for (const auto& [ek, c] : ecnt) {
        if (c == 1) { border[ek >> 32] = 1; border[ek & 0xFFFFFFFFu] = 1; }
    }

    std::mt19937 rng(seed ? seed : 1337u);
    auto uni = [&](float a, float b) { return std::uniform_real_distribution<float>(a, b)(rng); };
    auto sgn = [&]() { return (rng() & 1) ? 1.0f : -1.0f; };

    for (const auto& [root, isl] : groups) {
        if (isl.size() < 6) continue;
        Vec3f c{0, 0, 0};
        for (uint32_t vi : isl) c = v3_add(c, mesh.positions[vi]);
        c = v3_mul(c, 1.0f / float(isl.size()));

        // 3x3 covariance + power iteration PCA (e1, e2, e3)
        float cov[3][3] = {};
        for (uint32_t vi : isl) {
            Vec3f d = v3_sub(mesh.positions[vi], c);
            float dv[3] = {d.x, d.y, d.z};
            for (int r = 0; r < 3; ++r) for (int col = 0; col < 3; ++col) cov[r][col] += dv[r] * dv[col];
        }
        auto mul_cov = [&](Vec3f v) -> Vec3f {
            return {cov[0][0]*v.x + cov[0][1]*v.y + cov[0][2]*v.z,
                    cov[1][0]*v.x + cov[1][1]*v.y + cov[1][2]*v.z,
                    cov[2][0]*v.x + cov[2][1]*v.y + cov[2][2]*v.z};
        };
        Vec3f e1 = v3_norm({1.0f, 0.7f, 0.3f});
        for (int it = 0; it < 40; ++it) e1 = v3_norm(mul_cov(e1), e1);
        Vec3f e2 = v3_norm({0.3f, 1.0f, -0.5f});
        for (int it = 0; it < 40; ++it) {
            e2 = v3_sub(e2, v3_mul(e1, v3_dot(e2, e1)));
            e2 = v3_norm(mul_cov(e2), e2);
        }
        e2 = v3_norm(v3_sub(e2, v3_mul(e1, v3_dot(e2, e1))), {0, 1, 0});
        Vec3f e3 = v3_norm(v3_cross(e1, e2), {0, 0, 1});

        std::vector<float> t1(isl.size()), t2(isl.size()), t3(isl.size());
        float mn1 = 1e30f, mx1 = -1e30f, mn2 = 1e30f, mx2 = -1e30f, mn3 = 1e30f, mx3 = -1e30f;
        for (size_t k = 0; k < isl.size(); ++k) {
            Vec3f d = v3_sub(mesh.positions[isl[k]], c);
            t1[k] = v3_dot(d, e1); t2[k] = v3_dot(d, e2); t3[k] = v3_dot(d, e3);
            mn1 = std::min(mn1, t1[k]); mx1 = std::max(mx1, t1[k]);
            mn2 = std::min(mn2, t2[k]); mx2 = std::max(mx2, t2[k]);
            mn3 = std::min(mn3, t3[k]); mx3 = std::max(mx3, t3[k]);
        }
        float L1 = mx1 - mn1, Wd = mx2 - mn2, Th = mx3 - mn3;
        if (L1 < 1e-3f) continue;

        if (Th < 0.30f * Wd || Th < 0.06f * L1) {
            // Flat blade / leaf / frond: cupped cross-section + arch + twist + edge ripple
            float up = (std::fabs(e1.z) > 0.3f) ? e1.z : v3_dot(v3_norm({c.x, c.y, 0.001f}), e1);
            float sg = (up >= 0.0f) ? 1.0f : -1.0f;
            float tmin = (sg > 0.0f) ? mn1 : -mx1;
            float tmax = (sg > 0.0f) ? mx1 : -mn1;
            float wmid = 0.5f * (mx2 + mn2), hw = std::max(Wd * 0.5f, 1e-3f);
            float cup = uni(0.22f, 0.34f) * sgn();
            float arch = uni(0.06f, 0.14f) * sgn();
            float tw = uni(18.0f, 40.0f) * (3.14159265f / 180.0f) * sgn();
            float rf = uni(2.5f, 4.0f), ph = uni(0.0f, 6.283185f);
            for (size_t k = 0; k < isl.size(); ++k) {
                float s = (sg * t1[k] - tmin) / std::max(tmax - tmin, 1e-3f);
                float uu = (t2[k] - wmid) / hw;
                float off = cup * Wd * std::min(uu * uu, 1.0f) * std::min(s * 4.0f, 1.0f)
                          + arch * L1 * s * s
                          + 0.07f * Wd * std::pow(std::fabs(uu), 1.5f) * std::sin(6.283185f * rf * s + ph) * s;
                float w2 = t2[k] - wmid, n3 = t3[k] + off;
                float th = tw * s, cth = std::cos(th), sth = std::sin(th);
                float w2r = w2 * cth - n3 * sth, n3r = w2 * sth + n3 * cth;
                mesh.positions[isl[k]] = v3_add(c, v3_add(v3_mul(e1, t1[k]),
                                                v3_add(v3_mul(e2, w2r + wmid), v3_mul(e3, n3r))));
            }
        } else {
            // Bulky coral / anemone / bush: 4-iteration welded Taubin smoothing + crossed-card bend fallback
            std::vector<Vec3f> orig_p(isl.size());
            for (size_t k = 0; k < isl.size(); ++k) orig_p[k] = mesh.positions[isl[k]];
            std::unordered_set<uint32_t> S(isl.begin(), isl.end());
            for (int it = 0; it < 4; ++it) {
                for (float lam : {0.50f, -0.53f}) {
                    std::vector<std::pair<uint32_t, Vec3f>> upd;
                    upd.reserve(isl.size());
                    for (uint32_t vi : isl) {
                        if (border[vi] || adj[vi].empty()) continue;
                        Vec3f m{0, 0, 0}; int cnt = 0;
                        for (uint32_t nb : adj[vi]) { if (S.count(nb)) { m = v3_add(m, mesh.positions[nb]); ++cnt; } }
                        if (cnt > 0) {
                            m = v3_mul(m, 1.0f / float(cnt));
                            upd.push_back({vi, v3_add(mesh.positions[vi], v3_mul(v3_sub(m, mesh.positions[vi]), lam))});
                        }
                    }
                    for (const auto& [vi, np] : upd) mesh.positions[vi] = np;
                }
            }
            float mv = 0.0f;
            for (size_t k = 0; k < isl.size(); ++k) {
                Vec3f d = v3_sub(mesh.positions[isl[k]], orig_p[k]);
                mv = std::max(mv, std::sqrt(v3_dot(d, d)));
            }
            if (mv < 0.005f * std::max(L1, 1e-3f)) {
                // Crossed flat cards cluster: organic twist + arch + subtle ripple
                float z0 = 1e30f, z1 = -1e30f;
                for (uint32_t vi : isl) { z0 = std::min(z0, mesh.positions[vi].z); z1 = std::max(z1, mesh.positions[vi].z); }
                float Hh = std::max(z1 - z0, 1e-3f);
                float tw = uni(25.0f, 45.0f) * (3.14159265f / 180.0f) * sgn();
                float ba = uni(0.0f, 6.283185f), arch = uni(0.08f, 0.16f), ph = uni(0.0f, 6.283185f);
                for (uint32_t vi : isl) {
                    Vec3f& p = mesh.positions[vi];
                    float s_ = (Hh < 0.25f * L1)
                        ? (std::hypot(p.x - c.x, p.y - c.y) / std::max(L1 * 0.5f, 1e-3f))
                        : ((p.z - z0) / Hh);
                    s_ = std::clamp(s_, 0.0f, 1.0f);
                    float th = tw * s_, dx = p.x - c.x, dy = p.y - c.y;
                    float nx_ = c.x + dx * std::cos(th) - dy * std::sin(th);
                    float ny_ = c.y + dx * std::sin(th) + dy * std::cos(th);
                    float rip = 0.030f * L1 * std::sin(6.283185f * 3.0f * s_ + ph) * s_;
                    p = {nx_ + std::cos(ba) * arch * L1 * s_ * s_, ny_ + std::sin(ba) * arch * L1 * s_ * s_, p.z + rip};
                }
            }
        }
    }
    mesh.normals = compute_lh_normals(mesh.positions, mesh.indices);
    mesh.tangents = compute_tangents(mesh.positions, mesh.normals, mesh.uv0, mesh.indices);
}

// ---------------------------------------------------------------------------
// Recipe: PMD Static Mesh & Precision-Turned Smooth Cylinder (bangstick)
// ---------------------------------------------------------------------------
inline SrMeshData build_pmd_static_mesh(const VirtualFS& vfs,
                                        const std::string& pmd_relpath,
                                        float world_scale,
                                        const std::vector<std::string>& static_materials,
                                        bool smooth_cylinder = false,
                                        bool complex_collision = true,
                                        bool rotate_z_neg90 = false,
                                        bool subdivide_smooth = false) {
    auto bytes = vfs.read_bytes(pmd_relpath);
    auto m = parse_pmd(bytes);

    SrMeshData out;
    out.flags = complex_collision ? 4u : 0u;

    uint32_t base_frame = 0;
    if (!m.anims.empty() && !m.anims[0].frame_index.empty()) {
        base_frame = std::min<uint32_t>(m.anims[0].frame_index[0], m.num_frames - 1);
    }

    for (uint32_t pi = 0; pi < m.parts.size(); ++pi) {
        const auto& part = m.parts[pi];
        if (part.verts == 0 || part.tris == 0) continue;
        uint32_t vbase = static_cast<uint32_t>(out.positions.size());
        uint32_t first_idx = static_cast<uint32_t>(out.indices.size());

        for (uint32_t vi = 0; vi < part.verts; ++vi) {
            Vec3f p = prism_to_ue(part.frame_pos[base_frame][vi], world_scale);
            if (rotate_z_neg90) {
                // Proper -90 deg Yaw around +Z (det = +1, preserves winding):
                // aligns SM_Manta / SM_Ray / SM_Ray2 / SM_Turtle nose along +X (matching cand75)
                p = {p.y, -p.x, p.z};
            }
            out.positions.push_back(p);
            out.uv0.push_back(part.uv[vi]);
        }
        for (uint32_t ti = 0; ti < part.tris; ++ti) {
            uint32_t i0 = part.indices[ti * 3 + 0];
            uint32_t i1 = part.indices[ti * 3 + 1];
            uint32_t i2 = part.indices[ti * 3 + 2];
            if (i0 < part.verts && i1 < part.verts && i2 < part.verts) {
                // UNREVERSED (i0, i1, i2) -> exact UE5 front-face CW under (x, z, y) reflection!
                out.indices.push_back(vbase + i0);
                out.indices.push_back(vbase + i1);
                out.indices.push_back(vbase + i2);
            }
        }

        uint32_t added_idx = static_cast<uint32_t>(out.indices.size()) - first_idx;
        if (added_idx >= 3) {
            // [17]/[18] Authoritative 2001 world.scr `model_skins:` part->slot mapping for multi-mat PMDs
            // (fixes SM_SubPlatform cone02 opaque metal protrusion AND SM_Treasure swapped part1/part3!)
            std::string pmd_lo = to_lower_ascii(pmd_relpath);
            std::string part_lo = to_lower_ascii(part.name);
            uint32_t slot = match_material_slot(part.name, static_materials, pi);
            if (!static_materials.empty()) {
                uint32_t nslots = static_cast<uint32_t>(static_materials.size());
                if (pmd_lo.find("sub_platform") != std::string::npos && nslots >= 2) {
                    // parts: [cone03, cone02, cone01, Torus01, cone] -> [0, 0, 0, 1, 0]
                    // (slot 0 = M_VolLightBeam volumetric cone, slot 1 = T_sub_platform metal housing!)
                    if (part_lo.find("cone") != std::string::npos)       slot = 0;
                    else if (part_lo.find("torus") != std::string::npos) slot = 1;
                    else                                                 slot = (pi == 3) ? 1u : 0u;
                } else if (pmd_lo.find("treasure") != std::string::npos && nslots >= 3) {
                    // cuba_caves/world.scr model_skins: [0, 2, 2, 1]
                    static const uint32_t kTreasMap[4] = {0, 2, 2, 1};
                    slot = (pi < 4) ? kTreasMap[pi] : (pi % nslots);
                } else if (pmd_lo.find("mini_sub") != std::string::npos && nslots >= 2) {
                    slot = std::min(pi, nslots - 1);
                } else if (pmd_lo.find("deathdiver") != std::string::npos && nslots >= 3) {
                    slot = std::min(pi, nslots - 1);
                }
            }
            out.sections.push_back({slot, first_idx, added_idx / 3,
                                    vbase, static_cast<uint32_t>(out.positions.size() - 1)});
        }
    }

    if (smooth_cylinder && !out.positions.empty()) {
        Vec3f bmin{1e30f, 1e30f, 1e30f}, bmax{-1e30f, -1e30f, -1e30f};
        for (const auto& p : out.positions) {
            bmin.x = std::min(bmin.x, p.x); bmin.y = std::min(bmin.y, p.y); bmin.z = std::min(bmin.z, p.z);
            bmax.x = std::max(bmax.x, p.x); bmax.y = std::max(bmax.y, p.y); bmax.z = std::max(bmax.z, p.z);
        }
        float ex = bmax.x - bmin.x, ey = bmax.y - bmin.y, ez = bmax.z - bmin.z;
        int axis = (ey >= ex && ey >= ez) ? 1 : ((ex >= ez) ? 0 : 2);
        auto get_ax = [&](const Vec3f& p, int a) -> float { return a == 0 ? p.x : (a == 1 ? p.y : p.z); };
        auto set_ax = [&](Vec3f& p, int a, float v) { if (a == 0) p.x = v; else if (a == 1) p.y = v; else p.z = v; };
        int u_ax = (axis + 1) % 3, v_ax = (axis + 2) % 3;
        float cu = 0.5f * (get_ax(bmin, u_ax) + get_ax(bmax, u_ax));
        float cv = 0.5f * (get_ax(bmin, v_ax) + get_ax(bmax, v_ax));

        constexpr int SLICES = 32;
        float amin = get_ax(bmin, axis), alen = std::max(1e-3f, get_ax(bmax, axis) - amin);
        std::vector<std::vector<float>> slice_r(SLICES);
        for (const auto& p : out.positions) {
            int s = std::clamp(static_cast<int>((get_ax(p, axis) - amin) / alen * SLICES), 0, SLICES - 1);
            float du = get_ax(p, u_ax) - cu, dv = get_ax(p, v_ax) - cv;
            slice_r[s].push_back(std::sqrt(du * du + dv * dv));
        }
        std::vector<float> med_r(SLICES, 0.0f);
        for (int s = 0; s < SLICES; ++s) {
            if (!slice_r[s].empty()) {
                std::sort(slice_r[s].begin(), slice_r[s].end());
                med_r[s] = slice_r[s][slice_r[s].size() / 2];
            }
        }
        for (auto& p : out.positions) {
            int s = std::clamp(static_cast<int>((get_ax(p, axis) - amin) / alen * SLICES), 0, SLICES - 1);
            float du = get_ax(p, u_ax) - cu, dv = get_ax(p, v_ax) - cv;
            float r = std::sqrt(du * du + dv * dv);
            float mr = med_r[s];
            if (mr > 1e-3f && r > mr * 1.18f) {
                float k = (mr * 1.05f) / r;
                set_ax(p, u_ax, cu + du * k);
                set_ax(p, v_ax, cv + dv * k);
            }
        }
    }

    if (subdivide_smooth && !out.positions.empty()) {
        subdivide_mesh_midpoint(out, 2);
    }

    if (out.positions.empty()) return out;
    out.normals = compute_lh_normals(out.positions, out.indices);
    out.tangents = compute_tangents(out.positions, out.normals, out.uv0, out.indices);
    return out;
}

// ---------------------------------------------------------------------------
// Recipe: PMD Skeletal Mesh (16-bone Shark Rig OR Root-1 Morph Mesh) -> SrSkelData
// ---------------------------------------------------------------------------
inline SrSkelData build_pmd_skeletal_mesh(const VirtualFS& vfs,
                                          const std::string& pmd_relpath,
                                          const std::string& recipe,
                                          const std::vector<std::string>& material_slots,
                                          float world_scale = 1.0f) {
    auto bytes = vfs.read_bytes(pmd_relpath);
    auto m = parse_pmd(bytes);

    SrSkelData out;
    bool is_shark_rig = (recipe == "pmd_shark_rig16");

    uint32_t base_frame = 0;
    const PmdAnim* primary_anim = nullptr;
    for (const char* pref : {"s", "default", "atack"}) {
        for (const auto& a : m.anims) {
            if (a.name == pref && a.num_frames > 0) { primary_anim = &a; break; }
        }
        if (primary_anim) break;
    }
    if (!primary_anim && !m.anims.empty()) primary_anim = &m.anims[0];
    if (primary_anim && !primary_anim->frame_index.empty()) {
        base_frame = std::min<uint32_t>(primary_anim->frame_index[0], m.num_frames - 1);
    }

    struct VertRef { uint32_t part; uint32_t local_v; };
    std::vector<VertRef> vrefs;

    auto find_slot_opt = [&](const char* kw) -> int32_t {
        for (uint32_t i = 0; i < material_slots.size(); ++i) {
            if (to_lower_ascii(material_slots[i]).find(kw) != std::string::npos) return int32_t(i);
        }
        return -1;
    };
    auto find_slot = [&](const char* kw, uint32_t def) -> uint32_t {
        int32_t r = find_slot_opt(kw);
        if (r >= 0) return uint32_t(r);
        return material_slots.empty() ? def : (def % static_cast<uint32_t>(material_slots.size()));
    };
    uint32_t slot_body  = find_slot("main0", find_slot("body", 0));
    uint32_t slot_head  = find_slot("head", slot_body);
    uint32_t slot_teeth = find_slot("teeth", slot_body);
    int32_t slot_mouth_opt = find_slot_opt("mouth");
    int32_t slot_gum_opt   = find_slot_opt("gum");
    int32_t slot_eye_opt   = find_slot_opt("eyer");
    if (slot_eye_opt < 0) slot_eye_opt = find_slot_opt("eye");

    // Pre-find attack animation mid-frame so we can subdivide BOTH base_pos and atk_pos coherently!
    uint32_t atk_mid_frame = base_frame;
    bool has_atk_frame = false;
    if (is_shark_rig) {
        const PmdAnim* atk = nullptr;
        for (const auto& a : m.anims) {
            if ((a.name == "s~a" || a.name == "a" || a.name.find("~a") != std::string::npos) && a.num_frames > 0) {
                atk = &a; break;
            }
        }
        if (atk && !atk->frame_index.empty()) {
            atk_mid_frame = std::min<uint32_t>(atk->frame_index[atk->frame_index.size() / 2], m.num_frames - 1);
            has_atk_frame = true;
        }
    }
    std::vector<Vec3f> atk_positions;
    struct PmdTeethSample { Vec3f base; Vec3f atk; };
    std::vector<PmdTeethSample> pmd_teeth;

    for (uint32_t pi = 0; pi < m.parts.size(); ++pi) {
        const auto& part = m.parts[pi];
        if (part.verts == 0 || part.tris == 0) continue;
        // S1a + v1.0.6: Capture each species' exact 2001 PMD `teeth` vertices (base & atk poses)
        // BEFORE skipping legacy flat tooth cards so procedural gums/teeth/mouth-bag anchor 1:1
        // to every species' true jaw anatomy (White, Bull, Hammer, Lemon, Mako, Mega, Tiger, Blue, Wtip)!
        if (is_shark_rig && to_lower_ascii(part.name).find("teeth") != std::string::npos) {
            pmd_teeth.reserve(pmd_teeth.size() + part.verts);
            for (uint32_t vi = 0; vi < part.verts; ++vi) {
                Vec3f bp = prism_to_ue(part.frame_pos[base_frame][vi], world_scale);
                Vec3f ap = has_atk_frame ? prism_to_ue(part.frame_pos[atk_mid_frame][vi], world_scale) : bp;
                pmd_teeth.push_back({bp, ap});
            }
            continue;
        }
        uint32_t vbase = static_cast<uint32_t>(out.positions.size());
        uint32_t first_idx = static_cast<uint32_t>(out.indices.size());

        for (uint32_t vi = 0; vi < part.verts; ++vi) {
            out.positions.push_back(prism_to_ue(part.frame_pos[base_frame][vi], world_scale));
            if (is_shark_rig) {
                atk_positions.push_back(prism_to_ue(part.frame_pos[atk_mid_frame][vi], world_scale));
            }
            out.uv0.push_back(part.uv[vi]);
            vrefs.push_back({pi, vi});
        }
        for (uint32_t ti = 0; ti < part.tris; ++ti) {
            uint32_t i0 = part.indices[ti * 3 + 0];
            uint32_t i1 = part.indices[ti * 3 + 1];
            uint32_t i2 = part.indices[ti * 3 + 2];
            if (i0 < part.verts && i1 < part.verts && i2 < part.verts) {
                // UNREVERSED (i0, i1, i2) -> exact UE5 front-face CW under (x, z, y) reflection!
                out.indices.push_back(vbase + i0);
                out.indices.push_back(vbase + i1);
                out.indices.push_back(vbase + i2);
            }
        }
        uint32_t added_idx = static_cast<uint32_t>(out.indices.size()) - first_idx;
        if (added_idx >= 3) {
            uint32_t mat_idx = 0;
            if (is_shark_rig) {
                std::string pn = to_lower_ascii(part.name);
                if (pn.find("teeth") != std::string::npos) mat_idx = slot_teeth;
                else if (pn == "5" || pn.find("head") != std::string::npos) mat_idx = slot_head;
                else mat_idx = slot_body;
            } else {
                mat_idx = match_material_slot(part.name, material_slots, pi);
            }
            out.sections.push_back({mat_idx, first_idx, added_idx / 3, vbase, part.verts});
        }
    }

    if (out.positions.empty()) return out;

    if (is_shark_rig) {
        // 1. 2-pass midpoint subdivision + welded Taubin smoothing (850 -> ~14k smooth verts, zero shrinkage!)
        // Subdivide BOTH base positions and attack-frame positions coherently so JawOpen stays silky-smooth!
        for (int pass = 0; pass < 2; ++pass) {
            std::vector<Vec3f> new_pos = out.positions;
            std::vector<Vec3f> new_atk = atk_positions;
            std::vector<Vec2f> new_uv = out.uv0;
            std::vector<uint32_t> new_idx;
            std::vector<SrSkelSection> new_secs;
            new_idx.reserve(out.indices.size() * 4);

            std::unordered_map<uint64_t, uint32_t> mid_cache;
            auto get_mid = [&](uint32_t a, uint32_t b) -> uint32_t {
                uint64_t k = (uint64_t(std::min(a, b)) << 32) | std::max(a, b);
                auto it = mid_cache.find(k);
                if (it != mid_cache.end()) return it->second;
                uint32_t id = static_cast<uint32_t>(new_pos.size());
                new_pos.push_back(v3_mul(v3_add(new_pos[a], new_pos[b]), 0.5f));
                new_atk.push_back(v3_mul(v3_add(new_atk[a], new_atk[b]), 0.5f));
                new_uv.push_back({0.5f * (new_uv[a].x + new_uv[b].x), 0.5f * (new_uv[a].y + new_uv[b].y)});
                mid_cache[k] = id;
                return id;
            };

            for (const auto& sec : out.sections) {
                uint32_t first_idx = static_cast<uint32_t>(new_idx.size());
                uint32_t min_v = UINT32_MAX, max_v = 0;
                uint32_t end_i = std::min<uint32_t>(sec.first_index + sec.num_triangles * 3,
                                                    static_cast<uint32_t>(out.indices.size()));
                for (uint32_t i = sec.first_index; i + 2 < end_i; i += 3) {
                    uint32_t v0 = out.indices[i], v1 = out.indices[i + 1], v2 = out.indices[i + 2];
                    uint32_t m01 = get_mid(v0, v1), m12 = get_mid(v1, v2), m20 = get_mid(v2, v0);
                    uint32_t tris[12] = {v0, m01, m20,  m01, v1, m12,  m20, m12, v2,  m01, m12, m20};
                    for (uint32_t vi : tris) {
                        min_v = std::min(min_v, vi);
                        max_v = std::max(max_v, vi);
                        new_idx.push_back(vi);
                    }
                }
                uint32_t added = static_cast<uint32_t>(new_idx.size()) - first_idx;
                if (added >= 3) {
                    new_secs.push_back({sec.material_index, first_idx, added / 3, min_v, max_v - min_v + 1});
                }
            }
            taubin_smooth_positions(new_pos, new_idx, 2, 0.45f, -0.48f, true);
            if (has_atk_frame) {
                taubin_smooth_positions(new_atk, new_idx, 2, 0.45f, -0.48f, true);
            }
            out.positions = std::move(new_pos);
            atk_positions = std::move(new_atk);
            out.uv0 = std::move(new_uv);
            out.indices = std::move(new_idx);
            out.sections = std::move(new_secs);
        }

        // Compute subdivided shark bounding box & longitudinal axis
        Vec3f bmin{1e30f, 1e30f, 1e30f}, bmax{-1e30f, -1e30f, -1e30f};
        for (const auto& p : out.positions) {
            bmin.x = std::min(bmin.x, p.x); bmin.y = std::min(bmin.y, p.y); bmin.z = std::min(bmin.z, p.z);
            bmax.x = std::max(bmax.x, p.x); bmax.y = std::max(bmax.y, p.y); bmax.z = std::max(bmax.z, p.z);
        }
        float ex = bmax.x - bmin.x, ey = bmax.y - bmin.y;
        bool along_y = (ey >= ex);
        float lmin = along_y ? bmin.y : bmin.x;
        float lmax = along_y ? bmax.y : bmax.x;
        float llen = std::max(1e-3f, lmax - lmin);
        float w_span = std::max(1e-3f, along_y ? (bmax.x - bmin.x) : (bmax.y - bmin.y));
        float h_span = std::max(1e-3f, bmax.z - bmin.z);
        float cx = 0.5f * (bmin.x + bmax.x);
        float cy = 0.5f * (bmin.y + bmax.y);

        // Helper: map shark-local (t along snout->tail [0..1], lat_cm, z_cm) -> UE Vec3f
        auto to_shark_pos = [&](float t_long, float lat, float z_pos) -> Vec3f {
            float lcoord = lmax - t_long * llen;
            return along_y ? Vec3f{cx + lat, lcoord, z_pos} : Vec3f{lcoord, cy + lat, z_pos};
        };

        // 1b. S1c Shoulder/Gill-Zone Welded Fairing (eliminates blocky 2001 accordion gill protrusions!)
        {
            const size_t nbody = out.positions.size();
            // Compute local shoulder height/width (excluding tall dorsal & wide pectoral fins)
            float sh_zmin = 1e30f, sh_zmax = -1e30f, sh_latmax = 0.0f;
            for (size_t i = 0; i < nbody; ++i) {
                const auto& p = out.positions[i];
                float t = std::clamp((lmax - (along_y ? p.y : p.x)) / llen, 0.0f, 1.0f);
                if (t >= 0.16f && t <= 0.28f) {
                    sh_zmin = std::min(sh_zmin, p.z);
                    sh_zmax = std::max(sh_zmax, p.z);
                    sh_latmax = std::max(sh_latmax, std::fabs(along_y ? (p.x - cx) : (p.y - cy)));
                }
            }
            float sh_h = std::max(1.0f, sh_zmax - sh_zmin);
            // Build welded adjacency for shoulder fairing
            struct WKey { int64_t x, y, z; bool operator==(const WKey& o) const { return x==o.x && y==o.y && z==o.z; } };
            struct WHash { size_t operator()(const WKey& k) const { return (size_t(k.x)*73856093ULL) ^ (size_t(k.y)*19349663ULL) ^ (size_t(k.z)*83492791ULL); } };
            std::unordered_map<WKey, uint32_t, WHash> wmap;
            std::vector<uint32_t> v2w(nbody);
            std::vector<Vec3f> wpos, watk;
            std::vector<float> w_gill;
            for (size_t i = 0; i < nbody; ++i) {
                const auto& p = out.positions[i];
                WKey k{int64_t(std::llround(p.x * 100.0)), int64_t(std::llround(p.y * 100.0)), int64_t(std::llround(p.z * 100.0))};
                auto it = wmap.find(k);
                if (it != wmap.end()) { v2w[i] = it->second; continue; }
                uint32_t wid = uint32_t(wpos.size());
                wmap[k] = wid; v2w[i] = wid;
                wpos.push_back(p);
                watk.push_back(i < atk_positions.size() ? atk_positions[i] : p);
                float t = std::clamp((lmax - (along_y ? p.y : p.x)) / llen, 0.0f, 1.0f);
                float lat = std::fabs(along_y ? (p.x - cx) : (p.y - cy));
                float zf = (p.z - sh_zmin) / sh_h;
                float wt = 0.0f;
                if (t > 0.14f && t < 0.33f && zf > 0.12f && zf < 0.85f && lat > sh_latmax * 0.25f) {
                    float bt = std::sin(std::clamp((t - 0.14f) / 0.19f, 0.0f, 1.0f) * 3.14159265f);
                    float bz = std::sin(std::clamp((zf - 0.12f) / 0.73f, 0.0f, 1.0f) * 3.14159265f);
                    wt = bt * bz;
                }
                w_gill.push_back(wt);
            }
            const size_t nw = wpos.size();
            std::vector<std::vector<uint32_t>> adj(nw);
            for (size_t i = 0; i + 2 < out.indices.size(); i += 3) {
                uint32_t a = v2w[out.indices[i]], b = v2w[out.indices[i + 1]], c = v2w[out.indices[i + 2]];
                if (a != b) { adj[a].push_back(b); adj[b].push_back(a); }
                if (b != c) { adj[b].push_back(c); adj[c].push_back(b); }
                if (c != a) { adj[c].push_back(a); adj[a].push_back(c); }
            }
            for (int iter = 0; iter < 5; ++iter) {
                std::vector<Vec3f> np = wpos, na = watk;
                for (size_t w = 0; w < nw; ++w) {
                    if (w_gill[w] <= 1e-3f || adj[w].empty()) continue;
                    Vec3f sp{0,0,0}, sa{0,0,0};
                    for (uint32_t nb : adj[w]) { sp = v3_add(sp, wpos[nb]); sa = v3_add(sa, watk[nb]); }
                    float inv = 1.0f / float(adj[w].size());
                    float lam = 0.48f * w_gill[w];
                    np[w] = v3_add(wpos[w], v3_mul(v3_sub(v3_mul(sp, inv), wpos[w]), lam));
                    na[w] = v3_add(watk[w], v3_mul(v3_sub(v3_mul(sa, inv), watk[w]), lam));
                }
                wpos.swap(np); watk.swap(na);
            }
            for (size_t i = 0; i < nbody; ++i) {
                out.positions[i] = wpos[v2w[i]];
                if (i < atk_positions.size()) atk_positions[i] = watk[v2w[i]];
            }
        }

        // Snapshot subdivided body/head vertex count BEFORE appending procedural interior mouth/gums/teeth/eyes
        const size_t body_vert_count = out.positions.size();

        // Compute LOCAL head-slice cross-section bounds (t in [0.045, 0.185], EXCLUDING dorsal/caudal/pectoral fins!)
        float head_zmin = 1e30f, head_zmax = -1e30f, head_latmax = 0.0f;
        std::vector<uint32_t> upper_head_verts, lower_jaw_verts;
        float jaw_t_min_fb = 1.0f, jaw_t_max_fb = 0.0f, jaw_z_sum_fb = 0.0f;
        int jaw_v_cnt_fb = 0;
        for (size_t i = 0; i < body_vert_count; ++i) {
            const auto& p = out.positions[i];
            float t = std::clamp((lmax - (along_y ? p.y : p.x)) / llen, 0.0f, 1.0f);
            if (t >= 0.045f && t <= 0.185f) {
                head_zmin = std::min(head_zmin, p.z);
                head_zmax = std::max(head_zmax, p.z);
                head_latmax = std::max(head_latmax, std::fabs(along_y ? (p.x - cx) : (p.y - cy)));
                if (has_atk_frame && i < atk_positions.size()) {
                    Vec3f dp = v3_sub(atk_positions[i], p);
                    if (dp.z < -2.0f) {
                        jaw_t_min_fb = std::min(jaw_t_min_fb, t);
                        jaw_t_max_fb = std::max(jaw_t_max_fb, t);
                        jaw_z_sum_fb += p.z;
                        ++jaw_v_cnt_fb;
                    }
                }
            }
        }
        if (head_zmin > head_zmax) { head_zmin = bmin.z; head_zmax = bmax.z; head_latmax = 0.25f * w_span; }
        const float head_h = std::max(5.0f, head_zmax - head_zmin);
        const float head_w = std::max(5.0f, head_latmax);

        // v1.0.6 Universal 9-Species PMD-`teeth`-Anchored Jaw Anatomy & Rigid 1:1 Rim Delta Transfer:
        // Measures exact jaw depth, width, lateral center, vertical lip height, and open-jaw deltas
        // directly from each species' own 2001 PMD `teeth` part (fixes Hammerhead [01], Megalodon [07]/[08],
        // and aligns all 9/9 species flush along upper & lower jaw rims from JawOpen=0..1!).
        struct RimPt {
            float t, lat, z, ang;
            Vec3f dp;
        };
        std::vector<RimPt> up_rim, lo_rim;
        float jaw_t0 = (jaw_v_cnt_fb >= 6) ? std::clamp(jaw_t_min_fb, 0.045f, 0.095f) : 0.060f;
        float jaw_t1 = (jaw_v_cnt_fb >= 6) ? std::clamp(jaw_t_max_fb, jaw_t0 + 0.040f, 0.165f) : 0.140f;
        float jaw_lat_c = 0.0f;
        float jaw_w = std::clamp(head_w * 0.45f, 3.0f, head_w * 0.72f);
        float mouth_z_mid = (jaw_v_cnt_fb >= 6)
            ? std::clamp((jaw_z_sum_fb / float(jaw_v_cnt_fb)) + 0.06f * head_h, head_zmin + 0.14f * head_h, head_zmin + 0.44f * head_h)
            : (head_zmin + 0.26f * head_h);
        float mouth_z_span = std::max(3.0f, 0.14f * head_h);
        bool has_pmd_rims = false;

        if (pmd_teeth.size() >= 12) {
            float t0 = 1e30f, t1 = -1e30f;
            float l0 = 1e30f, l1 = -1e30f;
            float bz0 = 1e30f, bz1 = -1e30f;
            float az0 = 1e30f, az1 = -1e30f;
            for (const auto& s : pmd_teeth) {
                float t = (lmax - (along_y ? s.base.y : s.base.x)) / llen;
                float lat = along_y ? (s.base.x - cx) : (s.base.y - cy);
                t0 = std::min(t0, t); t1 = std::max(t1, t);
                l0 = std::min(l0, lat); l1 = std::max(l1, lat);
                bz0 = std::min(bz0, s.base.z); bz1 = std::max(bz1, s.base.z);
                az0 = std::min(az0, s.atk.z);  az1 = std::max(az1, s.atk.z);
            }
            jaw_t0 = std::clamp(t0, 0.020f, 0.200f);
            jaw_t1 = std::clamp(std::max(t1, jaw_t0 + 0.015f), jaw_t0 + 0.015f, 0.250f);
            jaw_lat_c = 0.5f * (l0 + l1);
            jaw_w = std::max(2.5f, 0.5f * (l1 - l0));
            mouth_z_span = std::max(2.5f, bz1 - bz0);
            float az_mid = 0.5f * (az0 + az1);
            float bz_mid = 0.5f * (bz0 + bz1);
            bool split_by_atk = has_atk_frame && ((az1 - az0) > 2.0f);

            float t_span = std::max(jaw_t1 - jaw_t0, 1e-4f);
            for (const auto& s : pmd_teeth) {
                float t = (lmax - (along_y ? s.base.y : s.base.x)) / llen;
                float lat = along_y ? (s.base.x - cx) : (s.base.y - cy);
                float u_lat = (lat - jaw_lat_c) / std::max(jaw_w, 1.0f);
                float u_fwd = std::max(0.02f, (jaw_t1 - t) / t_span);
                float ang = std::atan2(u_lat, u_fwd);
                Vec3f dp = v3_sub(s.atk, s.base);
                RimPt rp{t, lat, s.base.z, ang, dp};
                bool is_up = split_by_atk ? (s.atk.z >= az_mid) : (s.base.z >= bz_mid);
                if (is_up) up_rim.push_back(rp);
                else       lo_rim.push_back(rp);
            }
            if (up_rim.size() >= 4 && lo_rim.size() >= 4) {
                float up_z_sum = 0.0f, lo_z_sum = 0.0f;
                for (const auto& r : up_rim) up_z_sum += r.z;
                for (const auto& r : lo_rim) lo_z_sum += r.z;
                mouth_z_mid = 0.5f * (up_z_sum / float(up_rim.size()) + lo_z_sum / float(lo_rim.size()));
                has_pmd_rims = true;
            }
        }

        // Populate body head-vert pools (used for eye delta & fallback when PMD has no teeth part)
        for (size_t i = 0; i < body_vert_count; ++i) {
            const auto& p = out.positions[i];
            float t = std::clamp((lmax - (along_y ? p.y : p.x)) / llen, 0.0f, 1.0f);
            if (t >= std::max(0.02f, jaw_t0 - 0.02f) && t <= std::min(0.24f, jaw_t1 + 0.04f)) {
                if (p.z >= mouth_z_mid) upper_head_verts.push_back(uint32_t(i));
                else                    lower_jaw_verts.push_back(uint32_t(i));
            }
        }

        auto sample_body_jaw_delta = [&](const Vec3f& pt, bool use_lower) -> Vec3f {
            if (!has_atk_frame) return {0.0f, 0.0f, 0.0f};
            const auto& pool = (use_lower && !lower_jaw_verts.empty()) ? lower_jaw_verts
                             : (!upper_head_verts.empty() ? upper_head_verts : lower_jaw_verts);
            if (pool.empty()) return {0.0f, 0.0f, 0.0f};
            Vec3f acc{0, 0, 0};
            float wsum = 0.0f;
            float r2_scale = std::max(25.0f, (0.18f * head_h) * (0.18f * head_h));
            for (uint32_t vi : pool) {
                Vec3f d = v3_sub(out.positions[vi], pt);
                float d2 = v3_dot(d, d);
                float w = 1.0f / (d2 + r2_scale);
                w *= w;
                acc = v3_add(acc, v3_mul(v3_sub(atk_positions[vi], out.positions[vi]), w));
                wsum += w;
            }
            return (wsum > 1e-9f) ? v3_mul(acc, 1.0f / wsum) : Vec3f{0.0f, 0.0f, 0.0f};
        };

        // Exact angular Gaussian sampler over real PMD upper/lower teeth rims (ZERO cheek dilution,
        // 100% locked inside real closed-mouth envelope & 100% rigid jaw travel at JawOpen=1.0!)
        struct EvalRim {
            float t;
            float lat;
            float z_root;
            Vec3f pos;
            Vec3f dp;
        };
        auto eval_jaw_rim = [&](bool is_lower, float ang) -> EvalRim {
            if (!has_pmd_rims) {
                float t_pos = jaw_t0 + 0.008f + (1.0f - std::cos(ang)) * (jaw_t1 - jaw_t0) * 0.86f;
                float lat_c = jaw_lat_c + std::sin(ang) * jaw_w * (is_lower ? 0.84f : 0.92f);
                float z_r = mouth_z_mid + (is_lower ? (-0.38f * mouth_z_span) : (0.38f * mouth_z_span));
                Vec3f bp = to_shark_pos(t_pos, lat_c, z_r);
                return {t_pos, lat_c, z_r, bp, sample_body_jaw_delta(bp, is_lower)};
            }
            const auto& rim = is_lower ? lo_rim : up_rim;
            constexpr float inv_2sig2 = 1.0f / (2.0f * 0.34f * 0.34f);
            float wsum = 0.0f, acc_t = 0.0f, acc_lat = 0.0f, acc_z = 0.0f;
            Vec3f acc_dp{0, 0, 0};
            for (const auto& rp : rim) {
                float d = rp.ang - ang;
                float w = std::exp(-d * d * inv_2sig2) + 1e-5f;
                acc_t   += rp.t * w;
                acc_lat += rp.lat * w;
                acc_z   += rp.z * w;
                acc_dp   = v3_add(acc_dp, v3_mul(rp.dp, w));
                wsum    += w;
            }
            float wt = acc_t / wsum;
            float wlat = acc_lat / wsum;
            float wz_mean = acc_z / wsum;
            Vec3f wdp = v3_mul(acc_dp, 1.0f / wsum);

            // Second pass: bias Z toward the gum-root side (upper half of upper teeth, lower half of lower teeth)
            float zsum = 0.0f, zwsum = 0.0f;
            for (const auto& rp : rim) {
                float d = rp.ang - ang;
                float w = std::exp(-d * d * inv_2sig2) + 1e-5f;
                bool is_root_side = is_lower ? (rp.z <= wz_mean) : (rp.z >= wz_mean);
                float gw = w * (is_root_side ? 2.2f : 0.35f);
                zsum += rp.z * gw;
                zwsum += gw;
            }
            float z_root = zsum / std::max(zwsum, 1e-6f);

            // Gentle inward lip tuck (5% width, 4% depth) so procedural gum tube NEVER pokes out of skin!
            float t_tucked = wt + 0.04f * (jaw_t1 - jaw_t0);
            float lat_tucked = jaw_lat_c + (wlat - jaw_lat_c) * (is_lower ? 0.92f : 0.95f);
            Vec3f bp = to_shark_pos(t_tucked, lat_tucked, z_root);
            return {t_tucked, lat_tucked, z_root, bp, wdp};
        };

        // 2. Procedural interior Mouth Bag, Upper/Lower Gums, 3D Serrated Teeth Rows & Flush Socketed Eyes
        auto add_proc_section = [&](uint32_t mat_idx,
                                    const std::vector<Vec3f>& p_verts,
                                    const std::vector<Vec3f>& p_atk,
                                    const std::vector<Vec2f>& p_uvs,
                                    const std::vector<uint32_t>& p_tris) {
            if (p_verts.empty() || p_tris.size() < 3) return;
            uint32_t vbase = static_cast<uint32_t>(out.positions.size());
            uint32_t first_idx = static_cast<uint32_t>(out.indices.size());
            for (size_t i = 0; i < p_verts.size(); ++i) {
                out.positions.push_back(p_verts[i]);
                atk_positions.push_back(p_atk[i]);
                out.uv0.push_back(p_uvs[i]);
            }
            for (uint32_t ti : p_tris) out.indices.push_back(vbase + ti);
            out.sections.push_back({mat_idx, first_idx, static_cast<uint32_t>(p_tris.size() / 3),
                                    vbase, static_cast<uint32_t>(p_verts.size())});
        };

        // 2a. Recessed concave Mouth Bag (M_MouthBag) — seamlessly sealed behind upper/lower rims!
        if (slot_mouth_opt >= 0) {
            std::vector<Vec3f> vp, va; std::vector<Vec2f> vu; std::vector<uint32_t> vi;
            constexpr int NR = 10, NC = 16;
            const float t_throat = std::min(jaw_t1 + std::max(0.025f, 0.55f * (jaw_t1 - jaw_t0)), 0.24f);
            for (int r = 0; r <= NR; ++r) {
                float vr = float(r) / float(NR);
                float taper = 1.0f - 0.65f * vr * vr;
                for (int c = 0; c <= NC; ++c) {
                    float phi = float(c) / float(NC) * 6.2831853f;
                    float ca = std::cos(phi);
                    float sa = std::sin(phi);
                    float arch_ang = ca * 1.42f;
                    EvalRim eu = eval_jaw_rim(false, arch_ang);
                    EvalRim el = eval_jaw_rim(true,  arch_ang);

                    float up_blend = 0.5f + 0.5f * sa;
                    float t_front = std::max(eu.t, el.t) + 0.006f;
                    float lat_front = jaw_lat_c + ((eu.lat * up_blend + el.lat * (1.0f - up_blend)) - jaw_lat_c) * 0.88f;
                    float z_front = el.z_root + (eu.z_root - el.z_root) * (0.5f + 0.46f * sa);

                    float t_pos = t_front + (t_throat - t_front) * vr;
                    float lat_pos = jaw_lat_c + (lat_front - jaw_lat_c) * taper;
                    float z_back = mouth_z_mid + sa * 0.22f * mouth_z_span;
                    float z_pos = z_front * (1.0f - vr) + z_back * vr;

                    Vec3f bp = to_shark_pos(t_pos, lat_pos, z_pos);
                    Vec3f dp_front = v3_add(v3_mul(eu.dp, up_blend), v3_mul(el.dp, 1.0f - up_blend));
                    Vec3f dp_back  = v3_mul(v3_add(eu.dp, el.dp), 0.18f);
                    Vec3f dp = v3_add(v3_mul(dp_front, 1.0f - vr), v3_mul(dp_back, vr));
                    vp.push_back(bp); va.push_back(v3_add(bp, dp)); vu.push_back({float(c) / NC, vr});
                }
            }
            for (int r = 0; r < NR; ++r) {
                for (int c = 0; c < NC; ++c) {
                    uint32_t a = r * (NC + 1) + c, b = a + 1, d = a + (NC + 1), e = d + 1;
                    vi.push_back(a); vi.push_back(b); vi.push_back(e);
                    vi.push_back(a); vi.push_back(e); vi.push_back(d);
                }
            }
            add_proc_section(uint32_t(slot_mouth_opt), vp, va, vu, vi);
        }

        // 2b. Single Continuous Upper & Lower Gum Arches (M_Gum) — locked 1:1 to PMD jaw rim!
        if (slot_gum_opt >= 0) {
            std::vector<Vec3f> vp, va; std::vector<Vec2f> vu; std::vector<uint32_t> vi;
            auto add_gum_arch = [&](bool is_lower) {
                uint32_t base_v = uint32_t(vp.size());
                constexpr int NA = 18, NT = 6;
                float tube_r = std::clamp(mouth_z_span * 0.14f, 0.45f, 0.030f * head_h);
                for (int a = 0; a <= NA; ++a) {
                    float u = float(a) / float(NA);
                    float ang = (u - 0.5f) * 2.84f;
                    EvalRim er = eval_jaw_rim(is_lower, ang);
                    float corner_fade = 0.60f + 0.40f * std::max(0.0f, std::cos(ang));
                    float tr = tube_r * corner_fade;
                    for (int k = 0; k <= NT; ++k) {
                        float phi = float(k) / float(NT) * 6.2831853f;
                        float dl = std::cos(phi) * tr;
                        float dz = std::sin(phi) * tr;
                        Vec3f bp = to_shark_pos(er.t, er.lat + dl * std::sin(ang), er.z_root + dz);
                        vp.push_back(bp); va.push_back(v3_add(bp, er.dp)); vu.push_back({u, float(k) / NT});
                    }
                }
                for (int a = 0; a < NA; ++a) {
                    for (int k = 0; k < NT; ++k) {
                        uint32_t i00 = base_v + a * (NT + 1) + k, i10 = i00 + (NT + 1);
                        vi.push_back(i00); vi.push_back(i00 + 1); vi.push_back(i10 + 1);
                        vi.push_back(i00); vi.push_back(i10 + 1); vi.push_back(i10);
                    }
                }
            };
            add_gum_arch(false);
            add_gum_arch(true);
            add_proc_section(uint32_t(slot_gum_opt), vp, va, vu, vi);
        }

        // 2c. Single Clean 3D Triangular-Prism Serrated Teeth Rows (M_Teeth: 18 upper + 16 lower fangs)
        //     ZERO 2001 tooth cards underneath, anchored strictly inside each species' PMD jaw rim!
        {
            std::vector<Vec3f> vp, va; std::vector<Vec2f> vu; std::vector<uint32_t> vi;
            auto add_teeth_row = [&](bool is_lower, int n_teeth) {
                float dir_z = is_lower ? 1.0f : -1.0f;
                float td = std::clamp(0.14f * (jaw_t1 - jaw_t0), 0.0018f, 0.0052f);
                for (int ti = 0; ti < n_teeth; ++ti) {
                    float u = (float(ti) + 0.5f) / float(n_teeth);
                    float ang = (u - 0.5f) * 2.68f;
                    float frontness = std::max(0.25f, std::cos(ang));
                    EvalRim er = eval_jaw_rim(is_lower, ang);
                    EvalRim e_opp = eval_jaw_rim(!is_lower, ang);
                    float local_slit = std::max(1.8f, std::fabs(e_opp.z_root - er.z_root));

                    // Tooth height fits strictly inside closed mouth slit (NEVER pokes out chin/face!)
                    // while revealing bold, fierce 3D fangs as soon as JawOpen > 0!
                    float th_base = local_slit * (is_lower ? 0.48f : 0.58f);
                    float th = std::clamp(th_base * (0.62f + 0.38f * frontness),
                                          std::min(1.0f, local_slit * 0.45f),
                                          local_slit * (is_lower ? 0.78f : 0.86f));
                    float tw = (jaw_w * 2.25f / float(n_teeth)) * 0.44f * (0.65f + 0.35f * frontness);

                    uint32_t b0 = uint32_t(vp.size());
                    Vec3f p_l = to_shark_pos(er.t, er.lat - tw * std::cos(ang), er.z_root);
                    Vec3f p_r = to_shark_pos(er.t, er.lat + tw * std::cos(ang), er.z_root);
                    Vec3f p_b = to_shark_pos(er.t + td, er.lat, er.z_root);
                    float tip_lat = jaw_lat_c + (er.lat - jaw_lat_c) * 0.94f;
                    Vec3f p_tip = to_shark_pos(er.t + td * 0.45f, tip_lat, er.z_root + dir_z * th);
                    Vec3f pts[4] = {p_l, p_r, p_b, p_tip};
                    Vec2f uvs[4] = {{0.0f, 0.0f}, {1.0f, 0.0f}, {0.5f, 0.0f}, {0.5f, 1.0f}};
                    for (int k = 0; k < 4; ++k) {
                        vp.push_back(pts[k]);
                        va.push_back(v3_add(pts[k], er.dp));
                        vu.push_back(uvs[k]);
                    }
                    uint32_t f[12] = {b0+0, b0+1, b0+3,  b0+1, b0+2, b0+3,  b0+2, b0+0, b0+3,  b0+0, b0+2, b0+1};
                    for (uint32_t fi : f) vi.push_back(fi);
                }
            };
            add_teeth_row(false, 18);
            add_teeth_row(true, 16);
            add_proc_section(slot_teeth, vp, va, vu, vi);
        }

        // 2d. S1b Flush Socketed Twin Glossy Eye Spheres (strictly seated onto LOCAL head surface — ZERO floating orbs!)
        if (slot_eye_opt >= 0) {
            std::vector<Vec3f> vp, va; std::vector<Vec2f> vu; std::vector<uint32_t> vi;
            // Measure exact head surface at the eye slice (t in [0.065, 0.125], excluding ALL fins!)
            float eye_t = 0.095f;
            float e_zmin = 1e30f, e_zmax = -1e30f;
            for (size_t i = 0; i < body_vert_count; ++i) {
                const auto& p = out.positions[i];
                float t = std::clamp((lmax - (along_y ? p.y : p.x)) / llen, 0.0f, 1.0f);
                if (t >= 0.065f && t <= 0.125f) {
                    e_zmin = std::min(e_zmin, p.z);
                    e_zmax = std::max(e_zmax, p.z);
                }
            }
            if (e_zmin > e_zmax) { e_zmin = head_zmin; e_zmax = head_zmax; }
            float e_h = std::max(4.0f, e_zmax - e_zmin);
            float eye_z = e_zmin + 0.56f * e_h;
            float eye_r = std::clamp(0.082f * e_h, 1.5f, 9.0f);

            for (float side : {-1.0f, 1.0f}) {
                // Find actual lateral skin surface right at (eye_t, eye_z) on this side!
                std::vector<float> side_lats;
                for (size_t i = 0; i < body_vert_count; ++i) {
                    const auto& p = out.positions[i];
                    float t = std::clamp((lmax - (along_y ? p.y : p.x)) / llen, 0.0f, 1.0f);
                    float lat = along_y ? (p.x - cx) : (p.y - cy);
                    if (std::fabs(t - eye_t) < 0.025f && std::fabs(p.z - eye_z) < 0.18f * e_h && lat * side > 0.0f) {
                        side_lats.push_back(std::fabs(lat));
                    }
                }
                float lat_surf = head_w * 0.72f;
                if (!side_lats.empty()) {
                    std::sort(side_lats.begin(), side_lats.end());
                    // 75th percentile lateral surface (outer cheek skin without outlier fin spikes)
                    lat_surf = side_lats[(side_lats.size() * 3) / 4];
                }
                // Recess eyeball 42% into the head socket so glossy cornea domes flush with skin!
                Vec3f ec = to_shark_pos(eye_t, side * std::max(1.0f, lat_surf - 0.42f * eye_r), eye_z);
                Vec3f edp = sample_body_jaw_delta(ec, false);
                uint32_t base_v = uint32_t(vp.size());
                constexpr int NR = 8, NC = 10;
                for (int r = 0; r <= NR; ++r) {
                    float theta = float(r) / float(NR) * 3.14159265f;
                    for (int c = 0; c <= NC; ++c) {
                        float phi = float(c) / float(NC) * 6.2831853f;
                        Vec3f d{eye_r * std::sin(theta) * std::cos(phi),
                                eye_r * std::sin(theta) * std::sin(phi),
                                eye_r * std::cos(theta)};
                        Vec3f bp = v3_add(ec, d);
                        vp.push_back(bp); va.push_back(v3_add(bp, edp)); vu.push_back({float(c) / NC, float(r) / NR});
                    }
                }
                for (int r = 0; r < NR; ++r) {
                    for (int c = 0; c < NC; ++c) {
                        uint32_t i00 = base_v + r * (NC + 1) + c, i10 = i00 + (NC + 1);
                        vi.push_back(i00); vi.push_back(i10 + 1); vi.push_back(i00 + 1);
                        vi.push_back(i00); vi.push_back(i10); vi.push_back(i10 + 1);
                    }
                }
            }
            add_proc_section(uint32_t(slot_eye_opt), vp, va, vu, vi);
        }

        // Recompute smooth LH normals & tangents over the welded high-poly shark mesh first
        // (so body/head seam normals stay seamless), then compact vertices per material section
        // so every UE5 FSkelMeshRenderSection owns a strictly disjoint, contiguous vertex slice!
        out.normals = compute_lh_normals(out.positions, out.indices);
        out.tangents = compute_tangents(out.positions, out.normals, out.uv0, out.indices);

        {
            std::map<uint32_t, std::vector<uint32_t>> mat_tris;
            for (const auto& sec : out.sections) {
                uint32_t end_i = std::min<uint32_t>(sec.first_index + sec.num_triangles * 3,
                                                    static_cast<uint32_t>(out.indices.size()));
                auto& dst = mat_tris[sec.material_index];
                for (uint32_t i = sec.first_index; i + 2 < end_i; i += 3) {
                    dst.push_back(out.indices[i]);
                    dst.push_back(out.indices[i + 1]);
                    dst.push_back(out.indices[i + 2]);
                }
            }
            std::vector<Vec3f> c_pos, c_atk, c_nrm;
            std::vector<Vec2f> c_uv;
            std::vector<Vec4f> c_tan;
            std::vector<uint32_t> c_idx;
            std::vector<SrSkelSection> c_secs;
            c_pos.reserve(out.positions.size() + 256);
            c_atk.reserve(atk_positions.size() + 256);
            c_nrm.reserve(out.normals.size() + 256);
            c_uv.reserve(out.uv0.size() + 256);
            c_tan.reserve(out.tangents.size() + 256);
            c_idx.reserve(out.indices.size());

            for (const auto& kv : mat_tris) {
                if (kv.second.size() < 3) continue;
                uint32_t sec_vbase = static_cast<uint32_t>(c_pos.size());
                uint32_t sec_first_idx = static_cast<uint32_t>(c_idx.size());
                std::unordered_map<uint32_t, uint32_t> vmap;
                vmap.reserve(kv.second.size() / 2 + 16);
                for (uint32_t old_vi : kv.second) {
                    auto it = vmap.find(old_vi);
                    uint32_t new_vi;
                    if (it != vmap.end()) {
                        new_vi = it->second;
                    } else {
                        new_vi = static_cast<uint32_t>(c_pos.size());
                        vmap.emplace(old_vi, new_vi);
                        c_pos.push_back(out.positions[old_vi]);
                        c_atk.push_back(old_vi < atk_positions.size() ? atk_positions[old_vi] : out.positions[old_vi]);
                        c_nrm.push_back(out.normals[old_vi]);
                        c_uv.push_back(out.uv0[old_vi]);
                        c_tan.push_back(out.tangents[old_vi]);
                    }
                    c_idx.push_back(new_vi);
                }
                uint32_t sec_nverts = static_cast<uint32_t>(c_pos.size()) - sec_vbase;
                c_secs.push_back({kv.first, sec_first_idx, static_cast<uint32_t>(kv.second.size() / 3),
                                  sec_vbase, sec_nverts});
            }
            out.positions = std::move(c_pos);
            atk_positions = std::move(c_atk);
            out.normals = std::move(c_nrm);
            out.uv0 = std::move(c_uv);
            out.tangents = std::move(c_tan);
            out.indices = std::move(c_idx);
            out.sections = std::move(c_secs);
        }

        // 3. 16-bone procedural spine + pectoral/dorsal fin skinning over all ~14k verts
        out.bone_names = {
            "spine_01", "neck", "head",
            "spine_02", "spine_03", "spine_04", "spine_05", "spine_06",
            "spine_07", "spine_08", "spine_09", "spine_10", "caudal",
            "pec_l", "pec_r", "dorsal"
        };

        static const uint8_t chain[13] = {2, 1, 0, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12};
        out.bone_indices.resize(out.positions.size());
        out.bone_weights.resize(out.positions.size());

        for (size_t i = 0; i < out.positions.size(); ++i) {
            const auto& p = out.positions[i];
            float coord = along_y ? p.y : p.x;
            float lat = along_y ? (p.x - cx) : (p.y - cy);
            float t = std::clamp((lmax - coord) / llen, 0.0f, 1.0f);
            float fpos = t * 12.0f;
            int k0 = std::clamp(static_cast<int>(std::floor(fpos)), 0, 12);
            int k1 = std::min(k0 + 1, 12);
            float alpha = fpos - float(k0);

            float w_a = 1.0f - alpha, w_b = alpha;
            uint8_t b_a = chain[k0], b_b = chain[k1];
            uint8_t b_c = 0; float w_c = 0.0f;

            if (t > 0.22f && t < 0.48f && std::fabs(lat) > w_span * 0.24f) {
                float fw = std::clamp((std::fabs(lat) - w_span * 0.24f) / (w_span * 0.18f), 0.0f, 0.85f);
                b_c = (lat < 0.0f) ? 13 : 14;
                w_c = fw; w_a *= (1.0f - fw); w_b *= (1.0f - fw);
            } else if (t > 0.32f && t < 0.56f && (p.z - bmin.z) > h_span * 0.68f) {
                float fw = std::clamp(((p.z - bmin.z) - h_span * 0.68f) / (h_span * 0.20f), 0.0f, 0.80f);
                b_c = 15;
                w_c = fw; w_a *= (1.0f - fw); w_b *= (1.0f - fw);
            }

            int iw0 = static_cast<int>(std::lround(w_a * 255.0f));
            int iw1 = static_cast<int>(std::lround(w_b * 255.0f));
            int iw2 = static_cast<int>(std::lround(w_c * 255.0f));
            int diff = 255 - (iw0 + iw1 + iw2);
            iw0 = std::clamp(iw0 + diff, 0, 255);
            out.bone_indices[i] = {b_a, b_b, b_c, 0};
            out.bone_weights[i] = {static_cast<uint8_t>(iw0), static_cast<uint8_t>(iw1), static_cast<uint8_t>(iw2), 0};
        }

        // 4. Coherent high-poly JawOpen morph target across all subdivided body + mouth/gum/teeth verts
        if (has_atk_frame && atk_positions.size() == out.positions.size()) {
            SrMorphTarget mt_jaw; mt_jaw.name = "JawOpen";
            for (uint32_t vi = 0; vi < out.positions.size(); ++vi) {
                Vec3f p0 = out.positions[vi];
                Vec3f dp = v3_sub(atk_positions[vi], p0);
                float coord = along_y ? p0.y : p0.x;
                float t = std::clamp((lmax - coord) / llen, 0.0f, 1.0f);
                if (t < 0.32f && v3_dot(dp, dp) > 1e-4f) {
                    float w = 1.0f - std::clamp((t - 0.18f) / 0.14f, 0.0f, 1.0f);
                    mt_jaw.deltas.push_back({vi, v3_mul(dp, w), {0, 0, 0}});
                }
            }
            if (!mt_jaw.deltas.empty()) out.morphs.push_back(std::move(mt_jaw));
        }

        // 5. BiteLift morph target: lifts upper snout/rostrum + upper gums/teeth cleanly around LOCAL mouth_z_mid
        //    (NEVER fin-polluted h_span, so Hammerhead & Megalodon upper jaws stay 100% locked to upper snout!)
        {
            SrMorphTarget mt_lift; mt_lift.name = "BiteLift";
            const float z_mid = mouth_z_mid;
            const float t_max_lift = std::clamp(jaw_t1 + 0.10f, 0.22f, 0.30f);
            for (uint32_t vi = 0; vi < out.positions.size(); ++vi) {
                const Vec3f& p0 = out.positions[vi];
                float coord = along_y ? p0.y : p0.x;
                float t = std::clamp((lmax - coord) / llen, 0.0f, 1.0f);
                if (t < t_max_lift && p0.z > z_mid) {
                    float wt = (t_max_lift - t) / t_max_lift;
                    wt = wt * wt * (3.0f - 2.0f * wt);
                    float wz = std::clamp((p0.z - z_mid) / std::max(0.45f * head_h, 1e-3f), 0.0f, 1.0f);
                    float lift_z = 0.085f * head_h * wt * wz;
                    float pull_b = -0.020f * llen * wt * wz;
                    Vec3f dp = along_y ? Vec3f{0.0f, pull_b, lift_z} : Vec3f{pull_b, 0.0f, lift_z};
                    if (v3_dot(dp, dp) > 1e-5f) {
                        mt_lift.deltas.push_back({vi, dp, {0, 0, 0}});
                    }
                }
            }
            if (!mt_lift.deltas.empty()) out.morphs.push_back(std::move(mt_lift));
        }
    } else {
        out.normals = compute_lh_normals(out.positions, out.indices);
        out.tangents = compute_tangents(out.positions, out.normals, out.uv0, out.indices);
        out.bone_names = {"root"};
        out.bone_indices.assign(out.positions.size(), {0, 0, 0, 0});
        out.bone_weights.assign(out.positions.size(), {255, 0, 0, 0});

        // Export morph targets across ALL animations in the PMD (e.g., Dolphin/Barracuda/Octopus f0001..f0174!)
        std::set<uint32_t> seen_f;
        for (const auto& anim : m.anims) {
            for (uint32_t fi : anim.frame_index) {
                if (fi == base_frame || fi >= m.num_frames || !seen_f.insert(fi).second) continue;
                SrMorphTarget mt;
                char nb[16];
                std::snprintf(nb, sizeof(nb), "f%04u", fi);
                mt.name = nb;
                for (uint32_t vi = 0; vi < vrefs.size(); ++vi) {
                    Vec3f p1 = prism_to_ue(m.parts[vrefs[vi].part].frame_pos[fi][vrefs[vi].local_v], world_scale);
                    Vec3f dp = v3_sub(p1, out.positions[vi]);
                    if (v3_dot(dp, dp) > 1e-5f) {
                        mt.deltas.push_back({vi, dp, {0, 0, 0}});
                    }
                }
                if (!mt.deltas.empty()) out.morphs.push_back(std::move(mt));
            }
        }

        // Also emit JawOpen on legacy shark morph meshes (`SK_*Shark`) if attack anim exists
        std::string lo_path = to_lower_ascii(pmd_relpath);
        if (lo_path.find("models/shark/") != std::string::npos) {
            const PmdAnim* atk = nullptr;
            for (const auto& a : m.anims) {
                if ((a.name == "s~a" || a.name == "a" || a.name.find("~a") != std::string::npos) && a.num_frames > 0) {
                    atk = &a; break;
                }
            }
            if (atk && !atk->frame_index.empty()) {
                uint32_t mid_f = std::min<uint32_t>(atk->frame_index[atk->frame_index.size() / 2], m.num_frames - 1);
                SrMorphTarget mt_jaw; mt_jaw.name = "JawOpen";
                for (uint32_t vi = 0; vi < vrefs.size(); ++vi) {
                    Vec3f p1 = prism_to_ue(m.parts[vrefs[vi].part].frame_pos[mid_f][vrefs[vi].local_v], world_scale);
                    Vec3f dp = v3_sub(p1, out.positions[vi]);
                    if (v3_dot(dp, dp) > 1e-4f) {
                        mt_jaw.deltas.push_back({vi, dp, {0, 0, 0}});
                    }
                }
                if (!mt_jaw.deltas.empty()) out.morphs.push_back(std::move(mt_jaw));
            }
        }
    }
    return out;
}

} // namespace shark
