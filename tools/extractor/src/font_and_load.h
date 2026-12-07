#pragma once
// Clean-room Windows GDI (gdi32.lib) helpers for:
//   1. Extended bitmap font atlases (`ui_font_ext`: T_fonts_arial_bold_ext 256x512 + stencil_ext 256x256)
//      rendering all 27 exact missing digits/symbols at exact cand75 fonts.json UV rects.
//   2. Stylized Gold Master deep-ocean 1920x1080 loading cards (`loading_from_mapicon`).

#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <map>
#include <string>
#include <vector>

#include "image_codec.h"
#include "ui_compositor.h"

#pragma comment(lib, "gdi32.lib")
#pragma comment(lib, "user32.lib")

namespace shark {

// Render anti-aliased white-on-transparent GDI text into an ImageRGBA buffer
inline ImageRGBA gdi_render_text(const std::wstring& text, const std::wstring& font_name,
                                 int font_px, int weight, int max_w, int max_h,
                                 uint8_t r = 255, uint8_t g = 255, uint8_t b = 255,
                                 UINT fmt_flags = DT_CENTER | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX) {
    ImageRGBA out;
    out.width = static_cast<uint32_t>(std::max(1, max_w));
    out.height = static_cast<uint32_t>(std::max(1, max_h));
    out.pixels.assign(size_t(out.width) * out.height * 4, 0);

    HDC hdc = CreateCompatibleDC(nullptr);
    if (!hdc) return out;

    BITMAPINFO bmi{};
    bmi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
    bmi.bmiHeader.biWidth = max_w;
    bmi.bmiHeader.biHeight = -max_h; // top-down DIB
    bmi.bmiHeader.biPlanes = 1;
    bmi.bmiHeader.biBitCount = 32;
    bmi.bmiHeader.biCompression = BI_RGB;

    void* bits = nullptr;
    HBITMAP bmp = CreateDIBSection(hdc, &bmi, DIB_RGB_COLORS, &bits, nullptr, 0);
    if (!bmp || !bits) { DeleteDC(hdc); return out; }

    HGDIOBJ old_bmp = SelectObject(hdc, bmp);
    std::memset(bits, 0, size_t(max_w) * max_h * 4);

    HFONT hfont = CreateFontW(-font_px, 0, 0, 0, weight, FALSE, FALSE, FALSE,
                              DEFAULT_CHARSET, OUT_TT_PRECIS, CLIP_DEFAULT_PRECIS,
                              ANTIALIASED_QUALITY, DEFAULT_PITCH | FF_SWISS, font_name.c_str());
    HGDIOBJ old_font = SelectObject(hdc, hfont);
    SetBkMode(hdc, TRANSPARENT);
    SetTextColor(hdc, RGB(255, 255, 255));

    RECT rc{0, 0, max_w, max_h};
    DrawTextW(hdc, text.c_str(), static_cast<int>(text.size()), &rc, fmt_flags);
    GdiFlush();

    const uint8_t* src = static_cast<const uint8_t*>(bits);
    for (size_t i = 0; i < size_t(max_w) * max_h; ++i) {
        // Coverage from grayscale luminance of white-on-black antialiased text
        uint8_t cov = std::max({src[i * 4 + 0], src[i * 4 + 1], src[i * 4 + 2]});
        if (cov > 0) {
            out.pixels[i * 4 + 0] = r;
            out.pixels[i * 4 + 1] = g;
            out.pixels[i * 4 + 2] = b;
            out.pixels[i * 4 + 3] = cov;
        }
    }

    SelectObject(hdc, old_font);
    DeleteObject(hfont);
    SelectObject(hdc, old_bmp);
    DeleteObject(bmp);
    DeleteDC(hdc);
    return out;
}

// Build exact extended bitmap font atlas (`ui_font_ext`) matching cand75 `fonts.json`
inline ImageRGBA build_extended_font_atlas(const ImageRGBA& base_atlas,
                                           const std::string& cache_relpath,
                                           uint32_t out_w, uint32_t out_h) {
    if (out_w == 0) out_w = base_atlas.width;
    if (out_h == 0) out_h = base_atlas.height;

    ImageRGBA dst;
    dst.width = out_w;
    dst.height = out_h;
    dst.pixels.resize(size_t(out_w) * out_h * 4);
    // Initialize with white RGB + transparent alpha (255,255,255,0) matching cand75 font atlases
    // (eliminates dark bilinear edge fringes and matches cand75 RGB mean = [255,255,255])
    for (size_t i = 0; i < size_t(out_w) * out_h; ++i) {
        dst.pixels[i * 4 + 0] = 255;
        dst.pixels[i * 4 + 1] = 255;
        dst.pixels[i * 4 + 2] = 255;
        dst.pixels[i * 4 + 3] = 0;
    }

    // Copy original 2001 font pixels into top region (0, 0)
    blit_rgba(dst, base_atlas, 0, 0, int(base_atlas.width), int(base_atlas.height),
              0, 0, std::min<int>(base_atlas.width, out_w), std::min<int>(base_atlas.height, out_h));

    std::string lo = to_lower_ascii(cache_relpath);
    if (lo.find("arial_bold") != std::string::npos) {
        // Exact 27 extended glyph boxes from cand75 fonts.json (y = 256..508)
        struct ExtGlyph { wchar_t ch; int x0, y0, x1, y1; };
        static const ExtGlyph kArialBoldExt[27] = {
            {L'0',   3, 256,  32, 319}, {L'1',  37, 256,  65, 319}, {L'2',  70, 256,  99, 319},
            {L'3', 104, 256, 134, 319}, {L'4', 139, 256, 171, 319}, {L'5', 176, 256, 206, 319},
            {L'6', 211, 256, 240, 319},
            {L'7',   3, 319,  31, 382}, {L'8',  36, 319,  66, 382}, {L'9',  71, 319, 100, 382},
            {L'/', 105, 319, 121, 382}, {L':', 126, 319, 135, 382}, {L'.', 140, 319, 149, 382},
            {L',', 154, 319, 163, 382}, {L'(', 168, 319, 185, 382}, {L')', 190, 319, 207, 382},
            {L'\'',212, 319, 221, 382}, {L'"', 226, 319, 247, 382},
            {L'?',   3, 382,  33, 445}, {L'+',  38, 382,  68, 445}, {L'%',  73, 382, 123, 445},
            {L'#', 128, 382, 159, 445}, {L'$', 164, 382, 196, 445}, {L'=', 201, 382, 231, 445},
            {L';', 236, 382, 245, 445},
            {L'[',   3, 445,  19, 508}, {L']',  24, 445,  40, 508}
        };
        for (const auto& g : kArialBoldExt) {
            int gw = g.x1 - g.x0;
            int gh = g.y1 - g.y0;
            std::wstring ws(1, g.ch);
            // Render crisp Arial Bold at 48px (matches 2001 arial_bold.png cap height)
            auto gl = gdi_render_text(ws, L"Arial", 48, FW_BOLD, gw + 8, gh, 255, 255, 255);
            blit_rgba(dst, gl, 4, 0, gw, gh, g.x0, g.y0, gw, gh);
        }
    } else if (lo.find("stencil") != std::string::npos) {
        // Exact '-' glyph box [186, 206, 202, 254] from cand75 fonts.json
        auto gl = gdi_render_text(L"-", L"Arial", 46, FW_HEAVY, 24, 48, 255, 255, 255);
        blit_rgba(dst, gl, 4, 0, 16, 48, 186, 206, 16, 48);
    }

    // Ensure pure white RGB on all pixels (alpha carries exact glyph coverage, matching cand75)
    for (size_t i = 0; i < size_t(out_w) * out_h; ++i) {
        dst.pixels[i * 4 + 0] = 255;
        dst.pixels[i * 4 + 1] = 255;
        dst.pixels[i * 4 + 2] = 255;
    }

    return dst;
}

// Build stylized Gold Master 1920x1080 deep-ocean loading screen (`loading_from_mapicon`)
inline ImageRGBA build_stylized_loading_card(const ImageRGBA& mapicon,
                                             const std::string& level_key,
                                             uint32_t out_w = 1920, uint32_t out_h = 1080) {
    if (out_w == 0) out_w = 1920;
    if (out_h == 0) out_h = 1080;

    struct LevelMeta { const wchar_t* title; const wchar_t* loc; const wchar_t* tip; };
    static const std::map<std::string, LevelMeta> kMeta = {
        {"africa_reef",      {L"AFRICA REEF",      L"SOUTH AFRICA",        L"TIP: Watch the deep drop-offs where large sharks patrol."}},
        {"ajanta_temple",    {L"AJANTA TEMPLE",    L"ARABIAN SEA",         L"TIP: Use temple pillars as cover when reloading."}},
        {"australia_reef",   {L"AUSTRALIA REEF",   L"GREAT BARRIER REEF",  L"TIP: Conserve ammunition and stay close to your boat."}},
        {"california_beach", {L"CALIFORNIA BEACH", L"PACIFIC COAST",       L"TIP: Shallow kelp beds can conceal approaching sharks."}},
        {"caribic_reef",     {L"CARIBIC REEF",     L"CARIBBEAN SEA",       L"TIP: Scan the canyon walls before entering narrow channels."}},
        {"caribic_wreck",    {L"CARIBIC WRECK",    L"CARIBBEAN SEA",       L"TIP: Explore the sunken hull carefully and watch your oxygen."}},
        {"crack_canyon",     {L"CRACK CANYON",     L"DEEP ABYSSAL RIFT",   L"TIP: Press F to toggle your dive light in deep trenches."}},
        {"cuba_caves",       {L"CUBA CAVES",       L"CARIBBEAN SEA",       L"TIP: Keep track of cave exits so you can surface in time."}},
        {"florida_platform", {L"FLORIDA PLATFORM", L"GULF OF MEXICO",      L"TIP: Search near the steel pylons under the oil platform."}},
        {"hawaii_wreck",     {L"HAWAII WRECK",     L"OAHU, HAWAII",        L"TIP: Watch your oxygen. Surface early rather than late."}},
        {"monterey_reef",    {L"MONTEREY REEF",    L"MONTEREY BAY, CA",    L"TIP: Cold Pacific waters host fast, agile predators."}},
        {"mystery",          {L"MYSTERY",          L"UNCHARTED WATERS",    L"TIP: Extreme caution advised — something massive lurks below."}},
        {"palau_reef",       {L"PALAU REEF",       L"MICRONESIA",          L"TIP: Night dives require your flashlight and sharp hearing."}},
        {"rhodos_temple",    {L"RHODOS TEMPLE",    L"AEGEAN SEA, GREECE",  L"TIP: Sunken ruins hold hidden relics for observant divers."}},
        {"rock_gate",        {L"ROCK GATE",        L"TROPICAL ARCH",       L"TIP: Ambush predators often circle beneath the rock arch."}},
        {"tahiti_island",    {L"TAHITI ISLAND",    L"FRENCH POLYNESIA",    L"TIP: Clear tropical waters make long-range shots easier."}},
    };

    ImageRGBA img;
    img.width = out_w;
    img.height = out_h;
    img.pixels.resize(size_t(out_w) * out_h * 4);

    // 1. Deep dark-ocean gradient with subtle upper-mid water sheen + subtle tinted mapicon backdrop
    ImageRGBA icon_bg;
    if (!mapicon.empty()) {
        icon_bg = resize_lanczos3(mapicon, out_w, out_h);
    }

    for (uint32_t y = 0; y < out_h; ++y) {
        float fy = float(y) / float(out_h);
        // Deep navy gradient (Gold Master lum ~32)
        float bg_r = 2.0f + 5.0f * std::exp(-std::pow((fy - 0.35f) / 0.28f, 2.0f));
        float bg_g = 9.0f + 22.0f * std::exp(-std::pow((fy - 0.35f) / 0.28f, 2.0f));
        float bg_b = 18.0f + 38.0f * std::exp(-std::pow((fy - 0.35f) / 0.28f, 2.0f));
        for (uint32_t x = 0; x < out_w; ++x) {
            float fx = float(x) / float(out_w);
            float vig = 1.0f - 0.45f * (std::pow((fx - 0.5f) * 1.4f, 2.0f) + std::pow((fy - 0.45f) * 1.3f, 2.0f));
            vig = std::clamp(vig, 0.35f, 1.0f);
            float r = bg_r * vig, g = bg_g * vig, b = bg_b * vig;
            if (!icon_bg.empty()) {
                // Blend very subtle monochrome blue-tinted echo of 2001 mapicon (8% opacity)
                const uint8_t* ip = &icon_bg.pixels[(size_t(y) * out_w + x) * 4];
                float ilum = (0.299f * ip[0] + 0.587f * ip[1] + 0.114f * ip[2]) / 255.0f;
                r += ilum * 6.0f * vig;
                g += ilum * 16.0f * vig;
                b += ilum * 26.0f * vig;
            }
            uint8_t* dp = &img.pixels[(size_t(y) * out_w + x) * 4];
            dp[0] = static_cast<uint8_t>(std::clamp(std::lround(r), 0L, 255L));
            dp[1] = static_cast<uint8_t>(std::clamp(std::lround(g), 0L, 255L));
            dp[2] = static_cast<uint8_t>(std::clamp(std::lround(b), 0L, 255L));
            dp[3] = 255;
        }
    }

    // 2. Clean dark Great White shark silhouette polygon swimming right-to-left (matches Gold Master!)
    float sx = out_w / 1920.0f, sy = out_h / 1080.0f;
    static const std::pair<float, float> kSharkPoly[] = {
        {740, 478}, {795, 452}, {895, 434}, {1015, 424}, {1080, 355}, {1128, 362},
        {1110, 424}, {1225, 436}, {1325, 452}, {1372, 444}, {1455, 365}, {1472, 372},
        {1422, 464}, {1458, 528}, {1438, 535}, {1372, 488}, {1320, 488}, {1225, 502},
        {1135, 506}, {1095, 558}, {1048, 550}, {1030, 508}, {910, 505}, {820, 498}, {765, 490}
    };
    const int npts = static_cast<int>(std::size(kSharkPoly));
    int y0_s = int(340 * sy), y1_s = int(570 * sy);
    int x0_s = int(730 * sx), x1_s = int(1485 * sx);
    for (int y = std::max(0, y0_s); y < std::min<int>(out_h, y1_s); ++y) {
        float py = float(y) / sy;
        std::vector<float> xs;
        for (int i = 0; i < npts; ++i) {
            auto a = kSharkPoly[i], b = kSharkPoly[(i + 1) % npts];
            if ((a.second <= py && b.second > py) || (b.second <= py && a.second > py)) {
                xs.push_back(a.first + (py - a.second) * (b.first - a.first) / (b.second - a.second));
            }
        }
        std::sort(xs.begin(), xs.end());
        for (size_t k = 0; k + 1 < xs.size(); k += 2) {
            int lx = std::max(x0_s, int(xs[k] * sx));
            int rx = std::min(x1_s, int(xs[k + 1] * sx));
            for (int x = lx; x <= rx; ++x) {
                uint8_t* dp = &img.pixels[(size_t(y) * out_w + x) * 4];
                dp[0] = static_cast<uint8_t>(dp[0] * 0.28f + 1.0f);
                dp[1] = static_cast<uint8_t>(dp[1] * 0.28f + 4.0f);
                dp[2] = static_cast<uint8_t>(dp[2] * 0.28f + 9.0f);
            }
        }
    }

    // 3. Gold Master typography: Title + Subtitle + Tip + thin separator bar (leaving y>940 clear for CTA!)
    std::string lo = to_lower_ascii(level_key);
    auto it = kMeta.find(lo);
    std::wstring w_title = L"SHARK! REMASTERED";
    std::wstring w_loc   = L"OPEN OCEAN";
    std::wstring w_tip   = L"TIP: Watch your oxygen. Surface early rather than late.";
    if (it != kMeta.end()) {
        w_title = it->second.title;
        w_loc   = it->second.loc;
        w_tip   = it->second.tip;
    }

    int tx = int(580 * sx);
    auto t_img = gdi_render_text(w_title, L"Arial", int(74 * sy), FW_HEAVY, int(900 * sx), int(92 * sy),
                                 245, 248, 255, DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    blit_rgba(img, t_img, 0, 0, int(t_img.width), int(t_img.height), tx, int(745 * sy), int(t_img.width), int(t_img.height));

    auto l_img = gdi_render_text(w_loc, L"Arial", int(28 * sy), FW_SEMIBOLD, int(800 * sx), int(40 * sy),
                                 160, 185, 210, DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    blit_rgba(img, l_img, 0, 0, int(l_img.width), int(l_img.height), tx + 4, int(838 * sy), int(l_img.width), int(l_img.height));

    auto p_img = gdi_render_text(w_tip, L"Arial", int(24 * sy), FW_NORMAL, int(1000 * sx), int(36 * sy),
                                 135, 160, 185, DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    blit_rgba(img, p_img, 0, 0, int(p_img.width), int(p_img.height), tx + 4, int(885 * sy), int(p_img.width), int(p_img.height));

    // Crisp horizontal separator bar at y=932 (sits cleanly above the R33 CTA prompt at y=706/768 = ~990/1080)
    int bar_y0 = int(932 * sy), bar_y1 = std::min<int>(out_h, bar_y0 + std::max(3, int(4 * sy)));
    int bar_x0 = tx, bar_x1 = std::min<int>(out_w, int(1340 * sx));
    for (int y = bar_y0; y < bar_y1; ++y) {
        for (int x = bar_x0; x < bar_x1; ++x) {
            uint8_t* dp = &img.pixels[(size_t(y) * out_w + x) * 4];
            dp[0] = 210; dp[1] = 228; dp[2] = 242; dp[3] = 255;
        }
    }
    return img;
}

} // namespace shark
