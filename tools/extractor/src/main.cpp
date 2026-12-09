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
#include "iso_reader.h"
#include "json_mini.h"
#include "image_codec.h"
#include "shark_tex.h"
#include "audio_codec.h"
#include "prism3d_parsers.h"
#include "mesh_builders_v2.h"
#include "ui_compositor.h"
#include "font_and_load.h"

namespace fs = std::filesystem;

static constexpr const char* kContractVersion  = "1.0.0";
static constexpr const char* kExtractorVersion = "1.0.7";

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

// Retry-resilient directory rename (handles transient Windows Defender / Search Indexer locks up to ~10s)
bool rename_with_retry(const fs::path& from, const fs::path& to, std::error_code& out_ec, int max_attempts = 80) {
    for (int attempt = 0; attempt < max_attempts; ++attempt) {
        out_ec.clear();
        fs::rename(from, to, out_ec);
        if (!out_ec) return true;
        std::this_thread::sleep_for(std::chrono::milliseconds(125));
    }
    return false;
}

// Fallback commit when Defender holds a directory handle on stage_dir:
// recursively moves/copies every file into out_dir, writing cache_manifest.json VERY LAST.
bool commit_stage_fallback(const fs::path& stage_dir, const fs::path& out_dir,
                           const std::string& manifest_json, std::error_code& out_ec) {
    out_ec.clear();
    fs::create_directories(out_dir, out_ec);
    if (out_ec) return false;

    for (auto it = fs::recursive_directory_iterator(stage_dir, out_ec);
         !out_ec && it != fs::recursive_directory_iterator(); ++it) {
        std::error_code rel_ec;
        fs::path rel = fs::relative(it->path(), stage_dir, rel_ec);
        if (rel_ec || rel.empty()) continue;
        if (rel.filename() == L"cache_manifest.json") continue;
        fs::path dst = out_dir / rel;
        if (it->is_directory(rel_ec)) {
            fs::create_directories(dst, rel_ec);
            continue;
        }
        if (!it->is_regular_file(rel_ec)) continue;
        fs::create_directories(dst.parent_path(), rel_ec);
        bool moved = false;
        for (int a = 0; a < 8; ++a) {
            std::error_code mec;
            fs::remove(dst, mec);
            mec.clear();
            fs::rename(it->path(), dst, mec);
            if (!mec) { moved = true; break; }
            std::this_thread::sleep_for(std::chrono::milliseconds(50));
        }
        if (!moved) {
            std::error_code cec;
            fs::copy_file(it->path(), dst, fs::copy_options::overwrite_existing, cec);
            if (cec) { out_ec = cec; return false; }
        }
    }
    if (out_ec) return false;

    // Write cache_manifest.json LAST so cache is never considered complete until every file is in place
    std::ofstream ofs(out_dir / L"cache_manifest.json", std::ios::binary);
    ofs << manifest_json;
    if (!ofs.good()) {
        out_ec = std::make_error_code(std::errc::io_error);
        return false;
    }
    std::error_code clean_ec;
    fs::remove_all(stage_dir, clean_ec);
    return true;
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
        else if (!arg.empty() && arg[0] != L'-' && a.game_path.empty()) {
            // Bare positional path (e.g. drag-and-drop Shark!.iso onto shark_extract.exe)
            a.game_path = fs::path(arg);
        }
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
        if (j.get("extractor_version").as_string() != kExtractorVersion) return false;
        if (j.get("release_version").as_string() != release_ver) return false;
        if (!manifest_sha.empty() && j.get("hydrator_manifest_sha256").as_string() != manifest_sha) return false;
        // Sanity check that key output directories/files exist
        if (!fs::is_regular_file(out_dir / L"text" / L"species.json", ec)) return false;
        return true;
    } catch (...) {
        return false;
    }
}

// Detect common wrapper folder prefix (e.g. "Shark (2001)/maps/..." -> "Shark (2001)")
std::string detect_unpacked_prefix(const std::vector<std::string>& paths) {
    std::map<std::string, std::pair<bool, bool>> dir_flags; // prefix -> (has_maps_gdt, has_shark_pmd)
    for (const auto& raw : paths) {
        std::string lo = shark::to_lower_ascii(shark::normalize_vpath(raw));
        size_t mp = lo.find("maps/");
        if (mp != std::string::npos && (mp == 0 || lo[mp - 1] == '/') &&
            lo.size() >= 4 && lo.substr(lo.size() - 4) == ".gdt") {
            std::string pfx = (mp > 0) ? lo.substr(0, mp - 1) : "";
            dir_flags[pfx].first = true;
        }
        size_t sp = lo.find("models/shark/");
        if (sp != std::string::npos && (sp == 0 || lo[sp - 1] == '/') &&
            lo.size() >= 4 && lo.substr(lo.size() - 4) == ".pmd") {
            std::string pfx = (sp > 0) ? lo.substr(0, sp - 1) : "";
            dir_flags[pfx].second = true;
        }
    }
    for (const auto& [pfx, fl] : dir_flags) {
        if (fl.first && fl.second) return pfx;
    }
    return "__NONE__";
}

bool has_valid_retail_signatures(const shark::VirtualFS& vfs, size_t& gdt_count, size_t& shark_pmd_count) {
    gdt_count = 0;
    for (const auto& f : vfs.list_prefix("maps")) {
        std::string lo = shark::to_lower_ascii(f);
        if (lo.size() >= 4 && lo.substr(lo.size() - 4) == ".gdt") ++gdt_count;
    }
    shark_pmd_count = 0;
    for (const auto& f : vfs.list_prefix("models/shark")) {
        std::string lo = shark::to_lower_ascii(f);
        if (lo.size() >= 4 && lo.substr(lo.size() - 4) == ".pmd") ++shark_pmd_count;
    }
    return (gdt_count >= 10 && shark_pmd_count >= 5);
}

