// shark_extract.exe — Standalone Zero-Python Clean-Room Extractor for Shark! Remake (Option 2)
// RecompLauncher prepare spec compliant:
//   - Emits unbuffered `progress <0..1> <status>` lines
//   - Prints `progress 1 Already built` and exits 0 when retail_cache is current
//   - Prints `wrong-input game <reason>` and exits 2 when 2001 input is invalid/missing
//   - Cleans up interrupted staging dirs on startup & commits cache_manifest.json atomically last

#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <mutex>
#include <optional>
#include <sstream>
#include <string>
#include <thread>
#include <unordered_map>
#include <vector>

#include "zip_reader.h"
#include "json_mini.h"
#include "image_codec.h"
#include "audio_codec.h"
#include "prism3d_parsers.h"
#include "mesh_builders_v2.h"
#include "ui_compositor.h"
#include "font_and_load.h"

namespace fs = std::filesystem;

static constexpr const char* kContractVersion  = "1.0.0";
static constexpr const char* kExtractorVersion = "1.0.0";

namespace {

std::mutex g_log_mtx;

void emit_progress(double pct, const std::string& msg) {
    std::lock_guard<std::mutex> lk(g_log_mtx);
    pct = std::clamp(pct, 0.0, 1.0);
    std::printf("progress %.2f %s\n", pct, msg.c_str());
    std::fflush(stdout);
}

void emit_already_built() {
    std::lock_guard<std::mutex> lk(g_log_mtx);
    std::printf("progress 1 Already built\n");
    std::fflush(stdout);
}

void emit_wrong_input(const std::string& reason) {
    std::lock_guard<std::mutex> lk(g_log_mtx);
    std::printf("wrong-input game %s\n", reason.c_str());
    std::fflush(stdout);
}

std::string utf8_from_wide(const std::wstring& ws) {
    if (ws.empty()) return {};
    int sz = WideCharToMultiByte(CP_UTF8, 0, ws.c_str(), static_cast<int>(ws.size()), nullptr, 0, nullptr, nullptr);
    std::string out(sz, '\0');
    WideCharToMultiByte(CP_UTF8, 0, ws.c_str(), static_cast<int>(ws.size()), out.data(), sz, nullptr, nullptr);
    return out;
}

std::string utc_now_iso8601() {
    auto now = std::chrono::system_clock::now();
    std::time_t tt = std::chrono::system_clock::to_time_t(now);
    std::tm gmt{};
    gmtime_s(&gmt, &tt);
    char buf[32];
    std::snprintf(buf, sizeof(buf), "%04d-%02d-%02dT%02d:%02d:%02dZ",
                  gmt.tm_year + 1900, gmt.tm_mon + 1, gmt.tm_mday,
                  gmt.tm_hour, gmt.tm_min, gmt.tm_sec);
    return buf;
}

fs::path get_exe_dir() {
    wchar_t buf[MAX_PATH * 4];
    DWORD len = GetModuleFileNameW(nullptr, buf, static_cast<DWORD>(std::size(buf)));
    if (len == 0) return fs::current_path();
    return fs::path(std::wstring(buf, len)).parent_path();
}

// Retry-resilient directory rename (handles transient Windows Defender / Search Indexer locks)
bool rename_with_retry(const fs::path& from, const fs::path& to, std::error_code& out_ec, int max_attempts = 25) {
    for (int attempt = 0; attempt < max_attempts; ++attempt) {
        out_ec.clear();
        fs::rename(from, to, out_ec);
        if (!out_ec) return true;
        std::this_thread::sleep_for(std::chrono::milliseconds(100));
    }
    return false;
}

// Cleanup any leftover __staging* or __old* directories next to target out_dir (RecompLauncher cancel safety)
void cleanup_stale_staging(const fs::path& out_dir) {
    std::error_code ec;
    fs::path parent = out_dir.parent_path();
    std::string base = out_dir.filename().string();
    if (parent.empty() || !fs::exists(parent, ec)) return;
    for (const auto& entry : fs::directory_iterator(parent, ec)) {
        std::string name = entry.path().filename().string();
        if (name.rfind(base + ".__staging", 0) == 0 || name.rfind(base + ".__old", 0) == 0) {
            fs::remove_all(entry.path(), ec);
        }
    }
}

struct CliArgs {
    fs::path game_path;
    fs::path data_dir;
    fs::path out_dir;
    fs::path install_dir;
    fs::path manifest_path;
    std::string release_version = "1.0.0";
    bool force = false;
    bool dry_run = false;
};

bool parse_args(int argc, wchar_t** argv, CliArgs& a) {
    auto split_opt = [](const std::wstring& s, const std::wstring& prefix, std::wstring& val) -> bool {
        if (s.rfind(prefix, 0) == 0) {
            val = s.substr(prefix.size());
            return true;
        }
        return false;
    };

    for (int i = 1; i < argc; ++i) {
        std::wstring arg = argv[i];
        std::wstring val;
        if (split_opt(arg, L"--game=", val)) { a.game_path = fs::path(val); }
        else if (arg == L"--game" && i + 1 < argc) { a.game_path = fs::path(argv[++i]); }
        else if (split_opt(arg, L"--data=", val)) { a.data_dir = fs::path(val); }
        else if (arg == L"--data" && i + 1 < argc) { a.data_dir = fs::path(argv[++i]); }
        else if (split_opt(arg, L"--out=", val)) { a.out_dir = fs::path(val); }
        else if (arg == L"--out" && i + 1 < argc) { a.out_dir = fs::path(argv[++i]); }
        else if (split_opt(arg, L"--install=", val)) { a.install_dir = fs::path(val); }
        else if (arg == L"--install" && i + 1 < argc) { a.install_dir = fs::path(argv[++i]); }
        else if (split_opt(arg, L"--manifest=", val)) { a.manifest_path = fs::path(val); }
        else if (arg == L"--manifest" && i + 1 < argc) { a.manifest_path = fs::path(argv[++i]); }
        else if (split_opt(arg, L"--version=", val)) { a.release_version = utf8_from_wide(val); }
        else if (arg == L"--version" && i + 1 < argc) { a.release_version = utf8_from_wide(argv[++i]); }
        else if (arg == L"--force") { a.force = true; }
        else if (arg == L"--dry-run") { a.dry_run = true; }
    }

    if (a.out_dir.empty()) {
        if (!a.data_dir.empty()) a.out_dir = a.data_dir / L"retail_cache";
        else a.out_dir = get_exe_dir() / L"retail_cache";
    }
    if (a.install_dir.empty()) {
        a.install_dir = get_exe_dir();
    }

    // Auto-discover hydrator_manifest.json if not explicitly provided
    if (a.manifest_path.empty()) {
        fs::path exe_dir = get_exe_dir();
        std::vector<fs::path> cands = {
            a.install_dir / L"SharkRemake" / L"Content" / L"Hydrator" / L"hydrator_manifest.json",
            a.install_dir / L"Content" / L"Hydrator" / L"hydrator_manifest.json",
            a.install_dir / L"hydrator_manifest.json",
            exe_dir / L"SharkRemake" / L"Content" / L"Hydrator" / L"hydrator_manifest.json",
            exe_dir / L"hydrator_manifest.json",
        };
        std::error_code ec;
        for (const auto& c : cands) {
            if (fs::is_regular_file(c, ec)) {
                a.manifest_path = c;
                break;
            }
        }
    }
    return true;
}

bool is_cache_current(const fs::path& out_dir, const std::string& release_ver, const std::string& manifest_sha) {
    std::error_code ec;
    fs::path mf = out_dir / L"cache_manifest.json";
    if (!fs::is_regular_file(mf, ec)) return false;
    try {
        std::ifstream ifs(mf, std::ios::binary);
        std::string txt((std::istreambuf_iterator<char>(ifs)), std::istreambuf_iterator<char>());
        shark::Json j = shark::Json::parse(txt);
        if (!j.get("complete").as_bool(false)) return false;
        if (j.get("contract_version").as_string() != kContractVersion) return false;
        if (j.get("release_version").as_string() != release_ver) return false;
        if (!manifest_sha.empty() && j.get("hydrator_manifest_sha256").as_string() != manifest_sha) return false;
        // Sanity check that key output directories/files exist
        if (!fs::is_regular_file(out_dir / L"text" / L"species.json", ec)) return false;
        return true;
    } catch (...) {
        return false;
    }
}

// Mount & validate user's 2001 Shark! Hunting the Great White copy (shark_base.zipfs, base.scs, or unpacked dir)
bool mount_and_validate_retail(const fs::path& input_path, shark::VirtualFS& vfs,
                               std::string& retail_sha256, std::string& err_reason) {
    std::error_code ec;
    if (input_path.empty()) {
        err_reason = "No Shark! (2001) game copy selected. Pick shark_base.zipfs or your 2001 install folder.";
        return false;
    }
    if (!fs::exists(input_path, ec)) {
        err_reason = "Selected path does not exist: " + utf8_from_wide(input_path.wstring());
        return false;
    }

    auto try_mount_folder = [&](const fs::path& dir) {
        std::vector<fs::path> search_dirs = {
            dir, dir / L"data", dir / L"game", dir / L"Shark", dir / L"SHARK"
        };
        std::vector<fs::path> archives;
        for (const auto& sd : search_dirs) {
            if (!fs::is_directory(sd, ec)) continue;
            for (const auto& e : fs::directory_iterator(sd, ec)) {
                if (!e.is_regular_file(ec)) continue;
                std::string ext = shark::to_lower_ascii(e.path().extension().string());
                if (ext == ".zipfs" || ext == ".scs") {
                    archives.push_back(e.path());
                }
            }
        }
        // Order: data.zipfs first (so shark_base.zipfs overrides it), then shark_base.zipfs / base.scs last (highest priority)
        std::sort(archives.begin(), archives.end(), [](const fs::path& a, const fs::path& b) {
            auto rank = [](const fs::path& p) {
                std::string fn = shark::to_lower_ascii(p.filename().string());
                if (fn == "shark_base.zipfs") return 2;
                if (fn == "base.scs") return 2;
                if (fn == "data.zipfs") return 0;
                return 1;
            };
            return rank(a) < rank(b);
        });

        for (const auto& ar : archives) {
            if (vfs.mount_zip(ar)) {
                std::string fn = shark::to_lower_ascii(ar.filename().string());
                if (fn == "shark_base.zipfs" || fn == "base.scs" || retail_sha256.empty()) {
                    retail_sha256 = shark::sha256_file(ar);
                }
            }
        }
        // Also mount unpacked maps/models/textures/sounds/music/ui/scripts if present
        if (fs::is_directory(dir / L"maps", ec) && fs::is_directory(dir / L"models", ec)) {
            vfs.mount_dir(dir);
        }
    };

    if (fs::is_regular_file(input_path, ec)) {
        std::string ext = shark::to_lower_ascii(input_path.extension().string());
        if (ext == ".zipfs" || ext == ".scs") {
            // Optional sibling data.zipfs mounted first (lower priority)
            fs::path sib_data = input_path.parent_path() / L"data.zipfs";
            if (sib_data != input_path && fs::is_regular_file(sib_data, ec)) {
                vfs.mount_zip(sib_data);
            }
            if (!vfs.mount_zip(input_path)) {
                err_reason = "Selected archive is not a valid ZIP/Prism3D archive: " + input_path.filename().string();
                return false;
            }
            retail_sha256 = shark::sha256_file(input_path);
        } else {
            // Player picked shark.exe or prism3d.exe — check its parent install folder
            try_mount_folder(input_path.parent_path());
        }
    } else if (fs::is_directory(input_path, ec)) {
        try_mount_folder(input_path);
    }

    // Validate Shark! Hunting the Great White (2001) content signatures
    auto gdt_files = vfs.list_prefix("maps");
    size_t gdt_count = 0;
    for (const auto& f : gdt_files) {
        if (shark::to_lower_ascii(f).size() >= 4 &&
            shark::to_lower_ascii(f).substr(f.size() - 4) == ".gdt") {
            ++gdt_count;
        }
    }
    auto shark_files = vfs.list_prefix("models/shark");
    size_t shark_pmd_count = 0;
    for (const auto& f : shark_files) {
        if (shark::to_lower_ascii(f).size() >= 4 &&
            shark::to_lower_ascii(f).substr(f.size() - 4) == ".pmd") {
            ++shark_pmd_count;
        }
    }

    if (gdt_count < 10 || shark_pmd_count < 5) {
        err_reason = "Not a valid Shark! Hunting the Great White (2001) copy (found " +
                     std::to_string(gdt_count) + " maps, " + std::to_string(shark_pmd_count) +
                     " shark models). Select shark_base.zipfs or your 2001 install folder.";
        return false;
    }

    if (retail_sha256.empty()) {
        // Compute deterministic tree fingerprint for unpacked retail directories
        shark::Sha256 h;
        for (const auto& f : vfs.list_prefix("")) {
            h.update(f);
            h.update("\n");
        }
        retail_sha256 = h.final_hex();
    }
    return true;
}

// ---------------------------------------------------------------------------
// Texture Recipe Processor
// ---------------------------------------------------------------------------
struct TexTask {
    std::string cache_relpath;
    std::string retail_source;
    std::string recipe;
    uint32_t orig_w = 0;
    uint32_t orig_h = 0;
    bool flip_green = false;
    std::string ui_element;
    int ui_overlay_index = -1;
    std::string level_key;
};

bool process_texture_task(const shark::VirtualFS& vfs, const fs::path& stage_dir, const TexTask& t) {
    if (t.recipe == "ui_menu_compose") {
        shark::ImageRGBA composed;
        if (!shark::compose_ui_menu_texture(vfs, t.retail_source, t.ui_element, t.ui_overlay_index,
                                            t.orig_w, t.orig_h, composed)) {
            return false;
        }
        return shark::save_png_file(stage_dir / fs::path(t.cache_relpath), composed, true);
    }

    // Resolve source image in VirtualFS (support .shd indirection or direct image path)
    std::string src_path = shark::normalize_vpath(t.retail_source);
    if (!vfs.exists(src_path)) {
        // Try common extensions or shader resolution
        std::string lo = shark::to_lower_ascii(src_path);
        if (lo.size() >= 4 && lo.substr(lo.size() - 4) == ".shd") {
            src_path = shark::resolve_shd_texture(vfs, src_path);
        } else {
            size_t dot = src_path.rfind('.');
            std::string stem = (dot != std::string::npos) ? src_path.substr(0, dot) : src_path;
            for (const char* ext : {".png", ".jpg", ".tga", ".bmp"}) {
                if (vfs.exists(stem + ext)) { src_path = stem + ext; break; }
            }
        }
    }
    if (src_path.empty() || !vfs.exists(src_path)) return false;

    auto bytes = vfs.read_bytes(src_path);
    std::string ext = shark::to_lower_ascii(fs::path(src_path).extension().string());
    shark::ImageRGBA img;
    if (!shark::decode_image_memory(bytes.data(), bytes.size(), ext, img)) return false;

    bool is_normal = (t.recipe.rfind("derive_normal", 0) == 0);
    bool is_ui = (t.recipe == "ui_raw" || t.recipe == "ui_menu_compose" || t.recipe == "ui_font_ext");

    // Extended bitmap font atlas (`ui_font_ext`): render all 27 exact cand75 digits/symbols into 256x512!
    if (t.recipe == "ui_font_ext") {
        auto ext_atlas = shark::build_extended_font_atlas(img, t.cache_relpath, t.orig_w, t.orig_h);
        return shark::save_png_file(stage_dir / fs::path(t.cache_relpath), ext_atlas, true);
    }

    // Stylized Gold Master 1920x1080 deep-ocean loading cards (`loading_from_mapicon`)
    if (t.recipe == "loading_from_mapicon") {
        auto card = shark::build_stylized_loading_card(img, t.level_key, t.orig_w, t.orig_h);
        return shark::save_png_file(stage_dir / fs::path(t.cache_relpath), card, false);
    }

    // Determine target resolution (clamped to orig_w x orig_h, max 2048, min source size)
    uint32_t dst_w = img.width;
    uint32_t dst_h = img.height;
    if (!is_ui) {
        if (t.orig_w > 0 && t.orig_h > 0) {
            dst_w = std::clamp<uint32_t>(t.orig_w, img.width, 2048);
            dst_h = std::clamp<uint32_t>(t.orig_h, img.height, 2048);
            // Cap upscale ratio at 4x to keep extraction fast & avoid over-bloat
            dst_w = std::min<uint32_t>(dst_w, std::min<uint32_t>(img.width * 4, 2048));
            dst_h = std::min<uint32_t>(dst_h, std::min<uint32_t>(img.height * 4, 2048));
        } else if (t.recipe == "albedo_upscale_4x" || t.recipe == "loading_from_mapicon") {
            dst_w = std::min<uint32_t>(img.width * 4, 2048);
            dst_h = std::min<uint32_t>(img.height * 4, 2048);
        }
    }

    if (img.has_meaningful_alpha()) {
        shark::bleed_alpha_edges(img, 4);
    }

    if (dst_w != img.width || dst_h != img.height) {
        img = shark::resize_lanczos3(img, dst_w, dst_h);
    }

    if (is_normal) {
        float fine = 2.0f, med = 1.1f, macro = 0.6f;
        if (t.recipe == "derive_normal_n23") { fine = 1.6f; med = 0.7f; macro = 0.3f; }
        else if (t.recipe == "derive_normal_n24") { fine = 2.2f; med = 1.0f; macro = 0.5f; }
        else if (t.recipe == "derive_normal_shark") { fine = 1.4f; med = 0.9f; macro = 0.4f; }
        shark::ImageRGBA nrm = shark::synthesize_multiscale_normal(img, fine, med, macro, t.flip_green);
        return shark::save_png_file(stage_dir / fs::path(t.cache_relpath), nrm, false);
    }

    if (t.recipe == "albedo_upscale_4x") {
        shark::apply_unsharp_mask(img, 0.42f);
        uint32_t seed = shark::crc32_bytes(reinterpret_cast<const uint8_t*>(t.cache_relpath.data()),
                                           t.cache_relpath.size());
        shark::add_deterministic_micro_grain(img, seed, 2.8f);
    } else if (t.recipe == "loading_from_mapicon") {
        shark::apply_unsharp_mask(img, 0.30f);
    }

    if (img.has_meaningful_alpha()) {
        shark::bleed_alpha_edges(img, 2);
    }
    return shark::save_png_file(stage_dir / fs::path(t.cache_relpath), img, img.has_meaningful_alpha());
}

// ---------------------------------------------------------------------------
// Parallel For Helper
// ---------------------------------------------------------------------------
template <typename Fn>
void parallel_for_progress(size_t count, double p_start, double p_end,
                           const std::string& label, Fn&& fn) {
    if (count == 0) return;
    unsigned int hw = std::thread::hardware_concurrency();
    unsigned int nthreads = std::clamp<unsigned int>(hw ? hw : 4, 1, 16);
    if (nthreads > count) nthreads = static_cast<unsigned int>(count);

    std::atomic<size_t> next_idx{0};
    std::atomic<size_t> done_cnt{0};
    std::atomic<size_t> last_reported{0};
    size_t step = std::max<size_t>(1, count / 16);

    std::vector<std::thread> workers;
    workers.reserve(nthreads);
    for (unsigned int t = 0; t < nthreads; ++t) {
        workers.emplace_back([&]() {
            // Initialize COM MTA cleanly on this worker thread (never call MFShutdown on worker threads!)
            HRESULT hr_com = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
            bool did_com = SUCCEEDED(hr_com);
            for (;;) {
                size_t i = next_idx.fetch_add(1);
                if (i >= count) break;
                fn(i);
                size_t d = done_cnt.fetch_add(1) + 1;
                size_t prev = last_reported.load();
                if (d == count || d >= prev + step) {
                    if (last_reported.compare_exchange_strong(prev, d)) {
                        double frac = double(d) / double(count);
                        double pct = p_start + (p_end - p_start) * frac;
                        emit_progress(pct, label + " (" + std::to_string(d) + "/" + std::to_string(count) + ")");
                    }
                }
            }
            if (did_com) CoUninitialize();
        });
    }
    for (auto& w : workers) w.join();
}

// ---------------------------------------------------------------------------
// Standalone fallback plan (when hydrator_manifest.json is not yet present —
// extracts core 2001 maps, sharks, weapons, props, audio, textures, and text!)
// ---------------------------------------------------------------------------
struct MeshTask {
    std::string cache_relpath;
    std::string retail_source;
    std::string recipe;
    float world_scale = 1.5f;
    std::vector<std::string> materials;
    bool complex_collision = true;
    int face_index = -1;
    std::string sky_face;
};

struct SkelTask {
    std::string cache_relpath;
    std::string retail_source;
    std::string recipe;
    std::vector<std::string> materials;
};

struct AudioTask {
    std::string cache_relpath;
    std::string retail_source;
};

void build_standalone_tasks(const shark::VirtualFS& vfs,
                            std::vector<TexTask>& texs,
                            std::vector<MeshTask>& meshes,
                            std::vector<SkelTask>& skels,
                            std::vector<AudioTask>& audios) {
    // 1. All audio (.mp3 & .wav) under sounds/ and music/
    for (const char* pfx : {"sounds", "music"}) {
        for (const auto& f : vfs.list_prefix(pfx)) {
            std::string ext = shark::to_lower_ascii(fs::path(f).extension().string());
            if (ext != ".mp3" && ext != ".wav") continue;
            std::string stem = fs::path(f).stem().string();
            for (char& c : stem) if (c == '-') c = '_';
            audios.push_back({"audio/" + stem + ".wav", f});
        }
    }
    // 2. All gameplay maps mesh.gdt + edge mirrors (skip empty flyby camera dummy)
    for (const auto& f : vfs.list_prefix("maps")) {
        if (shark::to_lower_ascii(fs::path(f).filename().string()) != "mesh.gdt") continue;
        std::string mname = fs::path(f).parent_path().filename().string();
        if (mname == "flyby") continue;
        bool is_sky = (mname.rfind("sky", 0) == 0);
        meshes.push_back({"meshes/map_" + mname + ".srmesh", f,
                          is_sky ? "gdt_skybox_face" : "gdt_terrain", 1.5f, {}, !is_sky, -1});
        if (!is_sky && mname != "map_ui" && mname != "profile" && mname != "sharkopedia") {
            meshes.push_back({"meshes/edgemirror_" + mname + ".srmesh", f,
                              "gdt_edge_mirror", 1.5f, {}, false, -1});
        }
    }
    // 3. All sharks (.pmd -> pmd_shark_rig16) + weapons/props
    for (const auto& f : vfs.list_prefix("models")) {
        std::string ext = shark::to_lower_ascii(fs::path(f).extension().string());
        if (ext != ".pmd") continue;
        std::string key = shark::sanitize_shader_key(f);
        if (f.rfind("models/shark/", 0) == 0) {
            skels.push_back({"skeletal_meshes/" + key + ".srskel", f, "pmd_shark_rig16",
                             {"Body", "Head", "Mouth", "Gum", "Teeth"}});
        } else if (f.rfind("models/smallfish/", 0) == 0 || f.rfind("models/players/", 0) == 0) {
            skels.push_back({"skeletal_meshes/" + key + ".srskel", f, "pmd_morph_root1", {}});
        } else {
            bool is_bang = (f.find("bangstick") != std::string::npos);
            meshes.push_back({"meshes/" + key + ".srmesh", f,
                              is_bang ? "pmd_weapon_smooth_cylinder" : "pmd_static", 1.0f, {}, true, -1});
        }
    }
    // 4. Sample / core textures under textures/ & ui/ (deduplicated by canonical key)
    std::set<std::string> seen_rel;
    for (const char* pfx : {"textures", "ui"}) {
        for (const auto& f : vfs.list_prefix(pfx)) {
            std::string ext = shark::to_lower_ascii(fs::path(f).extension().string());
            if (ext != ".png" && ext != ".jpg") continue;
            std::string key = shark::sanitize_shader_key(f);
            std::string rel = "textures/" + key + ".png";
            if (!seen_rel.insert(rel).second) continue;
            bool ui = (std::string(pfx) == "ui");
            texs.push_back({rel, f, ui ? "ui_raw" : "albedo_upscale_4x", 0, 0, false});
        }
    }
}

void load_tasks_from_manifest(const fs::path& manifest_path,
                              std::vector<TexTask>& texs,
                              std::vector<MeshTask>& meshes,
                              std::vector<SkelTask>& skels,
                              std::vector<AudioTask>& audios) {
    std::ifstream ifs(manifest_path, std::ios::binary);
    std::string raw((std::istreambuf_iterator<char>(ifs)), std::istreambuf_iterator<char>());
    shark::Json j = shark::Json::parse(raw);

    std::set<std::string> seen_tex, seen_mesh, seen_skel, seen_aud;

    for (const auto& e : j.get("textures").as_array()) {
        std::string rel = shark::normalize_vpath(e.get("cache_relpath").as_string());
        std::string src = shark::normalize_vpath(e.get("retail_source").as_string());
        if (rel.empty() || src.empty() || !seen_tex.insert(rel).second) continue;
        TexTask t;
        t.cache_relpath = rel;
        t.retail_source = src;
        t.recipe = e.get("recipe").as_string();
        if (t.recipe.empty()) t.recipe = "albedo_upscale_4x";
        t.orig_w = static_cast<uint32_t>(std::max(0, e.get("orig_width").as_int(0)));
        t.orig_h = static_cast<uint32_t>(std::max(0, e.get("orig_height").as_int(0)));
        t.flip_green = e.get("flip_green").as_bool(false);
        if (e.has("recipe_params")) {
            const auto& rp = e.get("recipe_params");
            t.ui_element = rp.get("element").as_string();
            t.ui_overlay_index = rp.get("overlay_index").as_int(-1);
            t.level_key = rp.get("level").as_string();
        }
        texs.push_back(std::move(t));
    }

    for (const auto& e : j.get("static_meshes").as_array()) {
        std::string rel = shark::normalize_vpath(e.get("cache_relpath").as_string());
        std::string src = shark::normalize_vpath(e.get("retail_source").as_string());
        if (rel.empty() || src.empty() || !seen_mesh.insert(rel).second) continue;
        MeshTask m;
        m.cache_relpath = rel;
        m.retail_source = src;
        m.recipe = e.get("recipe").as_string();
        if (m.recipe.empty()) m.recipe = (src.find(".gdt") != std::string::npos) ? "gdt_terrain" : "pmd_static";
        m.world_scale = static_cast<float>(e.get("world_scale").as_double(1.5));
        for (const auto& sm : e.get("static_materials").as_array()) {
            m.materials.push_back(sm.as_string());
        }
        std::string ctf = e.get("collision_trace_flag").as_string();
        m.complex_collision = (ctf.empty() || ctf == "CTF_UseComplexAsSimple");
        if (e.has("face_index")) m.face_index = e.get("face_index").as_int(-1);
        else if (e.has("recipe_params")) {
            const auto& rp = e.get("recipe_params");
            if (rp.has("face_index")) m.face_index = rp.get("face_index").as_int(-1);
            m.sky_face = rp.get("sky_face").as_string();
        }
        meshes.push_back(std::move(m));
    }

    for (const auto& e : j.get("skeletal_meshes").as_array()) {
        std::string rel = shark::normalize_vpath(e.get("cache_relpath").as_string());
        std::string src = shark::normalize_vpath(e.get("retail_source").as_string());
        if (rel.empty() || src.empty() || !seen_skel.insert(rel).second) continue;
        SkelTask s;
        s.cache_relpath = rel;
        s.retail_source = src;
        s.recipe = e.get("recipe").as_string();
        if (s.recipe.empty()) s.recipe = "pmd_shark_rig16";
        for (const auto& sm : e.get("materials").as_array()) {
            s.materials.push_back(sm.as_string());
        }
        skels.push_back(std::move(s));
    }

    for (const auto& e : j.get("sound_waves").as_array()) {
        std::string rel = shark::normalize_vpath(e.get("cache_relpath").as_string());
        std::string src = shark::normalize_vpath(e.get("retail_source").as_string());
        if (rel.empty() || src.empty() || !seen_aud.insert(rel).second) continue;
        audios.push_back({rel, src});
    }
}

} // namespace

