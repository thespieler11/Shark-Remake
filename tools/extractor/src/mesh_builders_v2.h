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
#include <set>
#include <string>
#include <unordered_map>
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
    std::string stem = to_lower_ascii(std::filesystem::path(shd_path).stem().string());

    // 1. Exact export_ue5.py material name match (e.g. shaders/brush/wood1.shd -> M_brush_wood1)
    for (uint32_t i = 0; i < slot_names.size(); ++i) {
        std::string sl = to_lower_ascii(slot_names[i]);
        if (sl == ue_mn || sl == ("mi_" + ue_mn.substr(2))) return i;
    }
    // 2. Exact stem match
    for (uint32_t i = 0; i < slot_names.size(); ++i) {
        std::string sl = to_lower_ascii(slot_names[i]);
        if (sl == stem || sl == ("m_" + stem) || sl == ("mi_" + stem)) return i;
    }
    // 3. Longest suffix/substring match
    int best_idx = -1;
    size_t best_score = 0;
    if (!stem.empty()) {
        for (uint32_t i = 0; i < slot_names.size(); ++i) {
            std::string sl = to_lower_ascii(slot_names[i]);
            if (sl.find(stem) != std::string::npos && stem.size() > best_score) {
                best_score = stem.size();
                best_idx = static_cast<int>(i);
            }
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
// Recipe: Canonical 300,000 x 300,000 x 153,000 cm Skybox Dome Panel
// Exact cand75 ground truth coordinates for all 8 skyboxes (sky1..sky9):
//   side1: X=+150000, Y in [-150000,+150000], Z in [-3000,+150000] (inward -X)
//   side2: Y=+150000, X in [-150000,+150000], Z in [-3000,+150000] (inward -Y)
//   side3: X=-150000, Y in [-150000,+150000], Z in [-3000,+150000] (inward +X)
//   side4: Y=-150000, X in [-150000,+150000], Z in [-3000,+150000] (inward +Y)
//   top:   Z=+150000, X in [-150000,+150000], Y in [-150000,+150000] (inward -Z)
// ---------------------------------------------------------------------------
inline SrMeshData build_skybox_face_mesh(const std::string& sky_face) {
    SrMeshData out;
    out.flags = 0; // no UV1/colors/collision needed on skybox panel
    constexpr float R = 150000.0f;
    constexpr float Z0 = -3000.0f;
    constexpr float Z1 = 150000.0f;
    std::string f = to_lower_ascii(sky_face);

    Vec3f p0, p1, p2, p3, n;
    Vec2f u0{0.0f, 1.0f}, u1{1.0f, 1.0f}, u2{1.0f, 0.0f}, u3{0.0f, 0.0f};
    bool flip_wind = false;

    if (f == "side1") {
        p0 = { R, -R, Z0}; p1 = { R,  R, Z0}; p2 = { R,  R, Z1}; p3 = { R, -R, Z1};
        n = {-1.0f, 0.0f, 0.0f};
    } else if (f == "side2") {
        p0 = { R,  R, Z0}; p1 = {-R,  R, Z0}; p2 = {-R,  R, Z1}; p3 = { R,  R, Z1};
        n = {0.0f, -1.0f, 0.0f};
    } else if (f == "side3") {
        p0 = {-R,  R, Z0}; p1 = {-R, -R, Z0}; p2 = {-R, -R, Z1}; p3 = {-R,  R, Z1};
        n = {1.0f, 0.0f, 0.0f};
    } else if (f == "side4") {
        p0 = {-R, -R, Z0}; p1 = { R, -R, Z0}; p2 = { R, -R, Z1}; p3 = {-R, -R, Z1};
        n = {0.0f, 1.0f, 0.0f};
    } else {
        // top
        p0 = {-R, -R, Z1}; p1 = {-R,  R, Z1}; p2 = { R,  R, Z1}; p3 = { R, -R, Z1};
        n = {0.0f, 0.0f, -1.0f};
        flip_wind = true;
    }

    out.positions = {p0, p1, p2, p3};
    out.normals = {n, n, n, n};
    out.uv0 = {u0, u1, u2, u3};
    if (!flip_wind) {
        // Cross(v2-v0, v1-v0) == +InwardNormal
        out.indices = {0, 1, 2, 0, 2, 3};
    } else {
        out.indices = {0, 2, 1, 0, 3, 2};
    }
    out.tangents = compute_tangents(out.positions, out.normals, out.uv0, out.indices);
    out.sections.push_back({0, 0, 2, 0, 3});
    return out;
}

// ---------------------------------------------------------------------------
// Recipe: R32/R33 Watertight Zero-Seam Multi-Material EdgeMirror Skirt
// Assigns each skirt quad to the nearest terrain border SkirtMat_<K> slot!
// ---------------------------------------------------------------------------
inline SrMeshData build_edge_mirror_mesh(const SrMeshData& terrain,
                                         const std::vector<std::string>& skirt_materials = {}) {
    SrMeshData out;
    if (terrain.positions.empty() || terrain.indices.empty()) return out;

    constexpr float WATER_Z = 37.5f;
    constexpr float CELL = 180.0f;
    constexpr float EXTEND = 8500.0f;
    constexpr float UV_SCALE = 0.0020f;

    float min_x = 1e30f, max_x = -1e30f, min_y = 1e30f, max_y = -1e30f;
    for (const auto& p : terrain.positions) {
        min_x = std::min(min_x, p.x); max_x = std::max(max_x, p.x);
        min_y = std::min(min_y, p.y); max_y = std::max(max_y, p.y);
    }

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

    // Tag each terrain vertex with its section material_index, then build border spatial samples
    struct BorderSample { float x, y, z; uint32_t skirt_slot; };
    std::vector<BorderSample> border_samples;
    if (!terr_slot_to_skirt.empty() && !terrain.sections.empty()) {
        std::vector<int32_t> v_skirt(terrain.positions.size(), -1);
        for (const auto& sec : terrain.sections) {
            auto it = terr_slot_to_skirt.find(sec.material_index);
            if (it == terr_slot_to_skirt.end()) continue;
            uint32_t end_idx = std::min<uint32_t>(sec.first_index + sec.num_triangles * 3,
                                                  static_cast<uint32_t>(terrain.indices.size()));
            for (uint32_t ii = sec.first_index; ii < end_idx; ++ii) {
                uint32_t vi = terrain.indices[ii];
                if (vi < v_skirt.size() && v_skirt[vi] < 0) v_skirt[vi] = static_cast<int32_t>(it->second);
            }
        }
        // Prioritize outer-perimeter terrain vertices (within 650 cm of terrain bbox edge) for zero-seam matching
        std::vector<BorderSample> edge_only, all_mapped;
        size_t stride = std::max<size_t>(1, terrain.positions.size() / 12000);
        for (size_t i = 0; i < terrain.positions.size(); i += stride) {
            if (v_skirt[i] < 0) continue;
            const auto& p = terrain.positions[i];
            BorderSample bs{p.x, p.y, p.z, static_cast<uint32_t>(v_skirt[i])};
            all_mapped.push_back(bs);
            float d_edge = std::min({p.x - min_x, max_x - p.x, p.y - min_y, max_y - p.y});
            if (d_edge <= 650.0f) edge_only.push_back(bs);
        }
        border_samples = (edge_only.size() >= 32) ? std::move(edge_only) : std::move(all_mapped);
    }

    auto sample_edge_z = [&](float x, float y) -> float {
        float cx = std::clamp(x, min_x, max_x);
        float cy = std::clamp(y, min_y, max_y);
        float best_d2 = 1e30f;
        float best_z = -400.0f;
        size_t stride = std::max<size_t>(1, terrain.positions.size() / 4096);
        for (size_t i = 0; i < terrain.positions.size(); i += stride) {
            const auto& p = terrain.positions[i];
            float dx = p.x - cx, dy = p.y - cy;
            float d2 = dx * dx + dy * dy;
            if (d2 < best_d2) { best_d2 = d2; best_z = p.z; }
        }
        return best_z;
    };

    auto sample_edge_slot = [&](float x, float y) -> uint32_t {
        if (border_samples.empty()) return 0;
        float cx = std::clamp(x, min_x, max_x);
        float cy = std::clamp(y, min_y, max_y);
        float best_d2 = 1e30f;
        uint32_t best_slot = 0;
        for (const auto& bs : border_samples) {
            float dx = bs.x - cx, dy = bs.y - cy;
            float d2 = dx * dx + dy * dy;
            if (d2 < best_d2) { best_d2 = d2; best_slot = bs.skirt_slot; }
        }
        return best_slot;
    };

    auto smoothstep = [](float e0, float e1, float x) -> float {
        float t = std::clamp((x - e0) / std::max(e1 - e0, 1e-6f), 0.0f, 1.0f);
        return t * t * (3.0f - 2.0f * t);
    };
    auto cap_uw_z = [&](float z) -> float {
        float knee = WATER_Z - 140.0f;
        return (z <= knee) ? z : (knee + 45.0f * std::tanh((z - knee) / 140.0f));
    };

    float gx0 = min_x - EXTEND, gx1 = max_x + EXTEND;
    float gy0 = min_y - EXTEND, gy1 = max_y + EXTEND;
    int nx = std::clamp(static_cast<int>(std::ceil((gx1 - gx0) / CELL)), 16, 180);
    int ny = std::clamp(static_cast<int>(std::ceil((gy1 - gy0) / CELL)), 16, 180);
    float dx = (gx1 - gx0) / float(nx);
    float dy = (gy1 - gy0) / float(ny);

    std::vector<int32_t> grid_vid((nx + 1) * (ny + 1), -1);
    auto inside_core = [&](float x, float y) -> bool {
        return (x > min_x + 24.0f && x < max_x - 24.0f && y > min_y + 24.0f && y < max_y - 24.0f);
    };

    for (int iy = 0; iy <= ny; ++iy) {
        float y = gy0 + iy * dy;
        for (int ix = 0; ix <= nx; ++ix) {
            float x = gx0 + ix * dx;
            if (inside_core(x, y)) continue;
            float ox = (x < min_x) ? (min_x - x) : ((x > max_x) ? (x - max_x) : 0.0f);
            float oy = (y < min_y) ? (min_y - y) : ((y > max_y) ? (y - max_y) : 0.0f);
            float dw = std::sqrt(ox * ox + oy * oy);
            float bz = sample_edge_z(x, y);
            float z_cap = cap_uw_z(bz);
            float blend = smoothstep(550.0f, 2200.0f, dw);
            float z = bz * (1.0f - blend) + z_cap * blend;
            if (dw < 1.0f) z -= 2.0f;
            else if (dw > 300.0f) z -= smoothstep(300.0f, EXTEND, dw) * 260.0f;

            int32_t vid = static_cast<int32_t>(out.positions.size());
            grid_vid[iy * (nx + 1) + ix] = vid;
            out.positions.push_back({x, y, z});
            out.uv0.push_back({x * UV_SCALE, y * UV_SCALE});
        }
    }

    // Group skirt triangles by nearest terrain border SkirtMat_<K> slot
    std::map<uint32_t, std::vector<uint32_t>> slot_indices;
    for (int iy = 0; iy < ny; ++iy) {
        for (int ix = 0; ix < nx; ++ix) {
            int32_t v00 = grid_vid[iy * (nx + 1) + ix];
            int32_t v10 = grid_vid[iy * (nx + 1) + (ix + 1)];
            int32_t v01 = grid_vid[(iy + 1) * (nx + 1) + ix];
            int32_t v11 = grid_vid[(iy + 1) * (nx + 1) + (ix + 1)];
            if (v00 >= 0 && v10 >= 0 && v01 >= 0 && v11 >= 0) {
                float qx = 0.25f * (out.positions[v00].x + out.positions[v10].x + out.positions[v01].x + out.positions[v11].x);
                float qy = 0.25f * (out.positions[v00].y + out.positions[v10].y + out.positions[v01].y + out.positions[v11].y);
                uint32_t slot = sample_edge_slot(qx, qy);
                auto& dst_idx = slot_indices[slot];
                // Upward-facing UE5 LH CW winding: Cross(v2-v0, v1-v0) = +Z!
                dst_idx.push_back(v00); dst_idx.push_back(v01); dst_idx.push_back(v11);
                dst_idx.push_back(v00); dst_idx.push_back(v11); dst_idx.push_back(v10);
            }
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

inline void subdivide_mesh_midpoint(SrMeshData& mesh, int passes) {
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
        // Light Laplacian relaxation (20%) to smooth faceted silhouettes
        std::vector<Vec3f> acc(new_pos.size(), {0, 0, 0});
        std::vector<uint32_t> cnt(new_pos.size(), 0);
        for (size_t i = 0; i + 2 < new_idx.size(); i += 3) {
            uint32_t a = new_idx[i], b = new_idx[i + 1], c = new_idx[i + 2];
            acc[a] = v3_add(acc[a], v3_add(new_pos[b], new_pos[c])); cnt[a] += 2;
            acc[b] = v3_add(acc[b], v3_add(new_pos[a], new_pos[c])); cnt[b] += 2;
            acc[c] = v3_add(acc[c], v3_add(new_pos[a], new_pos[b])); cnt[c] += 2;
        }
        for (size_t i = 0; i < new_pos.size(); ++i) {
            if (cnt[i] > 0) {
                Vec3f avg = v3_mul(acc[i], 1.0f / float(cnt[i]));
                new_pos[i] = v3_add(v3_mul(new_pos[i], 0.80f), v3_mul(avg, 0.20f));
            }
        }
        mesh.positions = std::move(new_pos);
        mesh.uv0 = std::move(new_uv);
        mesh.indices = std::move(new_idx);
        mesh.sections = std::move(new_secs);
    }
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
            uint32_t slot = match_material_slot(part.name, static_materials, pi);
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

    auto find_slot = [&](const char* kw, uint32_t def) -> uint32_t {
        for (uint32_t i = 0; i < material_slots.size(); ++i) {
            if (to_lower_ascii(material_slots[i]).find(kw) != std::string::npos) return i;
        }
        return material_slots.empty() ? def : (def % static_cast<uint32_t>(material_slots.size()));
    };
    uint32_t slot_body  = find_slot("main0", find_slot("body", 0));
    uint32_t slot_head  = find_slot("head", slot_body);
    uint32_t slot_teeth = find_slot("teeth", slot_body);

    for (uint32_t pi = 0; pi < m.parts.size(); ++pi) {
        const auto& part = m.parts[pi];
        if (part.verts == 0 || part.tris == 0) continue;
        uint32_t vbase = static_cast<uint32_t>(out.positions.size());
        uint32_t first_idx = static_cast<uint32_t>(out.indices.size());

        for (uint32_t vi = 0; vi < part.verts; ++vi) {
            out.positions.push_back(prism_to_ue(part.frame_pos[base_frame][vi], world_scale));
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
    out.normals = compute_lh_normals(out.positions, out.indices);
    out.tangents = compute_tangents(out.positions, out.normals, out.uv0, out.indices);

    if (is_shark_rig) {
        out.bone_names = {
            "spine_01", "neck", "head",
            "spine_02", "spine_03", "spine_04", "spine_05", "spine_06",
            "spine_07", "spine_08", "spine_09", "spine_10", "caudal",
            "pec_l", "pec_r", "dorsal"
        };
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
                Vec3f p0 = out.positions[vi];
                Vec3f p1 = prism_to_ue(m.parts[vrefs[vi].part].frame_pos[mid_f][vrefs[vi].local_v], world_scale);
                Vec3f dp = v3_sub(p1, p0);
                float coord = along_y ? p0.y : p0.x;
                float t = std::clamp((lmax - coord) / llen, 0.0f, 1.0f);
                if (t < 0.32f && v3_dot(dp, dp) > 1e-4f) {
                    float w = 1.0f - std::clamp((t - 0.18f) / 0.14f, 0.0f, 1.0f);
                    mt_jaw.deltas.push_back({vi, v3_mul(dp, w), {0, 0, 0}});
                }
            }
            if (!mt_jaw.deltas.empty()) out.morphs.push_back(std::move(mt_jaw));
        }

        // BiteLift morph target: lifts upper snout/rostrum cleanly during shark bite animations
        {
            SrMorphTarget mt_lift; mt_lift.name = "BiteLift";
            float z_mid = bmin.z + 0.42f * h_span;
            for (uint32_t vi = 0; vi < out.positions.size(); ++vi) {
                const Vec3f& p0 = out.positions[vi];
                float coord = along_y ? p0.y : p0.x;
                float t = std::clamp((lmax - coord) / llen, 0.0f, 1.0f);
                if (t < 0.28f && p0.z > z_mid) {
                    float wt = (0.28f - t) / 0.28f;
                    wt = wt * wt * (3.0f - 2.0f * wt);
                    float wz = std::clamp((p0.z - z_mid) / std::max(0.25f * h_span, 1e-3f), 0.0f, 1.0f);
                    float lift_z = 0.075f * h_span * wt * wz;
                    float pull_b = -0.025f * llen * wt * wz;
                    Vec3f dp = along_y ? Vec3f{0.0f, pull_b, lift_z} : Vec3f{pull_b, 0.0f, lift_z};
                    if (v3_dot(dp, dp) > 1e-5f) {
                        mt_lift.deltas.push_back({vi, dp, {0, 0, 0}});
                    }
                }
            }
            if (!mt_lift.deltas.empty()) out.morphs.push_back(std::move(mt_lift));
        }
    } else {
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
