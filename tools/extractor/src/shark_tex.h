#pragma once
// Photorealistic Shark Skin Albedo & Normal Enhancement + Signage Flip/Sharpen
// Clean-room C++ port of:
//   - SharkRemake/modern_tex/make_modern.py (dermal denticles, mottling, scars, eye/gum protection)
//   - SharkRemake/levels/s28t/s28t_mk.py (multi-band de-ridged base relief, elongated denticle grain, rake scars)
//   - s24_signflip (horizontal mirror + normal R invert + crisp sign edge sharpening)

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <random>
#include <string>
#include <vector>

#include "image_codec.h"

namespace shark {

// Fast separable 1D box-blur approximation of Gaussian blur (3 passes = near-exact Gaussian!)
inline void fast_blur_f32(std::vector<float>& buf, int W, int H, float sig_x, float sig_y, bool wrap = false) {
    if (W <= 1 || H <= 1) return;
    std::vector<float> tmp(size_t(W) * H, 0.0f);

    auto blur_1d_h = [&](const std::vector<float>& src, std::vector<float>& dst, int r) {
        if (r <= 0) { dst = src; return; }
        float inv = 1.0f / float(2 * r + 1);
        for (int y = 0; y < H; ++y) {
            const float* sr = &src[size_t(y) * W];
            float* dr = &dst[size_t(y) * W];
            float acc = 0.0f;
            for (int k = -r; k <= r; ++k) {
                int x = wrap ? ((k % W) + W) % W : std::clamp(k, 0, W - 1);
                acc += sr[x];
            }
            for (int x = 0; x < W; ++x) {
                dr[x] = acc * inv;
                int x_add = x + r + 1;
                int x_sub = x - r;
                x_add = wrap ? ((x_add % W) + W) % W : std::clamp(x_add, 0, W - 1);
                x_sub = wrap ? ((x_sub % W) + W) % W : std::clamp(x_sub, 0, W - 1);
                acc += sr[x_add] - sr[x_sub];
            }
        }
    };

    auto blur_1d_v = [&](const std::vector<float>& src, std::vector<float>& dst, int r) {
        if (r <= 0) { dst = src; return; }
        float inv = 1.0f / float(2 * r + 1);
        for (int x = 0; x < W; ++x) {
            float acc = 0.0f;
            for (int k = -r; k <= r; ++k) {
                int y = wrap ? ((k % H) + H) % H : std::clamp(k, 0, H - 1);
                acc += src[size_t(y) * W + x];
            }
            for (int y = 0; y < H; ++y) {
                dst[size_t(y) * W + x] = acc * inv;
                int y_add = y + r + 1;
                int y_sub = y - r;
                y_add = wrap ? ((y_add % H) + H) % H : std::clamp(y_add, 0, H - 1);
                y_sub = wrap ? ((y_sub % H) + H) % H : std::clamp(y_sub, 0, H - 1);
                acc += src[size_t(y_add) * W + x] - src[size_t(y_sub) * W + x];
            }
        }
    };

    // 3 box passes of radius r have std ~= sqrt(3 * ((2r+1)^2 - 1) / 12) ~= r
    int rx = std::max(0, int(std::lround(sig_x)));
    int ry = std::max(0, int(std::lround(sig_y)));
    for (int p = 0; p < 3; ++p) {
        if (rx > 0) { blur_1d_h(buf, tmp, rx); buf.swap(tmp); }
        if (ry > 0) { blur_1d_v(buf, tmp, ry); buf.swap(tmp); }
    }
}

// Compute warm/red gum & eye protection mask (0 = normal shark skin, 1 = protected gum/eye)
inline std::vector<float> compute_shark_prot_mask(const ImageRGBA& img) {
    const int W = int(img.width), H = int(img.height);
    const size_t N = size_t(W) * H;
    std::vector<float> prot(N, 0.0f);
    for (size_t i = 0; i < N; ++i) {
        float r = img.pixels[i * 4 + 0] / 255.0f;
        float g = img.pixels[i * 4 + 1] / 255.0f;
        float b = img.pixels[i * 4 + 2] / 255.0f;
        float mx = std::max({r, g, b});
        float mn = std::min({r, g, b});
        float sat = (mx > 1e-4f) ? ((mx - mn) / mx) : 0.0f;
        // Warm/pink/red gums & interior mouth
        float red_m = std::clamp((r - b - 0.08f) / 0.12f, 0.0f, 1.0f);
        if ((r > g * 1.12f && sat > 0.16f) || red_m > 0.35f) {
            prot[i] = std::max(prot[i], std::max(red_m, 0.85f));
        }
    }
    fast_blur_f32(prot, W, H, std::max(2.0f, W / 256.0f), std::max(2.0f, H / 256.0f), false);
    for (float& v : prot) v = std::clamp(v * 1.35f, 0.0f, 1.0f);
    return prot;
}

// Photorealistic Shark Albedo Enhancement (clean C++ port of make_modern.py):
// - Removes destructive gamma=1.80..2.25 crush that turned 2001 gill stripes into black blocks!
// - Applies identical seamless calibration to BOTH body & head regions (zero neck color seam!)
// - Preserves each species' authentic markings (Tiger stripes, Blue indigo, Lemon gold, etc.)
// - Adds subtle dermal denticle micro-texture, organic dorsal mottling, and faint natural battle scars!
inline void enhance_shark_albedo(ImageRGBA& img, const std::string& species, const std::string& region) {
    if (img.empty()) return;
    if (region == "eye") {
        // Glossy deep obsidian shark cornea with subtle iris rim contrast (never pitch-zero crushed)
        for (size_t i = 0; i < img.pixels.size(); i += 4) {
            for (int c = 0; c < 3; ++c) {
                float v = (img.pixels[i + c] / 255.0f) * 0.22f;
                img.pixels[i + c] = static_cast<uint8_t>(std::clamp(int(std::lround(v * 255.0f)), 4, 90));
            }
        }
        return;
    }

    const int W = int(img.width), H = int(img.height);
    const size_t N = size_t(W) * H;
    const float sc = float(W) / 1024.0f;

    std::vector<float> lum(N), prot = compute_shark_prot_mask(img);
    for (size_t i = 0; i < N; ++i) {
        lum[i] = (0.30f * img.pixels[i * 4 + 0] + 0.59f * img.pixels[i * 4 + 1] + 0.11f * img.pixels[i * 4 + 2]) / 255.0f;
    }
    std::vector<float> lum_blur = lum;
    fast_blur_f32(lum_blur, W, H, 4.0f * sc, 4.0f * sc, false);
    std::vector<float> lum_macro = lum;
    fast_blur_f32(lum_macro, W, H, 28.0f * sc, 28.0f * sc, false);

    // Deterministic species seed (same seed for body & head so texture character matches seamlessly!)
    uint32_t seed = 31337u;
    for (char c : species) seed = seed * 131u + static_cast<uint8_t>(c);
    std::mt19937 rng(seed);
    std::normal_distribution<float> nd(0.0f, 1.0f);

    // 1. Fine dermal denticle grain (anisotropic elongated along UV X + isotropic micro-pores)
    std::vector<float> dent(N);
    for (size_t i = 0; i < N; ++i) dent[i] = nd(rng);
    fast_blur_f32(dent, W, H, 1.8f * sc, 0.55f * sc, true);
    double d_sum2 = 0.0;
    for (float v : dent) d_sum2 += double(v) * v;
    float d_inv = 1.0f / std::max(1e-4f, float(std::sqrt(d_sum2 / double(N))));
    for (float& v : dent) v *= d_inv;

    // 2. Low-frequency organic dorsal mottling (computed on 256x256 grid then bilinearly upsampled)
    constexpr int MW = 256;
    std::vector<float> m_lo(MW * MW);
    for (float& v : m_lo) v = nd(rng);
    fast_blur_f32(m_lo, MW, MW, 5.0f, 5.0f, true);
    double m_s2 = 0.0;
    for (float v : m_lo) m_s2 += double(v) * v;
    float m_inv = 1.0f / std::max(1e-4f, float(std::sqrt(m_s2 / double(MW * MW))));
    for (float& v : m_lo) v *= m_inv;

    auto sample_mottle = [&](int x, int y) -> float {
        float fx = float(x) * float(MW) / float(W);
        float fy = float(y) * float(MW) / float(H);
        int x0 = int(std::floor(fx)) & (MW - 1), y0 = int(std::floor(fy)) & (MW - 1);
        int x1 = (x0 + 1) & (MW - 1), y1 = (y0 + 1) & (MW - 1);
        float tx = fx - std::floor(fx), ty = fy - std::floor(fy);
        float a = m_lo[y0 * MW + x0] * (1.0f - tx) + m_lo[y0 * MW + x1] * tx;
        float b = m_lo[y1 * MW + x0] * (1.0f - tx) + m_lo[y1 * MW + x1] * tx;
        return a * (1.0f - ty) + b * ty;
    };

    // 3. Subtle healed scratch scars & 3-line battle rake marks on dark dorsal skin only
    std::vector<float> scar(N, 0.0f);
    std::vector<std::pair<int, int>> dark_cands;
    for (int y = int(H * 0.08f); y < int(H * 0.92f); y += 8) {
        for (int x = int(W * 0.08f); x < int(W * 0.92f); x += 8) {
            size_t idx = size_t(y) * W + x;
            if (lum_blur[idx] < 0.42f && lum_blur[idx] > 0.08f && prot[idx] < 0.05f) {
                dark_cands.push_back({x, y});
            }
        }
    }
    auto draw_scar = [&](float x0, float y0, float x1, float y1, int rad, float val) {
        int steps = std::max(4, int(std::hypot(x1 - x0, y1 - y0)));
        for (int s = 0; s <= steps; ++s) {
            float t = float(s) / float(steps);
            int cx = int(std::lround(x0 + (x1 - x0) * t + nd(rng) * 0.6f * sc));
            int cy = int(std::lround(y0 + (y1 - y0) * t + nd(rng) * 0.6f * sc));
            for (int dy = -rad; dy <= rad; ++dy) {
                int yy = cy + dy;
                if (yy < 0 || yy >= H) continue;
                for (int dx = -rad; dx <= rad; ++dx) {
                    int xx = cx + dx;
                    if (xx < 0 || xx >= W) continue;
                    float fall = std::max(0.0f, 1.0f - std::hypot(float(dx), float(dy)) / float(rad + 1));
                    float& dst = scar[size_t(yy) * W + xx];
                    dst = std::max(dst, val * fall);
                }
            }
        }
    };
    if (!dark_cands.empty()) {
        std::uniform_real_distribution<float> u01(0.0f, 1.0f);
        for (int i = 0; i < 14; ++i) {
            auto [sx, sy] = dark_cands[rng() % dark_cands.size()];
            float ang = nd(rng) * 0.45f + (u01(rng) < 0.5f ? 3.14159265f : 0.0f);
            float len = (45.0f + u01(rng) * 140.0f) * sc;
            int rad = std::max(1, int(std::lround((0.8f + u01(rng) * 1.1f) * sc)));
            draw_scar(float(sx), float(sy), sx + std::cos(ang) * len, sy + std::sin(ang) * len * 0.45f, rad, 0.35f + 0.30f * u01(rng));
        }
        for (int i = 0; i < 3; ++i) {
            auto [sx, sy] = dark_cands[rng() % dark_cands.size()];
            float ang = nd(rng) * 0.35f;
            float len = (35.0f + u01(rng) * 55.0f) * sc;
            for (int k = -1; k <= 1; ++k) {
                float ox = -std::sin(ang) * k * 5.0f * sc;
                float oy =  std::cos(ang) * k * 5.0f * sc;
                draw_scar(sx + ox, sy + oy, sx + ox + std::cos(ang) * len, sy + oy + std::sin(ang) * len, std::max(1, int(sc)), 0.45f);
            }
        }
        fast_blur_f32(scar, W, H, 0.9f * sc, 0.9f * sc, false);
    }

    // 4. Gentle natural calibration (NO 1.80..2.25 gamma crush! Lifts muddy dark gill bars slightly while
    //    keeping rich slate-blue dorsal & bright countershaded belly!)
    const float gentle_gamma = 1.12f; // Subtle natural tone (was destructive 1.80..2.25!)
    for (int y = 0; y < H; ++y) {
        for (int x = 0; x < W; ++x) {
            size_t i = size_t(y) * W + x;
            float skin = 1.0f - prot[i];
            float r = img.pixels[i * 4 + 0] / 255.0f;
            float g = img.pixels[i * 4 + 1] / 255.0f;
            float b = img.pixels[i * 4 + 2] / 255.0f;

            // Gentle tone curve with dark-floor lift (prevents painted 2001 gills from crushing to pitch black!)
            float rr = std::pow(std::clamp(r, 0.0f, 1.0f), gentle_gamma);
            float gg = std::pow(std::clamp(g, 0.0f, 1.0f), gentle_gamma);
            float bb = std::pow(std::clamp(b, 0.0f, 1.0f), gentle_gamma);
            // Soft dark-band lift: if pixel is locally much darker than surrounding skin (blurry 2001 gill shadow),
            // pull up the broad muddy halo while preserving crisp thin crease center!
            float dark_dip = std::max(0.0f, lum_macro[i] - lum[i]);
            if (dark_dip > 0.14f && skin > 0.5f) {
                float lift = (dark_dip - 0.14f) * 0.42f * skin;
                rr = std::min(1.0f, rr + lift * 0.85f);
                gg = std::min(1.0f, gg + lift * 0.95f);
                bb = std::min(1.0f, bb + lift * 1.05f);
            }

            // Crisp micro-detail preservation (high-pass detail from original + dermal denticles + mottling)
            float dark_w = std::clamp((0.55f - lum_blur[i]) / 0.30f, 0.0f, 1.0f);
            float mot = sample_mottle(x, y);
            float mul = 1.0f + (0.028f * dent[i] + 0.042f * mot * dark_w) * skin;
            rr *= mul; gg *= mul; bb *= mul;

            // Blend faint pale healed scars on dorsal skin
            float sc_a = scar[i] * skin * 0.42f;
            if (sc_a > 1e-4f) {
                rr = rr * (1.0f - sc_a) + 0.72f * sc_a;
                gg = gg * (1.0f - sc_a) + 0.73f * sc_a;
                bb = bb * (1.0f - sc_a) + 0.75f * sc_a;
            }

            // Protected gums & eyes keep clean upscaled original albedo with mild crispness
            float out_r = rr * skin + r * prot[i];
            float out_g = gg * skin + g * prot[i];
            float out_b = bb * skin + b * prot[i];

            img.pixels[i * 4 + 0] = static_cast<uint8_t>(std::clamp(int(std::lround(out_r * 255.0f)), 0, 255));
            img.pixels[i * 4 + 1] = static_cast<uint8_t>(std::clamp(int(std::lround(out_g * 255.0f)), 0, 255));
            img.pixels[i * 4 + 2] = static_cast<uint8_t>(std::clamp(int(std::lround(out_b * 255.0f)), 0, 255));
        }
    }
}

// Photorealistic Shark Normal Map (clean C++ port of SharkRemake/levels/s28t/s28t_mk.py!):
// - Removes countershading ridge (`0.35*G(0.8s) + 0.40*G(3s) + 0.08*G(10s) - G(30s)`)
// - Suppresses huge fake normal bulges over painted 2001 gill stripes!
// - Adds anisotropic elongated dermal denticle ridges + fine pores + subtle dorsal battle-scar grooves!
inline ImageRGBA synthesize_shark_normal_s28t(const ImageRGBA& albedo, const std::string& species, bool flip_green) {
    const int W = int(albedo.width), H = int(albedo.height);
    const size_t N = size_t(W) * H;
    const float s = float(W) / 1024.0f;

    std::vector<float> h(N), prot = compute_shark_prot_mask(albedo);
    for (size_t i = 0; i < N; ++i) {
        h[i] = (0.30f * albedo.pixels[i * 4 + 0] + 0.59f * albedo.pixels[i * 4 + 1] + 0.11f * albedo.pixels[i * 4 + 2]) / 255.0f;
    }

    // Multi-band base height matching s28t_mk.py:20 (eliminates broad countershading ridge & gill slabs!)
    std::vector<float> b0 = h, b1 = h, b2 = h, b3 = h;
    fast_blur_f32(b0, W, H, std::max(1.0f, 0.8f * s), std::max(1.0f, 0.8f * s), false);
    fast_blur_f32(b1, W, H, std::max(2.0f, 3.0f * s), std::max(2.0f, 3.0f * s), false);
    fast_blur_f32(b2, W, H, std::max(4.0f, 10.0f * s), std::max(4.0f, 10.0f * s), false);
    fast_blur_f32(b3, W, H, std::max(8.0f, 30.0f * s), std::max(8.0f, 30.0f * s), false);

    // Keep subtle fine albedo relief ONLY (dampen broad high-contrast gill-bar slopes so gills NEVER bulge!)
    std::vector<float> Hbase(N);
    for (size_t i = 0; i < N; ++i) {
        float raw = 0.35f * b0[i] + 0.40f * b1[i] + 0.08f * b2[i] - 0.83f * b3[i];
        // Soft-compress strong height swings (like painted black gill bars) via tanh so they stay delicate slits
        Hbase[i] = 0.028f * std::tanh(raw / 0.065f);
    }

    // Anisotropic elongated dermal denticle grain (s28t_mk.py:23-27)
    uint32_t seed = 28701u;
    for (char c : species) seed = seed * 131u + static_cast<uint8_t>(c);
    std::mt19937 rng(seed);
    std::normal_distribution<float> nd(0.0f, 1.0f);

    std::vector<float> g1(N), g2(N);
    for (size_t i = 0; i < N; ++i) { g1[i] = nd(rng); g2[i] = nd(rng); }
    fast_blur_f32(g1, W, H, std::max(2.0f, 3.5f * s), std::max(1.0f, 0.7f * s), true);
    fast_blur_f32(g2, W, H, std::max(1.0f, 0.8f * s), std::max(1.0f, 0.8f * s), true);

    auto norm_std = [](std::vector<float>& v) {
        double s2 = 0.0;
        for (float x : v) s2 += double(x) * x;
        float inv = 1.0f / std::max(1e-5f, float(std::sqrt(s2 / double(v.size()))));
        for (float& x : v) x *= inv;
    };
    norm_std(g1);
    norm_std(g2);

    // Subtle dorsal scar grooves (s28t_mk.py:43-51)
    std::vector<float> sc_buf(N, 0.0f);
    std::vector<std::pair<int, int>> cands;
    for (int y = int(H * 0.1f); y < int(H * 0.9f); y += 16) {
        for (int x = int(W * 0.1f); x < int(W * 0.9f); x += 16) {
            size_t idx = size_t(y) * W + x;
            if (b2[idx] < 0.35f && prot[idx] < 0.1f) cands.push_back({x, y});
        }
    }
    if (!cands.empty()) {
        std::uniform_real_distribution<float> u01(0.0f, 1.0f);
        for (int i = 0; i < 7; ++i) {
            auto [px, py] = cands[rng() % cands.size()];
            float ang = (u01(rng) - 0.5f) * 1.2f;
            float ln = (50.0f + u01(rng) * 90.0f) * s;
            int nlines = (i % 3 == 2) ? 3 : 1;
            for (int l = 0; l < nlines; ++l) {
                float ox = -std::sin(ang) * l * 5.0f * s;
                float oy =  std::cos(ang) * l * 5.0f * s;
                int steps = std::max(8, int(ln));
                for (int k = 0; k <= steps; ++k) {
                    float t = float(k) / float(steps);
                    int cx = int(std::lround(px + ox + std::cos(ang) * ln * t));
                    int cy = int(std::lround(py + oy + std::sin(ang) * ln * t));
                    int rad = std::max(1, int(std::lround(1.5f * s)));
                    for (int dy = -rad; dy <= rad; ++dy) {
                        int yy = cy + dy; if (yy < 0 || yy >= H) continue;
                        for (int dx = -rad; dx <= rad; ++dx) {
                            int xx = cx + dx; if (xx < 0 || xx >= W) continue;
                            float d2 = float(dx * dx + dy * dy) / float(rad * rad + 1);
                            sc_buf[size_t(yy) * W + xx] = std::min(sc_buf[size_t(yy) * W + xx], -std::exp(-d2 * 2.0f));
                        }
                    }
                }
            }
        }
        fast_blur_f32(sc_buf, W, H, std::max(1.0f, 0.6f * s), std::max(1.0f, 0.6f * s), false);
    }

    // Combine total height & compute clean tangent-space normal map (exact s28t_mk.py subtle tilt ~0.07)
    std::vector<float> Htot(N);
    for (size_t i = 0; i < N; ++i) {
        float m = 1.0f - prot[i];
        float grain = 0.75f * g1[i] + 0.25f * g2[i];
        Htot[i] = Hbase[i] + m * (grain * 0.0045f + sc_buf[i] * 0.0032f);
    }

    ImageRGBA out;
    out.width = albedo.width;
    out.height = albedo.height;
    out.pixels.resize(N * 4, 255);
    const float k = 14.0f * s;
    const float gy_sign = flip_green ? -1.0f : 1.0f;

    for (int y = 0; y < H; ++y) {
        int ym = std::max(0, y - 1), yp = std::min(H - 1, y + 1);
        for (int x = 0; x < W; ++x) {
            int xm = std::max(0, x - 1), xp = std::min(W - 1, x + 1);
            float gx = (Htot[size_t(y) * W + xp] - Htot[size_t(y) * W + xm]) * 0.5f;
            float gy = (Htot[size_t(yp) * W + x] - Htot[size_t(ym) * W + x]) * 0.5f;
            float nx = -gx * k;
            float ny = gy * k * gy_sign;
            float nz = 1.0f;
            float inv = 1.0f / std::sqrt(nx * nx + ny * ny + nz * nz);
            nx *= inv; ny *= inv; nz *= inv;
            size_t idx = (size_t(y) * W + x) * 4;
            out.pixels[idx + 0] = static_cast<uint8_t>(std::clamp(int(std::lround((nx * 0.5f + 0.5f) * 255.0f)), 0, 255));
            out.pixels[idx + 1] = static_cast<uint8_t>(std::clamp(int(std::lround((ny * 0.5f + 0.5f) * 255.0f)), 0, 255));
            out.pixels[idx + 2] = static_cast<uint8_t>(std::clamp(int(std::lround((nz * 0.5f + 0.5f) * 255.0f)), 0, 255));
            out.pixels[idx + 3] = 255;
        }
    }
    return out;
}

// Horizontal mirror flip for 2001 signs/billboards (`s24_signflip.py`: T_caution1 & T_bilboard1!)
inline void flip_image_horizontal(ImageRGBA& img, bool invert_normal_r = false) {
    if (img.empty()) return;
    const uint32_t W = img.width, H = img.height;
    for (uint32_t y = 0; y < H; ++y) {
        uint8_t* row = &img.pixels[size_t(y) * W * 4];
        for (uint32_t x = 0; x < W / 2; ++x) {
            uint32_t rx = W - 1 - x;
            for (int c = 0; c < 4; ++c) {
                std::swap(row[x * 4 + c], row[rx * 4 + c]);
            }
        }
        if (invert_normal_r) {
            for (uint32_t x = 0; x < W; ++x) {
                row[x * 4 + 0] = static_cast<uint8_t>(255 - row[x * 4 + 0]);
            }
        }
    }
}

// High-acutance edge-directed sign sharpening (2-scale unsharp mask for crisp readable text on signs/billboards!)
inline void sharpen_sign_texture(ImageRGBA& img, float hi_k = 1.15f, float md_k = 0.45f) {
    if (img.empty()) return;
    const int W = int(img.width), H = int(img.height);
    const size_t N = size_t(W) * H;
    std::vector<float> ch(N), b1(N), b2(N);
    for (int c = 0; c < 3; ++c) {
        for (size_t i = 0; i < N; ++i) ch[i] = img.pixels[i * 4 + c] / 255.0f;
        b1 = ch; fast_blur_f32(b1, W, H, 1.5f, 1.5f, false);
        b2 = ch; fast_blur_f32(b2, W, H, 4.0f, 4.0f, false);
        for (size_t i = 0; i < N; ++i) {
            float hi = ch[i] - b1[i];
            float md = b1[i] - b2[i];
            // Soft-clamp overshoot so text letters stay razor-crisp without ringing halos
            float v = ch[i] + std::clamp(hi * hi_k + md * md_k, -0.32f, 0.32f);
            img.pixels[i * 4 + c] = static_cast<uint8_t>(std::clamp(int(std::lround(v * 255.0f)), 0, 255));
        }
    }
}

// Anti-glare exposure balance + vivid contrast/saturation for bright coastal billboards (`T_bilboard1` [12]):
// Keeps "AMITY ISLAND WELCOMES / ANNUAL REGATTA JULY" crisp & readable under L_CaliforniaBeach SunBri=6.6!
inline void enhance_billboard_texture(ImageRGBA& img) {
    if (img.empty()) return;
    const size_t N = size_t(img.width) * img.height;
    for (size_t i = 0; i < N; ++i) {
        float r = img.pixels[i * 4 + 0] / 255.0f;
        float g = img.pixels[i * 4 + 1] / 255.0f;
        float b = img.pixels[i * 4 + 2] / 255.0f;
        // 1. S-curve contrast around mid-high pastel range + ~0.68x exposure pull-down so bright sky never clips white
        auto curve = [](float v) {
            float c = std::clamp((v - 0.50f) * 1.28f + 0.48f, 0.0f, 1.0f);
            return std::pow(c, 1.32f) * 0.78f;
        };
        r = curve(r); g = curve(g); b = curve(b);
        // 2. Gentle saturation lift (+28%) so navy lettering, sun, terracotta banner & surf pop crisply
        float lum = 0.299f * r + 0.587f * g + 0.114f * b;
        r = std::clamp(lum + (r - lum) * 1.28f, 0.0f, 1.0f);
        g = std::clamp(lum + (g - lum) * 1.28f, 0.0f, 1.0f);
        b = std::clamp(lum + (b - lum) * 1.28f, 0.0f, 1.0f);
        img.pixels[i * 4 + 0] = static_cast<uint8_t>(std::lround(r * 255.0f));
        img.pixels[i * 4 + 1] = static_cast<uint8_t>(std::lround(g * 255.0f));
        img.pixels[i * 4 + 2] = static_cast<uint8_t>(std::lround(b * 255.0f));
    }
    sharpen_sign_texture(img, 1.45f, 0.65f);
}

} // namespace shark