int retail_archive_rank(const std::string& filename_lower) {
    if (filename_lower == "shark_base.zipfs" || filename_lower == "base.scs") return 2;
    if (filename_lower == "data.zipfs") return 0;
    return 1;
}

// Forward decl: mount 2001 retail content from an opened IsoArchive (ISO-9660 / Joliet / raw 2352)
bool mount_from_iso(std::shared_ptr<shark::IsoArchive> iso, shark::VirtualFS& vfs, int depth = 0);

// Mount 2001 retail content from an opened ZipArchive (direct zipfs/scs, nested zipfs/scs, nested .iso, or zipped unpacked dir)
bool mount_from_zip(std::unique_ptr<shark::ZipArchive> za, const fs::path& label,
                    shark::VirtualFS& vfs, int depth = 0) {
    if (!za || depth > 3) return false;

    // Case 1: Direct retail archive (maps/*.gdt + models/shark/*.pmd at root or inside wrapper folder)
    std::vector<std::string> names;
    names.reserve(za->entries().size());
    for (const auto& ze : za->entries()) names.push_back(ze.name);
    std::string pfx = detect_unpacked_prefix(names);
    if (pfx != "__NONE__") {
        return vfs.mount_zip_archive(std::move(za), label, pfx);
    }

    // Case 2: Outer .zip wrapping shark_base.zipfs / data.zipfs / base.scs
    std::vector<shark::ZipEntry> inner_zipfs;
    std::vector<shark::ZipEntry> inner_isos;
    for (const auto& ze : za->entries()) {
        std::string ext = shark::to_lower_ascii(fs::path(ze.name).extension().string());
        if (ext == ".zipfs" || ext == ".scs") {
            inner_zipfs.push_back(ze);
        } else if ((ext == ".iso" || ext == ".bin" || ext == ".img") && ze.uncomp_size > (20ULL << 20)) {
            inner_isos.push_back(ze);
        }
    }

    if (!inner_zipfs.empty()) {
        std::sort(inner_zipfs.begin(), inner_zipfs.end(), [](const shark::ZipEntry& a, const shark::ZipEntry& b) {
            return retail_archive_rank(shark::to_lower_ascii(fs::path(a.name).filename().string())) <
                   retail_archive_rank(shark::to_lower_ascii(fs::path(b.name).filename().string()));
        });
        bool any = false;
        for (const auto& ze : inner_zipfs) {
            try {
                auto bytes = za->read_entry(ze);
                if (vfs.mount_zip_memory(std::move(bytes), ze.name)) any = true;
            } catch (...) {}
        }
        if (any) return true;
    }

    // Case 3: Outer .zip wrapping Shark!.iso
    for (const auto& ze : inner_isos) {
        try {
            auto bytes = za->read_entry(ze);
            auto iso = std::make_shared<shark::IsoArchive>();
            if (iso->open_memory(std::move(bytes), ze.name)) {
                if (mount_from_iso(iso, vfs, depth + 1)) return true;
            }
        } catch (...) {}
    }
    return false;
}

bool mount_from_iso(std::shared_ptr<shark::IsoArchive> iso, shark::VirtualFS& vfs, int depth) {
    if (!iso || depth > 3) return false;

    // 1. Look for shark_base.zipfs / data.zipfs / base.scs (or large PKZIP-magic file on 8.3 ISO-9660 Level 1!)
    std::vector<shark::IsoEntry> zipfs_entries;
    std::vector<shark::IsoEntry> outer_zips;
    std::vector<std::string> all_names;
    all_names.reserve(iso->entries().size());

    for (const auto& e : iso->entries()) {
        all_names.push_back(e.name);
        std::string fname_lo = shark::to_lower_ascii(fs::path(e.name).filename().string());
        if (fname_lo == "setup.bmp" || fname_lo == "background.bmp" || fname_lo == "backgr~1.bmp") {
            shark::IsoEntry copy_e = e;
            vfs.mount_custom_file("__retail_splash/" + fname_lo, [iso, copy_e]() { return iso->read_entry(copy_e); });
        }
        std::string ext = shark::to_lower_ascii(fs::path(e.name).extension().string());
        if (ext == ".zipfs" || ext == ".scs") {
            zipfs_entries.push_back(e);
        } else if (ext == ".zip" && e.size > (1ULL << 20)) {
            outer_zips.push_back(e);
        } else if (e.size > (10ULL << 20)) {
            // Probe PKZIP magic for 8.3-truncated ISO-9660 Level 1 CDs (e.g. SHARK_BA.ZIP / SHARK_BA.Z00)
            auto pfx = iso->read_prefix(e, 4);
            if (pfx.size() == 4 && pfx[0] == 0x50 && pfx[1] == 0x4B && pfx[2] == 0x03 && pfx[3] == 0x04) {
                zipfs_entries.push_back(e);
            }
        }
    }

    if (!zipfs_entries.empty()) {
        std::sort(zipfs_entries.begin(), zipfs_entries.end(), [](const shark::IsoEntry& a, const shark::IsoEntry& b) {
            int ra = retail_archive_rank(shark::to_lower_ascii(fs::path(a.name).filename().string()));
            int rb = retail_archive_rank(shark::to_lower_ascii(fs::path(b.name).filename().string()));
            if (ra != rb) return ra < rb;
            return a.size < b.size;
        });
        bool any = false;
        for (const auto& e : zipfs_entries) {
            uint64_t off = 0, sz = 0;
            if (iso->can_direct_slice(e, off, sz)) {
                // Zero-copy streaming straight from the 2048B-sector .iso on disk!
                if (vfs.mount_zip_slice(iso->path(), off, sz, fs::path(e.name))) {
                    any = true;
                    continue;
                }
            }
            try {
                auto bytes = iso->read_entry(e);
                if (vfs.mount_zip_memory(std::move(bytes), e.name)) any = true;
            } catch (...) {}
        }
        if (any) return true;
    }

    // 2. Check for unpacked maps/*.gdt + models/shark/*.pmd directly inside the ISO
    std::string pfx = detect_unpacked_prefix(all_names);
    if (pfx != "__NONE__") {
        std::string lo_pfx = pfx.empty() ? "" : (pfx + "/");
        for (const auto& e : iso->entries()) {
            std::string rel = e.name;
            if (!lo_pfx.empty()) {
                std::string lo = shark::to_lower_ascii(rel);
                if (lo.rfind(lo_pfx, 0) != 0) continue;
                rel = rel.substr(lo_pfx.size());
                if (rel.empty()) continue;
            }
            shark::IsoEntry copy_e = e;
            vfs.mount_custom_file(rel, [iso, copy_e]() { return iso->read_entry(copy_e); });
        }
        return true;
    }

    // 3. Check for a nested .zip inside the ISO
    for (const auto& e : outer_zips) {
        try {
            auto za = std::make_unique<shark::ZipArchive>();
            uint64_t off = 0, sz = 0;
            bool ok = false;
            if (iso->can_direct_slice(e, off, sz)) {
                ok = za->open(iso->path(), off, sz);
            } else {
                ok = za->open_memory(iso->read_entry(e), e.name);
            }
            if (ok && mount_from_zip(std::move(za), fs::path(e.name), vfs, depth + 1)) return true;
        } catch (...) {}
    }

    return false;
}