int wmain(int argc, wchar_t** argv) {
    // Unbuffered stdout for real-time RecompLauncher progress bar updates
    std::setvbuf(stdout, nullptr, _IONBF, 0);

    CliArgs args;
    parse_args(argc, argv, args);

    // Step 1: Always clean up any leftover staging directories from cancelled/crashed prior runs
    cleanup_stale_staging(args.out_dir);

    std::string manifest_sha;
    std::error_code ec;
    if (!args.manifest_path.empty() && fs::is_regular_file(args.manifest_path, ec)) {
        try { manifest_sha = shark::sha256_file(args.manifest_path); } catch (...) {}
    }

    // Step 2: Fast already-built check (RecompLauncher update & keeps_copy compliance)
    if (!args.force && !args.dry_run && is_cache_current(args.out_dir, args.release_version, manifest_sha)) {
        emit_already_built();
        return 0;
    }

    emit_progress(0.03, "Validating Shark! (2001) installation...");

    // Step 3: Mount & validate user's legally owned 2001 copy
    shark::VirtualFS vfs;
    std::string retail_sha256;
    std::string err_reason;
    if (!mount_and_validate_retail(args.game_path, vfs, retail_sha256, err_reason)) {
        emit_wrong_input(err_reason);
        return 2;
    }

    if (args.dry_run) {
        emit_progress(1.0, "Validation OK (" + std::to_string(vfs.file_count()) + " retail files, sha256=" +
                           retail_sha256.substr(0, 12) + ")");
        return 0;
    }

    emit_progress(0.08, "Loading asset manifest...");

    std::vector<TexTask> tex_tasks;
    std::vector<MeshTask> mesh_tasks;
    std::vector<SkelTask> skel_tasks;
    std::vector<AudioTask> audio_tasks;

    try {
        if (!args.manifest_path.empty() && fs::is_regular_file(args.manifest_path, ec)) {
            load_tasks_from_manifest(args.manifest_path, tex_tasks, mesh_tasks, skel_tasks, audio_tasks);
        } else {
            build_standalone_tasks(vfs, tex_tasks, mesh_tasks, skel_tasks, audio_tasks);
        }
    } catch (const std::exception& ex) {
        std::printf("Error reading hydrator_manifest.json: %s\n", ex.what());
        return 1;
    }

    // Initialize process-wide COM MTA + Media Foundation + WIC factory ONCE on main thread
    // (guarantees zero worker-thread MFShutdown races and zero TLS teardown AVs!)
    shark::MediaFoundationScope global_mf;
    shark::init_global_wic();
    struct WicGuard { ~WicGuard() { shark::shutdown_global_wic(); } } wic_guard;

    // Step 4: Create isolated atomic staging directory
    fs::path stage_dir = args.out_dir.parent_path() / (args.out_dir.filename().wstring() + L".__staging");
    fs::remove_all(stage_dir, ec);
    fs::create_directories(stage_dir / L"textures", ec);
    fs::create_directories(stage_dir / L"meshes", ec);
    fs::create_directories(stage_dir / L"skeletal_meshes", ec);
    fs::create_directories(stage_dir / L"audio", ec);
    fs::create_directories(stage_dir / L"text", ec);

    // Step 5: Parallel texture extraction & Gold Master parity enhancement
    std::atomic<uint32_t> ok_tex{0}, fail_tex{0};
    parallel_for_progress(tex_tasks.size(), 0.10, 0.68, "Extracting & enhancing 2001 textures", [&](size_t i) {
        try {
            if (process_texture_task(vfs, stage_dir, tex_tasks[i])) ok_tex.fetch_add(1);
            else fail_tex.fetch_add(1);
        } catch (...) {
            fail_tex.fetch_add(1);
        }
    });

    // Step 6: Parallel static mesh extraction (.gdt & .pmd -> SRM1 .srmesh)
    std::atomic<uint32_t> ok_mesh{0}, fail_mesh{0};
    parallel_for_progress(mesh_tasks.size(), 0.68, 0.82, "Converting 2001 level & prop meshes", [&](size_t i) {
        const auto& mt = mesh_tasks[i];
        try {
            shark::SrMeshData m;
            if (mt.recipe == "gdt_edge_mirror") {
                auto terr = shark::build_gdt_mesh(vfs, mt.retail_source, mt.world_scale, {}, "gdt_terrain", false);
                m = shark::build_edge_mirror_mesh(terr);
            } else if (mt.recipe == "gdt_skybox_face") {
                m = shark::build_gdt_mesh(vfs, mt.retail_source, mt.world_scale, mt.materials, mt.recipe, false, mt.sky_face);
            } else if (mt.recipe.rfind("gdt_", 0) == 0) {
                m = shark::build_gdt_mesh(vfs, mt.retail_source, mt.world_scale, mt.materials, mt.recipe, mt.complex_collision);
            } else {
                bool smooth_cyl = (mt.recipe == "pmd_weapon_smooth_cylinder");
                float pmd_scale = mt.world_scale;
                // Gold Master s1_import imported raw-cm weapon GLBs through UE Interchange (x100),
                // which BP_Diver::GunMesh (0.0045) & BP_Spear::Mesh (0.01) undo at runtime!
                if (mt.cache_relpath.rfind("meshes/weapon_", 0) == 0 && pmd_scale < 10.0f) {
                    pmd_scale *= 100.0f;
                }
                m = shark::build_pmd_static_mesh(vfs, mt.retail_source, pmd_scale, mt.materials, smooth_cyl, mt.complex_collision);
            }
            if (shark::write_srmesh_file(stage_dir / fs::path(mt.cache_relpath), m)) ok_mesh.fetch_add(1);
            else fail_mesh.fetch_add(1);
        } catch (...) {
            fail_mesh.fetch_add(1);
        }
    });

    // Step 7: Parallel skeletal mesh extraction (sharks 16-bone rig & morph meshes -> SRS1 .srskel)
    std::atomic<uint32_t> ok_skel{0}, fail_skel{0};
    parallel_for_progress(skel_tasks.size(), 0.82, 0.89, "Rigging 2001 shark & fauna skeletons", [&](size_t i) {
        const auto& st = skel_tasks[i];
        try {
            auto sk = shark::build_pmd_skeletal_mesh(vfs, st.retail_source, st.recipe, st.materials, 1.0f);
            if (shark::write_srskel_file(stage_dir / fs::path(st.cache_relpath), sk)) ok_skel.fetch_add(1);
            else fail_skel.fetch_add(1);
        } catch (...) {
            fail_skel.fetch_add(1);
        }
    });

    // Step 8: Parallel audio decode (2001 MP3/WAV -> 16-bit PCM WAV via Windows Media Foundation)
    std::atomic<uint32_t> ok_aud{0}, fail_aud{0};
    parallel_for_progress(audio_tasks.size(), 0.89, 0.95, "Decoding 2001 audio to PCM WAV", [&](size_t i) {
        const auto& at = audio_tasks[i];
        try {
            if (!vfs.exists(at.retail_source)) { fail_aud.fetch_add(1); return; }
            auto raw = vfs.read_bytes(at.retail_source);
            std::string ext = shark::to_lower_ascii(fs::path(at.retail_source).extension().string());
            shark::PcmAudio pcm;
            if (shark::decode_audio_to_pcm(raw.data(), raw.size(), ext, pcm) &&
                shark::write_pcm_wav_file(stage_dir / fs::path(at.cache_relpath), pcm)) {
                ok_aud.fetch_add(1);
            } else {
                fail_aud.fetch_add(1);
            }
        } catch (...) {
            fail_aud.fetch_add(1);
        }
    });

    // Step 9: Retail text & game data tables
    emit_progress(0.96, "Extracting 2001 species, mission & UI tables...");
    try {
        shark::extract_retail_text_tables(vfs, stage_dir / L"text");
    } catch (const std::exception& ex) {
        std::printf("Error extracting retail text tables: %s\n", ex.what());
        fs::remove_all(stage_dir, ec);
        return 1;
    }

    // Step 10: Write cache_manifest.json LAST inside staging, then atomically swap into retail_cache
    emit_progress(0.98, "Finalizing local asset cache...");
    shark::Json manifest;
    manifest["contract_version"] = kContractVersion;
    manifest["release_version"] = args.release_version;
    manifest["retail_sha256"] = retail_sha256;
    manifest["extractor_version"] = kExtractorVersion;
    if (!manifest_sha.empty()) manifest["hydrator_manifest_sha256"] = manifest_sha;
    manifest["generated_utc"] = utc_now_iso8601();
    shark::Json counts;
    counts["textures"] = static_cast<int>(ok_tex.load());
    counts["meshes"] = static_cast<int>(ok_mesh.load());
    counts["skeletal_meshes"] = static_cast<int>(ok_skel.load());
    counts["audio"] = static_cast<int>(ok_aud.load());
    counts["text"] = 5;
    counts["failed_textures"] = static_cast<int>(fail_tex.load());
    counts["failed_meshes"] = static_cast<int>(fail_mesh.load());
    counts["failed_skeletal_meshes"] = static_cast<int>(fail_skel.load());
    counts["failed_audio"] = static_cast<int>(fail_aud.load());
    manifest["counts"] = std::move(counts);
    manifest["complete"] = true;

    {
        std::ofstream ofs(stage_dir / L"cache_manifest.json", std::ios::binary);
        ofs << manifest.dump(2);
        if (!ofs.good()) {
            std::printf("Error: failed writing cache_manifest.json (disk full or permission denied).\n");
            fs::remove_all(stage_dir, ec);
            return 1;
        }
    }

    // Atomic directory swap (with retry loop for Windows Defender handle resilience)
    fs::path old_dir = args.out_dir.parent_path() / (args.out_dir.filename().wstring() + L".__old");
    fs::remove_all(old_dir, ec);
    if (fs::exists(args.out_dir, ec)) {
        if (!rename_with_retry(args.out_dir, old_dir, ec)) {
            std::printf("Error: could not replace existing retail_cache (%s). Close the game and retry.\n",
                        ec.message().c_str());
            fs::remove_all(stage_dir, ec);
            return 1;
        }
    }
    if (!rename_with_retry(stage_dir, args.out_dir, ec)) {
        // Roll back old_dir if swap failed
        std::error_code rb_ec;
        if (fs::exists(old_dir, rb_ec)) rename_with_retry(old_dir, args.out_dir, rb_ec);
        std::printf("Error: could not finalize retail_cache directory (%s).\n", ec.message().c_str());
        return 1;
    }
    fs::remove_all(old_dir, ec);

    // Explicitly tear down WIC before global_mf calls MFShutdown() / CoUninitialize()
    shark::shutdown_global_wic();

    emit_progress(1.00, "Extraction complete");
    return 0;
}