// Mount & validate user's 2001 Shark! Hunting the Great White copy
// Supports: Shark!.iso (ISO-9660/Joliet/2352), shark_base.zipfs, base.scs, nested .zip, or 2001 install folder
bool mount_and_validate_retail(const fs::path& input_path, shark::VirtualFS& vfs,
                               std::string& retail_sha256, std::string& err_reason) {
    std::error_code ec;
    if (input_path.empty()) {
        err_reason = "No Shark! (2001) game copy found. Paste Shark!.iso (or shark_base.zipfs) next to the game, or select it in the launcher.";
        return false;
    }
    if (!fs::exists(input_path, ec)) {
        err_reason = "Selected path does not exist: " + utf8_from_wide(input_path.wstring());
        return false;
    }

    auto try_mount_file = [&](const fs::path& fp) -> bool {
        std::string ext = shark::to_lower_ascii(fp.extension().string());
        if (ext == ".iso" || ext == ".bin" || ext == ".img") {
            auto iso = std::make_shared<shark::IsoArchive>();
            if (!iso->open(fp)) {
                err_reason = "Selected ISO image is not a valid ISO-9660/Joliet disc image: " + fp.filename().string();
                return false;
            }
            if (!mount_from_iso(iso, vfs, 0)) {
                err_reason = "ISO image does not contain Shark! (2001) retail assets (shark_base.zipfs or maps/models): " + fp.filename().string();
                return false;
            }
            retail_sha256 = shark::sha256_file(fp);
            return true;
        }
        if (ext == ".zipfs" || ext == ".scs") {
            // Optional sibling data.zipfs mounted first (lower priority)
            fs::path sib_data = fp.parent_path() / L"data.zipfs";
            if (sib_data != fp && fs::is_regular_file(sib_data, ec)) {
                vfs.mount_zip(sib_data);
            }
            // Optional sibling original 2001 splash BMPs (SETUP.BMP / background.bmp)
            for (const wchar_t* sname : {L"SETUP.BMP", L"setup.bmp", L"background.bmp", L"BACKGROUND.BMP"}) {
                fs::path sbmp = fp.parent_path() / sname;
                if (fs::is_regular_file(sbmp, ec)) {
                    std::string key = "__retail_splash/" + shark::to_lower_ascii(sbmp.filename().string());
                    vfs.mount_custom_file(key, [sbmp]() {
                        std::ifstream ifs(sbmp, std::ios::binary | std::ios::ate);
                        if (!ifs) return std::vector<uint8_t>{};
                        std::streamsize sz = ifs.tellg();
                        if (sz <= 0 || sz > (32 << 20)) return std::vector<uint8_t>{};
                        std::vector<uint8_t> buf(static_cast<size_t>(sz));
                        ifs.seekg(0);
                        ifs.read(reinterpret_cast<char*>(buf.data()), sz);
                        return buf;
                    });
                }
            }
            if (!vfs.mount_zip(fp)) {
                err_reason = "Selected archive is not a valid ZIP/Prism3D archive: " + fp.filename().string();
                return false;
            }
            retail_sha256 = shark::sha256_file(fp);
            return true;
        }
        if (ext == ".zip") {
            auto za = std::make_unique<shark::ZipArchive>();
            if (!za->open(fp) || !mount_from_zip(std::move(za), fp, vfs, 0)) {
                err_reason = "Selected .zip does not contain Shark! (2001) assets (Shark!.iso, shark_base.zipfs, or maps/models): " + fp.filename().string();
                return false;
            }
            retail_sha256 = shark::sha256_file(fp);
            return true;
        }
        return false;
    };

    auto try_mount_folder = [&](const fs::path& dir) {
        std::vector<fs::path> search_dirs = {
            dir, dir / L"data", dir / L"game", dir / L"Shark", dir / L"SHARK"
        };
        // Also check 1-level child folders (e.g. extracted retail folder)
        for (const auto& e : fs::directory_iterator(dir, ec)) {
            if (e.is_directory(ec)) {
                std::string dn = shark::to_lower_ascii(e.path().filename().string());
                if (dn != "retail_cache" && dn != "sharkremake" && dn != "engine") {
                    search_dirs.push_back(e.path());
                }
            }
        }
        std::vector<fs::path> archives;
        std::vector<fs::path> isos;
        for (const auto& sd : search_dirs) {
            if (!fs::is_directory(sd, ec)) continue;
            for (const auto& e : fs::directory_iterator(sd, ec)) {
                if (!e.is_regular_file(ec)) continue;
                std::string fn_lo = shark::to_lower_ascii(e.path().filename().string());
                if (fn_lo == "setup.bmp" || fn_lo == "background.bmp" || fn_lo == "backgr~1.bmp") {
                    fs::path sbmp = e.path();
                    vfs.mount_custom_file("__retail_splash/" + fn_lo, [sbmp]() {
                        std::ifstream ifs(sbmp, std::ios::binary | std::ios::ate);
                        if (!ifs) return std::vector<uint8_t>{};
                        std::streamsize sz = ifs.tellg();
                        if (sz <= 0 || sz > (32 << 20)) return std::vector<uint8_t>{};
                        std::vector<uint8_t> buf(static_cast<size_t>(sz));
                        ifs.seekg(0);
                        ifs.read(reinterpret_cast<char*>(buf.data()), sz);
                        return buf;
                    });
                }
                std::string ext = shark::to_lower_ascii(e.path().extension().string());
                if (ext == ".zipfs" || ext == ".scs") archives.push_back(e.path());
                else if (ext == ".iso" || ext == ".bin" || ext == ".img") isos.push_back(e.path());
            }
        }
        // Order: data.zipfs first (so shark_base.zipfs overrides it), then shark_base.zipfs / base.scs last
        std::sort(archives.begin(), archives.end(), [](const fs::path& a, const fs::path& b) {
            return retail_archive_rank(shark::to_lower_ascii(a.filename().string())) <
                   retail_archive_rank(shark::to_lower_ascii(b.filename().string()));
        });

        for (const auto& ar : archives) {
            if (vfs.mount_zip(ar)) {
                std::string fn = shark::to_lower_ascii(ar.filename().string());
                if (fn == "shark_base.zipfs" || fn == "base.scs" || retail_sha256.empty()) {
                    retail_sha256 = shark::sha256_file(ar);
                }
            }
        }
        // If no .zipfs/.scs found, try any .iso inside the folder
        if (archives.empty() && !isos.empty()) {
            std::sort(isos.begin(), isos.end(), [](const fs::path& a, const fs::path& b) {
                bool sa = shark::to_lower_ascii(a.filename().string()).find("shark") != std::string::npos;
                bool sb = shark::to_lower_ascii(b.filename().string()).find("shark") != std::string::npos;
                if (sa != sb) return sa > sb;
                return a.filename().wstring() < b.filename().wstring();
            });
            for (const auto& iso_p : isos) {
                if (try_mount_file(iso_p)) break;
            }
        }
        // Also mount unpacked maps/models/textures if present
        if (fs::is_directory(dir / L"maps", ec) && fs::is_directory(dir / L"models", ec)) {
            vfs.mount_dir(dir);
        }
    };

    if (fs::is_regular_file(input_path, ec)) {
        std::string ext = shark::to_lower_ascii(input_path.extension().string());
        if (ext == ".iso" || ext == ".bin" || ext == ".img" || ext == ".zipfs" || ext == ".scs" || ext == ".zip") {
            if (!try_mount_file(input_path)) return false;
        } else {
            // Player picked shark.exe or prism3d.exe — check its parent install folder
            try_mount_folder(input_path.parent_path());
        }
    } else if (fs::is_directory(input_path, ec)) {
        try_mount_folder(input_path);
    }

    // Validate Shark! Hunting the Great White (2001) content signatures
    size_t gdt_count = 0, shark_pmd_count = 0;
    if (!has_valid_retail_signatures(vfs, gdt_count, shark_pmd_count)) {
        err_reason = "Not a valid Shark! Hunting the Great White (2001) copy (found " +
                     std::to_string(gdt_count) + " maps, " + std::to_string(shark_pmd_count) +
                     " shark models). Select Shark!.iso, shark_base.zipfs, or your 2001 install folder.";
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

// Auto-discover pasted Shark!.iso / shark_base.zipfs / base.scs / .zip when --game is omitted
bool auto_discover_and_mount(const CliArgs& args, shark::VirtualFS& vfs,
                             std::string& retail_sha256, std::string& err_reason) {
    std::error_code ec;
    std::vector<fs::path> roots;
    auto add_root = [&](const fs::path& p) {
        if (p.empty() || !fs::is_directory(p, ec)) return;
        fs::path c = fs::weakly_canonical(p, ec);
        if (c.empty()) c = p;
        for (const auto& ex : roots) {
            if (ex == c) return;
        }
        roots.push_back(c);
    };
    add_root(args.install_dir);
    add_root(get_exe_dir());
    add_root(args.data_dir);
    add_root(fs::current_path(ec));

    std::vector<fs::path> candidates;
    for (const auto& root : roots) {
        std::vector<fs::path> isos, zipfs_cands, zips, subdirs;
        for (const auto& e : fs::directory_iterator(root, ec)) {
            if (e.is_regular_file(ec)) {
                std::string fn = shark::to_lower_ascii(e.path().filename().string());
                std::string ext = shark::to_lower_ascii(e.path().extension().string());
                if (ext == ".iso" || ext == ".bin" || ext == ".img") {
                    isos.push_back(e.path());
                } else if ((ext == ".zipfs" || ext == ".scs") && fn != "data.zipfs") {
                    zipfs_cands.push_back(e.path());
                } else if (ext == ".zip" && fn.find("shark-remake-") == std::string::npos &&
                           fn.find("shark_remake") == std::string::npos) {
                    zips.push_back(e.path());
                }
            } else if (e.is_directory(ec)) {
                std::string dn = shark::to_lower_ascii(e.path().filename().string());
                if (dn != "retail_cache" && dn != "sharkremake" && dn != "engine" && dn != "logs" && dn != "saved") {
                    if (fs::is_regular_file(e.path() / L"shark_base.zipfs", ec) ||
                        fs::is_regular_file(e.path() / L"base.scs", ec) ||
                        (fs::is_directory(e.path() / L"maps", ec) && fs::is_directory(e.path() / L"models", ec))) {
                        subdirs.push_back(e.path());
                    }
                }
            }
        }
        auto sort_shark_first = [](std::vector<fs::path>& v) {
            std::sort(v.begin(), v.end(), [](const fs::path& a, const fs::path& b) {
                bool sa = shark::to_lower_ascii(a.filename().string()).find("shark") != std::string::npos;
                bool sb = shark::to_lower_ascii(b.filename().string()).find("shark") != std::string::npos;
                if (sa != sb) return sa > sb;
                return a.filename().wstring() < b.filename().wstring();
            });
        };
        sort_shark_first(isos);
        sort_shark_first(zipfs_cands);
        sort_shark_first(zips);
        for (auto& p : isos) candidates.push_back(std::move(p));
        for (auto& p : zipfs_cands) candidates.push_back(std::move(p));
        for (auto& p : zips) candidates.push_back(std::move(p));
        for (auto& p : subdirs) candidates.push_back(std::move(p));
    }

    for (const auto& cand : candidates) {
        shark::VirtualFS trial_vfs;
        std::string trial_sha, trial_err;
        if (mount_and_validate_retail(cand, trial_vfs, trial_sha, trial_err)) {
            vfs = std::move(trial_vfs);
            retail_sha256 = std::move(trial_sha);
            return true;
        }
    }

    err_reason = "No Shark! (2001) game copy found. Paste Shark!.iso (or shark_base.zipfs) next to Setup_and_Play.bat, or select it in the launcher.";
    return false;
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
    std::string shark_species;
    std::string shark_region;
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
        auto card = shark::build_stylized_loading_card(vfs, img, t.level_key, t.orig_w, t.orig_h);
        return shark::save_png_file(stage_dir / fs::path(t.cache_relpath), card, false);
    }

    // Detect California Beach signs/billboard/Cessna & tiled terrain surfaces (`[03]`, `[10]`, `[12]`, `R2`)
    std::string rel_lo = shark::to_lower_ascii(t.cache_relpath);
    std::string src_lo = shark::to_lower_ascii(src_path);
    bool is_caution1  = (rel_lo.find("caution1") != std::string::npos || src_lo.find("caution1") != std::string::npos);
    bool is_bilboard1 = (rel_lo.find("bilboard1") != std::string::npos || src_lo.find("bilboard1") != std::string::npos);
    bool is_cessna    = (rel_lo.find("cessna") != std::string::npos || src_lo.find("cessna") != std::string::npos);
    bool is_flipped_sign = (is_caution1 || is_bilboard1);

    // Determine target resolution: honor orig_w x orig_h cleanly up to 2048px (min source size)
    uint32_t dst_w = img.width;
    uint32_t dst_h = img.height;
    if (!is_ui) {
        if (is_caution1) {
            dst_w = 1024;
            dst_h = 1024;
        } else if (is_bilboard1) {
            // Preserve exact 2:1 aspect ratio for Amity Island Regatta billboard ([12])!
            dst_w = 2048;
            dst_h = 1024;
        } else if (is_cessna) {
            // Crisp 1024x1024 fuselage & trailing banner for BP_FidFlyer / SK_Cessna (R2)!
            dst_w = std::max<uint32_t>(1024, std::min<uint32_t>(t.orig_w ? t.orig_w : 1024, 2048));
            dst_h = std::max<uint32_t>(1024, std::min<uint32_t>(t.orig_h ? t.orig_h : 1024, 2048));
        } else if (t.orig_w > 0 && t.orig_h > 0) {
            dst_w = std::clamp<uint32_t>(t.orig_w, img.width, 2048);
            dst_h = std::clamp<uint32_t>(t.orig_h, img.height, 2048);
        } else if (t.recipe == "albedo_upscale_4x" || t.recipe == "loading_from_mapicon") {
            dst_w = std::min<uint32_t>(img.width * 4, 2048);
            dst_h = std::min<uint32_t>(img.height * 4, 2048);
        }
    }

    // Periodic tile wrapping ONLY on opaque repeating terrain/rock/sand/brush textures ([03]) —
    // never on UI, skyboxes, signs, sharks, props, or alpha cutouts!
    bool is_tiled_surface = (!is_ui && !is_flipped_sign && !is_cessna &&
                             !img.has_meaningful_alpha() &&
                             t.recipe != "loading_from_mapicon" &&
                             src_lo.find("maps/sky") == std::string::npos &&
                             src_lo.find("models/") == std::string::npos &&
                             rel_lo.find("sky") == std::string::npos);

    if (img.has_meaningful_alpha()) {
        shark::bleed_alpha_edges(img, 4);
    }

    if (dst_w != img.width || dst_h != img.height) {
        img = shark::resize_lanczos3(img, dst_w, dst_h, is_tiled_surface);
    }

    // [10] HD weather-preserving typography reconstruction for `caution1` (applied unflipped, then H-flipped
    // so both T_caution1 albedo AND T_caution1_N normal map stay 100% crisp and aligned L->R in-game!)
    if (is_caution1) {
        shark::enhance_caution_sign(img);
    }

    // Apply horizontal mirror BEFORE normal synthesis so albedo + normal match 100%!
    if (is_flipped_sign) {
        shark::flip_image_horizontal(img, false);
    }

    if (is_normal) {
        bool is_shark_normal = (t.recipe == "derive_normal_shark" ||
                                !t.shark_species.empty() ||
                                src_lo.find("models/shark/") != std::string::npos ||
                                rel_lo.find("models_shark_") != std::string::npos);
        if (is_shark_normal) {
            // Full Gold Master s28t_mk.py shark normal map (de-ridged countershading, no gill slabs, denticle grain + scars!)
            std::string sp = !t.shark_species.empty() ? t.shark_species : t.cache_relpath;
            shark::ImageRGBA nrm = shark::synthesize_shark_normal_s28t(img, sp, t.flip_green);
            return shark::save_png_file(stage_dir / fs::path(t.cache_relpath), nrm, false);
        }
        // Subtle Gold Master multi-band normal strength (T_sand1_N std ~1.0-3.0, zero harsh Sobel artifacts)
        float fine = 0.45f, med = 0.28f, macro = 0.15f;
        if (t.recipe == "derive_normal_n23") { fine = 0.40f; med = 0.22f; macro = 0.10f; }
        else if (t.recipe == "derive_normal_n24") { fine = 0.55f; med = 0.30f; macro = 0.14f; }
        shark::ImageRGBA nrm = shark::synthesize_multiscale_normal(img, fine, med, macro, t.flip_green);
        return shark::save_png_file(stage_dir / fs::path(t.cache_relpath), nrm, false);
    }

    if (t.recipe == "albedo_upscale_4x") {
        if (is_bilboard1) {
            // [12] Tone-balanced anti-glare + vivid contrast + crisp 2-scale sharpen for SunBri=6.6 readability!
            shark::enhance_billboard_texture(img);
        } else if (is_caution1) {
            shark::apply_unsharp_mask(img, 0.22f, false);
        } else if (is_cessna) {
            shark::sharpen_sign_texture(img, 0.85f, 0.35f);
        } else {
            // Subtle Gold Master sharpening with periodic tile wrap on terrain tiles ([03])
            shark::apply_unsharp_mask(img, 0.18f, is_tiled_surface);
        }

        // S1c: Photorealistic Gold Master shark skin enhancement (make_modern.py port — removes destructive gamma crush!)
        if (!t.shark_region.empty()) {
            shark::enhance_shark_albedo(img, t.shark_species, t.shark_region);
        }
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
    std::string ue_path;
    std::string cache_relpath;
    std::string retail_source;
    std::string recipe;
    float world_scale = 1.5f;
    std::vector<std::string> materials;
    bool complex_collision = true;
    int face_index = -1;
    std::string sky_face;
    shark::EdgeMirrorParams em_params;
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
        MeshTask mt_map;
        mt_map.cache_relpath = "meshes/map_" + mname + ".srmesh";
        mt_map.retail_source = f;
        mt_map.recipe = is_sky ? "gdt_skybox_face" : "gdt_terrain";
        mt_map.world_scale = 1.5f;
        mt_map.complex_collision = !is_sky;
        meshes.push_back(std::move(mt_map));
        if (!is_sky && mname != "map_ui" && mname != "profile" && mname != "sharkopedia") {
            MeshTask em;
            em.cache_relpath = "meshes/edgemirror_" + mname + ".srmesh";
            em.retail_source = f;
            em.recipe = "gdt_edge_mirror";
            em.world_scale = 1.5f;
            em.complex_collision = false;
            meshes.push_back(std::move(em));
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
            MeshTask mp;
            mp.cache_relpath = "meshes/" + key + ".srmesh";
            mp.retail_source = f;
            mp.recipe = is_bang ? "pmd_weapon_smooth_cylinder" : "pmd_static";
            mp.world_scale = 1.0f;
            mp.complex_collision = true;
            meshes.push_back(std::move(mp));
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
            t.shark_species = shark::to_lower_ascii(rp.get("species").as_string());
            t.shark_region = shark::to_lower_ascii(rp.get("region").as_string());
        }
        texs.push_back(std::move(t));
    }

    for (const auto& e : j.get("static_meshes").as_array()) {
        std::string rel = shark::normalize_vpath(e.get("cache_relpath").as_string());
        std::string src = shark::normalize_vpath(e.get("retail_source").as_string());
        if (rel.empty() || src.empty() || !seen_mesh.insert(rel).second) continue;
        MeshTask m;
        m.ue_path = e.get("ue_path").as_string();
        m.cache_relpath = rel;
        m.retail_source = src;
        m.recipe = e.get("recipe").as_string();
        if (m.recipe.empty()) m.recipe = (src.find(".gdt") != std::string::npos) ? "gdt_terrain" : "pmd_static";
        m.world_scale = static_cast<float>(e.get("world_scale").as_double(1.5));
        // Prefer actual assigned material_interfaces when exported (fixes L_Mystery off-by-1 stale slot names!)
        const auto& mat_arr = (e.has("material_interfaces") && !e.get("material_interfaces").as_array().empty())
                                  ? e.get("material_interfaces").as_array()
                                  : e.get("static_materials").as_array();
        for (const auto& sm : mat_arr) {
            m.materials.push_back(sm.as_string());
        }
        std::string ctf = e.get("collision_trace_flag").as_string();
        m.complex_collision = (ctf.empty() || ctf == "CTF_UseComplexAsSimple");
        if (e.has("face_index")) m.face_index = e.get("face_index").as_int(-1);
        if (e.has("recipe_params")) {
            const auto& rp = e.get("recipe_params");
            if (rp.has("face_index")) m.face_index = rp.get("face_index").as_int(-1);
            m.sky_face = rp.get("sky_face").as_string();
            // EdgeMirror world-space Terrain actor transform & PlayerBounds_Orig (exported by @shell-builder)
            m.em_params.map_name = rp.get("map").as_string();
            if (m.em_params.map_name.empty()) m.em_params.map_name = rp.get("map_name").as_string();
            m.em_params.terrain_mesh = rp.get("terrain_mesh").as_string();
            if (rp.has("fallback_ground_slot")) m.em_params.fallback_ground_slot = rp.get("fallback_ground_slot").as_int(-1);
            if (rp.has("slot_ground")) {
                for (const auto& sg : rp.get("slot_ground").as_array()) {
                    m.em_params.slot_ground.push_back(sg.as_bool(true) ? 1 : 0);
                }
            }
            if (rp.has("solid_remap")) {
                for (const auto& sr : rp.get("solid_remap").as_array()) {
                    m.em_params.solid_remap.push_back(sr.as_int(-1));
                }
            }
            if (rp.has("tlx")) m.em_params.tlx = static_cast<float>(rp.get("tlx").as_double(0.0));
            if (rp.has("tly")) m.em_params.tly = static_cast<float>(rp.get("tly").as_double(0.0));
            if (rp.has("tlz")) m.em_params.tlz = static_cast<float>(rp.get("tlz").as_double(0.0));
            if (rp.has("tsx")) m.em_params.tsx = static_cast<float>(rp.get("tsx").as_double(1.0));
            if (rp.has("tsy")) m.em_params.tsy = static_cast<float>(rp.get("tsy").as_double(1.0));
            if (rp.has("tsz")) m.em_params.tsz = static_cast<float>(rp.get("tsz").as_double(1.0));
            if (rp.has("terrain_loc") && rp.get("terrain_loc").as_array().size() >= 3) {
                const auto& a = rp.get("terrain_loc").as_array();
                m.em_params.tlx = static_cast<float>(a[0].as_double(0.0));
                m.em_params.tly = static_cast<float>(a[1].as_double(0.0));
                m.em_params.tlz = static_cast<float>(a[2].as_double(0.0));
            }
            if (rp.has("terrain_scale") && rp.get("terrain_scale").as_array().size() >= 3) {
                const auto& a = rp.get("terrain_scale").as_array();
                m.em_params.tsx = static_cast<float>(a[0].as_double(1.0));
                m.em_params.tsy = static_cast<float>(a[1].as_double(1.0));
                m.em_params.tsz = static_cast<float>(a[2].as_double(1.0));
            }
            auto read_pb = [&](const char* key) {
                if (rp.has(key) && rp.get(key).as_array().size() >= 4) {
                    const auto& a = rp.get(key).as_array();
                    m.em_params.has_pb = true;
                    m.em_params.bx0 = static_cast<float>(a[0].as_double(0.0));
                    m.em_params.bx1 = static_cast<float>(a[1].as_double(0.0));
                    m.em_params.by0 = static_cast<float>(a[2].as_double(0.0));
                    m.em_params.by1 = static_cast<float>(a[3].as_double(0.0));
                }
            };
            read_pb("player_bounds_xy");
            read_pb("pb_world_xy");
            read_pb("player_bounds");
            if (rp.has("bx0") && rp.has("bx1") && rp.has("by0") && rp.has("by1")) {
                m.em_params.has_pb = true;
                m.em_params.bx0 = static_cast<float>(rp.get("bx0").as_double(0.0));
                m.em_params.bx1 = static_cast<float>(rp.get("bx1").as_double(0.0));
                m.em_params.by0 = static_cast<float>(rp.get("by0").as_double(0.0));
                m.em_params.by1 = static_cast<float>(rp.get("by1").as_double(0.0));
            }
        }
        if (m.em_params.map_name.empty() && m.recipe == "gdt_edge_mirror") {
            m.em_params.map_name = m.cache_relpath;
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

    // Step 3: Mount & validate user's legally owned 2001 copy (explicit --game OR auto-scan for Shark!.iso / shark_base.zipfs)
    shark::VirtualFS vfs;
    std::string retail_sha256;
    std::string err_reason;
    bool mounted = false;
    if (!args.game_path.empty()) {
        mounted = mount_and_validate_retail(args.game_path, vfs, retail_sha256, err_reason);
    } else {
        mounted = auto_discover_and_mount(args, vfs, retail_sha256, err_reason);
    }
    if (!mounted) {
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
    // Index terrain mesh metadata (materials, recipe, world_scale) so gdt_edge_mirror matches exact .umap Terrain mesh
    struct TerrainRef {
        std::vector<std::string> materials;
        std::string recipe = "gdt_terrain";
        float world_scale = 1.5f;
    };
    std::unordered_map<std::string, TerrainRef> terrain_by_uepath;
    std::unordered_map<std::string, std::vector<TerrainRef>> terrains_by_source;
    for (const auto& mt : mesh_tasks) {
        if (mt.recipe == "gdt_terrain" || mt.recipe == "gdt_caribic_nohull") {
            TerrainRef tr{mt.materials, mt.recipe, mt.world_scale};
            if (!mt.ue_path.empty()) terrain_by_uepath[mt.ue_path] = tr;
            terrains_by_source[mt.retail_source].push_back(std::move(tr));
        }
    }

    std::atomic<uint32_t> ok_mesh{0}, fail_mesh{0};
    parallel_for_progress(mesh_tasks.size(), 0.68, 0.82, "Converting 2001 level & prop meshes", [&](size_t i) {
        const auto& mt = mesh_tasks[i];
        try {
            shark::SrMeshData m;
            if (mt.recipe == "gdt_edge_mirror") {
                TerrainRef tref;
                tref.world_scale = mt.world_scale;
                if (!mt.em_params.terrain_mesh.empty() && terrain_by_uepath.count(mt.em_params.terrain_mesh)) {
                    tref = terrain_by_uepath[mt.em_params.terrain_mesh];
                } else if (terrains_by_source.count(mt.retail_source)) {
                    const auto& cands = terrains_by_source[mt.retail_source];
                    tref = cands.front();
                    // Match exact terrain mesh when multiple share one GDT (e.g. CaribicWreck: SM_FidCW_TerrainNoHull
                    // has 17 slots & world_scale=1.0 with tsx=1.5 vs legacy SM_CaribicWreck_Terrain 22 slots & 1.5!)
                    for (const auto& cand : cands) {
                        if (!mt.em_params.slot_ground.empty() && cand.materials.size() == mt.em_params.slot_ground.size()) {
                            tref = cand;
                            break;
                        }
                        if (mt.em_params.tsx > 1.25f && cand.world_scale < 1.25f) {
                            tref = cand;
                        }
                    }
                }
                auto terr = shark::build_gdt_mesh(vfs, mt.retail_source, tref.world_scale, tref.materials, tref.recipe, false);
                m = shark::build_edge_mirror_mesh(terr, mt.materials, tref.materials, mt.em_params);
            } else if (mt.recipe == "gdt_skybox_face") {
                m = shark::build_skybox_face_mesh(vfs, mt.retail_source, mt.sky_face);
            } else if (mt.recipe.rfind("gdt_", 0) == 0) {
                m = shark::build_gdt_mesh(vfs, mt.retail_source, mt.world_scale, mt.materials, mt.recipe, mt.complex_collision);
                if (mt.recipe == "gdt_caribic_hull" && !m.positions.empty()) {
                    // v1.0.7: Exact cand75 CaribicWreck shipwreck parity — adaptive subdivision (<=35u),
                    // midship split, pitched/rolled bow transform, Breach 1 (Career Secret swim-in) &
                    // Breach 3 cutouts, Slot 5 M_FidWreckInner lining, and localized M_FidWreckRust VC!
                    shark::build_caribic_wreck_hull_v107(m, mt.materials);
                }
            } else {
                bool smooth_cyl = (mt.recipe == "pmd_weapon_smooth_cylinder");
                float pmd_scale = mt.world_scale;
                // Gold Master s1_import imported raw-cm weapon GLBs through UE Interchange (x100),
                // which BP_Diver::GunMesh (0.0045) & BP_Spear::Mesh (0.01) undo at runtime!
                if (mt.cache_relpath.rfind("meshes/weapon_", 0) == 0 && pmd_scale < 10.0f) {
                    pmd_scale *= 100.0f;
                }
                // Critters: align SM_Manta / SM_Ray / SM_Ray2 / SM_Turtle forward along +X (-90 deg Yaw)
                bool rot_z_neg90 = (mt.cache_relpath == "meshes/manta_manta.srmesh" ||
                                    mt.cache_relpath == "meshes/ray_ray.srmesh" ||
                                    mt.cache_relpath == "meshes/ray2_ray2.srmesh" ||
                                    mt.cache_relpath == "meshes/turtle_turtle.srmesh");
                // Jellyfish: match cand75 2.04x bell scale + 2-pass smooth organic subdivision
                bool is_jelly = (mt.cache_relpath == "meshes/jelly_fish01.srmesh" ||
                                 mt.cache_relpath == "meshes/jelly_fish02.srmesh");
                if (is_jelly) pmd_scale *= 2.04f;
                // #11: User requested SM_SimpleBoat +30% larger across ALL 6 maps (waterline re-seated by shell-builder)
                std::string lo_src = shark::to_lower_ascii(mt.retail_source);
                if (lo_src.find("simple_boat.pmd") != std::string::npos) {
                    pmd_scale *= 1.30f;
                }
                m = shark::build_pmd_static_mesh(vfs, mt.retail_source, pmd_scale, mt.materials,
                                                 smooth_cyl, mt.complex_collision, rot_z_neg90, is_jelly);

                // High-detail organic foliage (s28v_dense2.py port: cupped/arched/twisted blades + Taubin coral/anemone)
                if (lo_src.rfind("models/plant/", 0) == 0 &&
                    lo_src.find("echinus") == std::string::npos &&
                    lo_src.find("flower_stone") == std::string::npos &&
                    lo_src.find("flowerstone") == std::string::npos) {
                    static const char* kVegKw[] = {"grass", "bush", "anemone", "coral", "palm", "flower", "kelp", "weed"};
                    bool is_veg = false;
                    for (const char* kw : kVegKw) {
                        if (lo_src.find(kw) != std::string::npos) { is_veg = true; break; }
                    }
                    if (is_veg) {
                        uint32_t vseed = shark::crc32_bytes(reinterpret_cast<const uint8_t*>(mt.cache_relpath.data()),
                                                            mt.cache_relpath.size());
                        shark::enhance_foliage_dense2(m, vseed);
                    }
                }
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

    // Step 9: Retail text & game data tables + Authentic 2001 Launch Splash Screen
    emit_progress(0.96, "Extracting 2001 species, mission, UI & splash art...");
    try {
        shark::extract_retail_text_tables(vfs, stage_dir / L"text");
    } catch (const std::exception& ex) {
        std::printf("Error extracting retail text tables: %s\n", ex.what());
        fs::remove_all(stage_dir, ec);
        return 1;
    }
    try {
        shark::ImageRGBA splash_img;
        if (shark::build_retail_splash_image(vfs, splash_img)) {
            fs::create_directories(stage_dir / L"splash", ec);
            shark::save_png_file(stage_dir / L"splash" / L"Splash.png", splash_img, false);
        }
    } catch (...) {}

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

    const std::string manifest_str = manifest.dump(2);
    {
        std::ofstream ofs(stage_dir / L"cache_manifest.json", std::ios::binary);
        ofs << manifest_str;
        if (!ofs.good()) {
            std::printf("Error: failed writing cache_manifest.json (disk full or permission denied).\n");
            fs::remove_all(stage_dir, ec);
            return 1;
        }
    }

    // Atomic directory swap (with 10s Windows Defender retry + per-file move fallback!)
    fs::path old_dir = args.out_dir.parent_path() / (args.out_dir.filename().wstring() + L".__old");
    fs::remove_all(old_dir, ec);
    bool moved_old = false;
    if (fs::exists(args.out_dir, ec)) {
        moved_old = rename_with_retry(args.out_dir, old_dir, ec);
    }
    bool swapped = false;
    if (!fs::exists(args.out_dir, ec)) {
        swapped = rename_with_retry(stage_dir, args.out_dir, ec);
    }
    if (!swapped) {
        // Defender/AV still holds a directory handle — fall back to safe per-file commit with manifest last
        if (!commit_stage_fallback(stage_dir, args.out_dir, manifest_str, ec)) {
            std::error_code rb_ec;
            if (moved_old && !fs::exists(args.out_dir, rb_ec) && fs::exists(old_dir, rb_ec)) {
                rename_with_retry(old_dir, args.out_dir, rb_ec, 20);
            }
            std::printf("Error: could not finalize retail_cache directory (%s).\n", ec.message().c_str());
            return 1;
        }
    }
    fs::remove_all(old_dir, ec);

    // Explicitly tear down WIC before global_mf calls MFShutdown() / CoUninitialize()
    shark::shutdown_global_wic();

    emit_progress(1.00, "Extraction complete");
    return 0;
}
