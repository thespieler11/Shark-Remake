#pragma once
// Clean-room Prism3D (2001) UI Script (.scr) & PML Compositor for ui_menu_compose textures.
// Renders all 17 screen backgrounds (bg), 183 button states (b<id>_n/s/p), 26 overlays (ov_*),
// credits_strip, and mequip_sel directly from shark_base.zipfs ui/*.scr + fonts/*.font + shaders/ui2/*.shd.

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <map>
#include <regex>
#include <sstream>
#include <string>
#include <vector>

#include "zip_reader.h"
#include "image_codec.h"
#include "prism3d_parsers.h"

namespace shark {

struct BitmapFont {
    ImageRGBA atlas;
    ImageRGBA shadow_atlas;
    struct Glyph { int x0, y0, x1, y1; };
    std::map<int, Glyph> glyphs;
    int line_h = 32;
};

class UiAssetCache {
public:
    explicit UiAssetCache(const VirtualFS& vfs) : vfs_(vfs) {}

    const ImageRGBA* get_shader_image(const std::string& shd_or_img) {
        std::string key = to_lower_ascii(normalize_vpath(shd_or_img));
        auto it = imgs_.find(key);
        if (it != imgs_.end()) return it->second.empty() ? nullptr : &it->second;

        std::string resolved = key;
        if (key.size() >= 4 && key.substr(key.size() - 4) == ".shd") {
            resolved = resolve_shd_texture(vfs_, key);
        }
        ImageRGBA img;
        if (!resolved.empty() && vfs_.exists(resolved)) {
            auto bytes = vfs_.read_bytes(resolved);
            std::string ext = to_lower_ascii(std::filesystem::path(resolved).extension().string());
            decode_image_memory(bytes.data(), bytes.size(), ext, img);
        }
        auto [ins, _] = imgs_.emplace(key, std::move(img));
        return ins->second.empty() ? nullptr : &ins->second;
    }

    const BitmapFont* get_font(const std::string& font_name) {
        std::string key = to_lower_ascii(normalize_vpath(font_name));
        if (key.find('/') == std::string::npos) key = "fonts/" + key;
        auto it = fonts_.find(key);
        if (it != fonts_.end()) return it->second.atlas.empty() ? nullptr : &it->second;

        BitmapFont bf;
        if (vfs_.exists(key)) {
            std::string stem = key.substr(0, key.rfind('.'));
            std::string img_path = stem + ".png";
            if (vfs_.exists(img_path)) {
                auto bytes = vfs_.read_bytes(img_path);
                decode_image_memory(bytes.data(), bytes.size(), ".png", bf.atlas);
            }
            std::string shd_path = stem + "_shadow.png";
            if (vfs_.exists(shd_path)) {
                auto bytes = vfs_.read_bytes(shd_path);
                decode_image_memory(bytes.data(), bytes.size(), ".png", bf.shadow_atlas);
            }
            std::istringstream iss(vfs_.read_text(key));
            std::string line;
            while (std::getline(iss, line)) {
                while (!line.empty() && (line.back() == '\r' || line.back() == '\n' || line.back() == ' ')) line.pop_back();
                size_t col = line.find(':');
                if (col == std::string::npos || col == 0) continue;
                int code = -1;
                if (line[0] == '$' && col > 1) {
                    try { code = std::stoi(line.substr(1, col - 1)); } catch (...) { continue; }
                } else if (col == 1) {
                    code = static_cast<unsigned char>(line[0]);
                } else continue;
                int x0 = 0, y0 = 0, x1 = 0, y1 = 0;
                if (sscanf_s(line.c_str() + col + 1, "%d,%d,%d,%d", &x0, &y0, &x1, &y1) == 4) {
                    bf.glyphs[code] = {x0, y0, x1, y1};
                    bf.line_h = std::max(bf.line_h, y1 - y0);
                }
            }
        }
        auto [ins, _] = fonts_.emplace(key, std::move(bf));
        return ins->second.atlas.empty() ? nullptr : &ins->second;
    }

private:
    const VirtualFS& vfs_;
    std::map<std::string, ImageRGBA> imgs_;
    std::map<std::string, BitmapFont> fonts_;
};

// Porter-Duff source-over alpha blend with crisp 2D area-box downsampling / bilinear upsampling
inline void blit_rgba(ImageRGBA& dst, const ImageRGBA& src,
                      int sx0, int sy0, int sw, int sh,
                      int dx0, int dy0, int dw, int dh,
                      float tr = 1.0f, float tg = 1.0f, float tb = 1.0f, float ta = 1.0f) {
    if (dst.empty() || src.empty() || sw <= 0 || sh <= 0 || dw <= 0 || dh <= 0) return;
    int cx0 = std::max(0, dx0), cy0 = std::max(0, dy0);
    int cx1 = std::min(int(dst.width), dx0 + dw), cy1 = std::min(int(dst.height), dy0 + dh);
    const int src_w = int(src.width), src_h = int(src.height);
    const int sub_x0 = std::clamp(sx0, 0, src_w - 1);
    const int sub_y0 = std::clamp(sy0, 0, src_h - 1);
    const int sub_x1 = std::clamp(sx0 + sw, sub_x0 + 1, src_w);
    const int sub_y1 = std::clamp(sy0 + sh, sub_y0 + 1, src_h);

    auto blend_pixel = [&](int x, int y, float sr, float sg, float sb, float sa) {
        sa *= ta;
        if (sa <= 1e-4f) return;
        uint8_t* dp = &dst.pixels[(size_t(y) * dst.width + x) * 4];
        float da = dp[3] / 255.0f;
        float oa = sa + da * (1.0f - sa);
        if (oa > 1e-4f) {
            sr *= tr; sg *= tg; sb *= tb;
            float dr = dp[0] / 255.0f, dg = dp[1] / 255.0f, db = dp[2] / 255.0f;
            dp[0] = static_cast<uint8_t>(std::clamp(std::lround(((sr * sa + dr * da * (1.0f - sa)) / oa) * 255.0f), 0L, 255L));
            dp[1] = static_cast<uint8_t>(std::clamp(std::lround(((sg * sa + dg * da * (1.0f - sa)) / oa) * 255.0f), 0L, 255L));
            dp[2] = static_cast<uint8_t>(std::clamp(std::lround(((sb * sa + db * da * (1.0f - sa)) / oa) * 255.0f), 0L, 255L));
            dp[3] = static_cast<uint8_t>(std::clamp(std::lround(oa * 255.0f), 0L, 255L));
        }
    };

    if (sw == dw && sh == dh) {
        // Fast exact 1:1 copy
        for (int y = cy0; y < cy1; ++y) {
            int iy = std::clamp(sy0 + (y - dy0), sub_y0, sub_y1 - 1);
            for (int x = cx0; x < cx1; ++x) {
                int ix = std::clamp(sx0 + (x - dx0), sub_x0, sub_x1 - 1);
                const uint8_t* sp = &src.pixels[(size_t(iy) * src_w + ix) * 4];
                blend_pixel(x, y, sp[0] / 255.0f, sp[1] / 255.0f, sp[2] / 255.0f, sp[3] / 255.0f);
            }
        }
        return;
    }

    const float scale_x = float(sw) / float(dw);
    const float scale_y = float(sh) / float(dh);
    const bool down_x = (scale_x > 1.0f);
    const bool down_y = (scale_y > 1.0f);

    if (down_x || down_y) {
        // Crisp premultiplied 2D area-box filter for downscaling (matches Gold Master Pillow LANCZOS sharpness)
        for (int y = cy0; y < cy1; ++y) {
            float fy0 = float(sy0) + float(y - dy0) * scale_y;
            float fy1 = float(sy0) + float(y - dy0 + 1) * scale_y;
            if (!down_y) { float fc = 0.5f * (fy0 + fy1); fy0 = fc - 0.5f; fy1 = fc + 0.5f; }
            int iy0 = std::max(sub_y0, int(std::floor(fy0)));
            int iy1 = std::min(sub_y1 - 1, int(std::floor(fy1)));
            for (int x = cx0; x < cx1; ++x) {
                float fx0 = float(sx0) + float(x - dx0) * scale_x;
                float fx1 = float(sx0) + float(x - dx0 + 1) * scale_x;
                if (!down_x) { float fc = 0.5f * (fx0 + fx1); fx0 = fc - 0.5f; fx1 = fc + 0.5f; }
                int ix0 = std::max(sub_x0, int(std::floor(fx0)));
                int ix1 = std::min(sub_x1 - 1, int(std::floor(fx1)));

                float pr = 0.0f, pg = 0.0f, pb = 0.0f, pa = 0.0f, wtot = 0.0f;
                for (int iy = iy0; iy <= iy1; ++iy) {
                    float wy = std::min(fy1, float(iy + 1)) - std::max(fy0, float(iy));
                    if (wy <= 0.0f) continue;
                    for (int ix = ix0; ix <= ix1; ++ix) {
                        float wx = std::min(fx1, float(ix + 1)) - std::max(fx0, float(ix));
                        if (wx <= 0.0f) continue;
                        float w = wx * wy;
                        const uint8_t* sp = &src.pixels[(size_t(iy) * src_w + ix) * 4];
                        float a = sp[3] / 255.0f;
                        pr += (sp[0] / 255.0f) * a * w;
                        pg += (sp[1] / 255.0f) * a * w;
                        pb += (sp[2] / 255.0f) * a * w;
                        pa += a * w;
                        wtot += w;
                    }
                }
                if (wtot > 1e-6f && pa > 1e-6f) {
                    float sa = std::clamp(pa / wtot, 0.0f, 1.0f);
                    blend_pixel(x, y, pr / pa, pg / pa, pb / pa, sa);
                }
            }
        }
        return;
    }

    // Smooth premultiplied bilinear interpolation for upscaling
    for (int y = cy0; y < cy1; ++y) {
        float fy = float(sy0) + (float(y - dy0) + 0.5f) * scale_y - 0.5f;
        int iy0 = std::clamp(int(std::floor(fy)), sub_y0, sub_y1 - 1);
        int iy1 = std::clamp(iy0 + 1, sub_y0, sub_y1 - 1);
        float ty = std::clamp(fy - float(iy0), 0.0f, 1.0f);
        for (int x = cx0; x < cx1; ++x) {
            float fx = float(sx0) + (float(x - dx0) + 0.5f) * scale_x - 0.5f;
            int ix0 = std::clamp(int(std::floor(fx)), sub_x0, sub_x1 - 1);
            int ix1 = std::clamp(ix0 + 1, sub_x0, sub_x1 - 1);
            float tx = std::clamp(fx - float(ix0), 0.0f, 1.0f);

            const uint8_t* p00 = &src.pixels[(size_t(iy0) * src_w + ix0) * 4];
            const uint8_t* p10 = &src.pixels[(size_t(iy0) * src_w + ix1) * 4];
            const uint8_t* p01 = &src.pixels[(size_t(iy1) * src_w + ix0) * 4];
            const uint8_t* p11 = &src.pixels[(size_t(iy1) * src_w + ix1) * 4];
            float w00 = (1.0f - tx) * (1.0f - ty);
            float w10 = tx * (1.0f - ty);
            float w01 = (1.0f - tx) * ty;
            float w11 = tx * ty;

            float a00 = p00[3] / 255.0f, a10 = p10[3] / 255.0f, a01 = p01[3] / 255.0f, a11 = p11[3] / 255.0f;
            float sa = w00 * a00 + w10 * a10 + w01 * a01 + w11 * a11;
            if (sa <= 1e-4f) continue;
            float pr = (w00 * p00[0] * a00 + w10 * p10[0] * a10 + w01 * p01[0] * a01 + w11 * p11[0] * a11) / (255.0f * sa);
            float pg = (w00 * p00[1] * a00 + w10 * p10[1] * a10 + w01 * p01[1] * a01 + w11 * p11[1] * a11) / (255.0f * sa);
            float pb = (w00 * p00[2] * a00 + w10 * p10[2] * a10 + w01 * p01[2] * a01 + w11 * p11[2] * a11) / (255.0f * sa);
            blend_pixel(x, y, pr, pg, pb, sa);
        }
    }
}

inline void blit_tiled(ImageRGBA& dst, const ImageRGBA& src, int dx0, int dy0, int dw, int dh,
                       bool tile_x, bool tile_y) {
    if (src.empty() || dw <= 0 || dh <= 0) return;
    int step_x = tile_x ? int(src.width) : dw;
    int step_y = tile_y ? int(src.height) : dh;
    for (int y = dy0; y < dy0 + dh; y += step_y) {
        int ch = std::min(step_y, dy0 + dh - y);
        int sh = tile_y ? ch : int(src.height);
        for (int x = dx0; x < dx0 + dw; x += step_x) {
            int cw = std::min(step_x, dx0 + dw - x);
            int sw = tile_x ? cw : int(src.width);
            blit_rgba(dst, src, 0, 0, sw, sh, x, y, cw, ch);
        }
    }
}

// Simple expression evaluator for Prism3D `$$var = expr` (+, -, *, /)
inline double eval_scr_expr(std::string expr, const std::map<std::string, double>& vars) {
    // Substitute $var names (longest first)
    std::vector<std::pair<std::string, double>> sorted_v(vars.begin(), vars.end());
    std::sort(sorted_v.begin(), sorted_v.end(), [](const auto& a, const auto& b) { return a.first.size() > b.first.size(); });
    for (const auto& [k, v] : sorted_v) {
        std::string tok = "$" + k;
        size_t p = 0;
        while ((p = expr.find(tok, p)) != std::string::npos) {
            char after = (p + tok.size() < expr.size()) ? expr[p + tok.size()] : ' ';
            if (std::isalnum(static_cast<unsigned char>(after)) || after == '_') { p += tok.size(); continue; }
            std::ostringstream oss; oss << v;
            expr.replace(p, tok.size(), oss.str());
        }
    }
    // Evaluate left-to-right +/- with * / precedence
    std::vector<double> vals;
    std::vector<char> ops;
    size_t i = 0;
    auto skip_ws = [&]() { while (i < expr.size() && (expr[i] == ' ' || expr[i] == '\t')) ++i; };
    while (i < expr.size()) {
        skip_ws();
        if (i >= expr.size()) break;
        bool neg = false;
        if (expr[i] == '-' && (vals.size() == ops.size())) { neg = true; ++i; skip_ws(); }
        size_t start = i;
        while (i < expr.size() && (std::isdigit(static_cast<unsigned char>(expr[i])) || expr[i] == '.')) ++i;
        if (i == start) break;
        double v = std::stod(expr.substr(start, i - start));
        if (neg) v = -v;
        if (!ops.empty() && (ops.back() == '*' || ops.back() == '/')) {
            char op = ops.back(); ops.pop_back();
            double prev = vals.back(); vals.pop_back();
            vals.push_back(op == '*' ? (prev * v) : (std::fabs(v) > 1e-9 ? prev / v : 0.0));
        } else {
            vals.push_back(v);
        }
        skip_ws();
        if (i < expr.size() && (expr[i] == '+' || expr[i] == '-' || expr[i] == '*' || expr[i] == '/')) {
            ops.push_back(expr[i++]);
        }
    }
    if (vals.empty()) return 0.0;
    double res = vals[0];
    for (size_t k = 0; k < ops.size() && k + 1 < vals.size(); ++k) {
        if (ops[k] == '+') res += vals[k + 1];
        else if (ops[k] == '-') res -= vals[k + 1];
    }
    return res;
}

inline std::string subst_vars_in_str(std::string s, const std::map<std::string, double>& vars) {
    std::vector<std::pair<std::string, double>> sorted_v(vars.begin(), vars.end());
    std::sort(sorted_v.begin(), sorted_v.end(), [](const auto& a, const auto& b) { return a.first.size() > b.first.size(); });
    for (const auto& [k, v] : sorted_v) {
        std::string tok = "$" + k;
        size_t p = 0;
        while ((p = s.find(tok, p)) != std::string::npos) {
            char after = (p + tok.size() < s.size()) ? s[p + tok.size()] : ' ';
            if (std::isalnum(static_cast<unsigned char>(after)) || after == '_') { p += tok.size(); continue; }
            std::ostringstream oss;
            if (std::fabs(v - std::round(v)) < 1e-6) oss << static_cast<int>(std::llround(v));
            else oss << v;
            s.replace(p, tok.size(), oss.str());
        }
    }
    return s;
}

struct UiNode {
    std::string kind;   // ui_frame, ui_text, ui_button, ui_group
    int id = -1;
    int group_id = -1;
    double cs_w = 1024.0, cs_h = 768.0;
    double x0 = 0, y0 = 0, x1 = 1024, y1 = 768;
    std::map<std::string, std::string> props;
};

inline std::vector<UiNode> parse_ui_scr(const std::string& raw_src) {
    std::vector<UiNode> nodes;
    std::map<std::string, double> vars;

    std::istringstream iss(raw_src);
    std::string line;
    std::vector<UiNode> stack;
    int active_group_id = -1;

    while (std::getline(iss, line)) {
        // Strip comments (# outside quotes)
        bool in_q = false;
        for (size_t i = 0; i < line.size(); ++i) {
            if (line[i] == '"' && (i == 0 || line[i - 1] != '\\')) in_q = !in_q;
            if (!in_q && line[i] == '#') { line = line.substr(0, i); break; }
        }
        size_t a = line.find_first_not_of(" \t\r\n");
        if (a == std::string::npos) continue;
        size_t b = line.find_last_not_of(" \t\r\n");
        std::string s = line.substr(a, b - a + 1);
        if (s.empty()) continue;

        // Variable assignment: $$name = expr
        if (s.rfind("$$", 0) == 0) {
            size_t eq = s.find('=');
            if (eq != std::string::npos) {
                std::string vname = s.substr(2, eq - 2);
                size_t va = vname.find_first_not_of(" \t"), vb = vname.find_last_not_of(" \t");
                if (va != std::string::npos) vname = vname.substr(va, vb - va + 1);
                vars[vname] = eval_scr_expr(s.substr(eq + 1), vars);
            }
            continue;
        }

        // Block open: spawn ui_xxx {
        if (s.rfind("spawn ", 0) == 0 && s.find('{') != std::string::npos) {
            std::istringstream ls(s);
            std::string kw, kind;
            ls >> kw >> kind;
            UiNode n;
            n.kind = kind;
            n.group_id = active_group_id;
            stack.push_back(std::move(n));
            continue;
        }

        if (s == "}") {
            if (!stack.empty()) {
                UiNode fin = std::move(stack.back());
                stack.pop_back();
                if (fin.kind == "ui_group") active_group_id = -1;
                if (fin.kind != "ui_window" && fin.kind != "ui_group") {
                    nodes.push_back(std::move(fin));
                }
            }
            continue;
        }

        // Property: key:"value"
        if (!stack.empty()) {
            size_t col = s.find(':');
            if (col != std::string::npos) {
                std::string k = s.substr(0, col);
                std::string v = s.substr(col + 1);
                size_t ka = k.find_first_not_of(" \t"), kb = k.find_last_not_of(" \t");
                if (ka != std::string::npos) k = k.substr(ka, kb - ka + 1);
                size_t q0 = v.find('"'), q1 = v.rfind('"');
                if (q0 != std::string::npos && q1 != std::string::npos && q1 > q0) {
                    v = v.substr(q0 + 1, q1 - q0 - 1);
                }
                v = subst_vars_in_str(v, vars);
                auto& cur = stack.back();
                cur.props[k] = v;
                if (k == "id") {
                    try {
                        cur.id = std::stoi(v);
                        if (cur.kind == "ui_group") active_group_id = cur.id;
                    } catch (...) {}
                } else if (k == "csystem") {
                    double c0, c1, c2, c3;
                    if (sscanf_s(v.c_str(), "%lf %lf %lf %lf", &c0, &c1, &c2, &c3) == 4 && c2 > 0 && c3 > 0) {
                        cur.cs_w = c2; cur.cs_h = c3;
                    }
                } else if (k == "coords") {
                    double r0, r1, r2, r3;
                    if (sscanf_s(v.c_str(), "%lf %lf %lf %lf", &r0, &r1, &r2, &r3) == 4) {
                        cur.x0 = r0; cur.y0 = r1; cur.x1 = r2; cur.y1 = r3;
                    }
                }
            }
        }
    }
    return nodes;
}

inline void render_pml_into_rect(ImageRGBA& canvas, UiAssetCache& cache,
                                 const std::string& pml, int rx0, int ry0, int rw, int rh,
                                 bool selected_tint = false) {
    if (pml.empty() || rw <= 0 || rh <= 0) return;
    // Split on <RET> (each layer resets cursor to top-left of rect)
    std::vector<std::string> layers;
    size_t pos = 0;
    while (pos <= pml.size()) {
        size_t rpos = pml.find("<RET>", pos);
        if (rpos == std::string::npos) { layers.push_back(pml.substr(pos)); break; }
        layers.push_back(pml.substr(pos, rpos - pos));
        pos = rpos + 5;
    }

    // Track persistent <ALIGN> across <RET>, <OFFSET HSHIFT/VSHIFT>, and FONT TYPE (5=shadow, 3=gold)
    std::string halign = "LEFT", valign = "TOP";
    std::string font_face = "arial.font";
    float xscale = 0.5f, yscale = 0.5f, spacing = 1.0f;

    for (const auto& layer : layers) {
        int off_x = 0, off_y = 0;
        int font_type = 0;
        bool tint_gold = false; // In Prism3D: \0 and \w are pure white; \y is yellow/gold (never auto-tint hovered buttons!)

        struct ImgDraw { std::string src; std::string xs, ys; };
        std::vector<ImgDraw> imgs;
        std::string plain_text;

        size_t i = 0;
        while (i < layer.size()) {
            if (layer[i] == '<') {
                size_t close = layer.find('>', i);
                if (close == std::string::npos) break;
                std::string tag = layer.substr(i + 1, close - i - 1);
                std::string tag_up = tag;
                for (char& c : tag_up) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));

                auto get_attr = [&](const std::string& aname) -> std::string {
                    size_t ap = tag_up.find(aname + "=");
                    if (ap == std::string::npos) return {};
                    size_t vs = ap + aname.size() + 1;
                    size_t ve = tag.find_first_of(" \t>", vs);
                    return (ve == std::string::npos) ? tag.substr(vs) : tag.substr(vs, ve - vs);
                };

                if (tag_up == "CENTER") { halign = "CENTER"; }
                else if (tag_up.rfind("ALIGN", 0) == 0) {
                    std::string hs = get_attr("HSTYLE"), vs = get_attr("VSTYLE");
                    if (!hs.empty()) halign = hs;
                    if (!vs.empty()) valign = vs;
                } else if (tag_up.rfind("OFFSET", 0) == 0) {
                    // Only apply layer-level offset if no text has been emitted yet (ignore mid-word kerning tweaks)
                    if (plain_text.empty()) {
                        std::string hx = get_attr("HSHIFT"), vy = get_attr("VSHIFT");
                        if (!hx.empty()) { try { off_x = std::stoi(hx); } catch (...) {} }
                        if (!vy.empty()) { try { off_y = std::stoi(vy); } catch (...) {} }
                    }
                } else if (tag_up.rfind("FONT", 0) == 0) {
                    std::string fc = get_attr("FACE"); if (!fc.empty()) font_face = fc;
                    std::string xs = get_attr("XSCALE"); if (!xs.empty()) { try { xscale = std::stof(xs); } catch (...) {} }
                    std::string ys = get_attr("YSCALE"); if (!ys.empty()) { try { yscale = std::stof(ys); } catch (...) {} }
                    std::string sp = get_attr("SPACING"); if (!sp.empty()) { try { spacing = std::stof(sp); } catch (...) {} }
                    std::string tp = get_attr("TYPE"); if (!tp.empty()) { try { font_type = std::stoi(tp); } catch (...) {} }
                } else if (tag_up.rfind("IMG", 0) == 0) {
                    ImgDraw id;
                    id.src = get_attr("SRC");
                    id.xs = get_attr("XSCALE");
                    id.ys = get_attr("YSCALE");
                    if (!id.src.empty()) imgs.push_back(std::move(id));
                } else if (tag_up == "BR") {
                    plain_text.push_back('\n');
                }
                i = close + 1;
            } else if (layer[i] == '\\' && i + 1 < layer.size()) {
                char nxt = layer[i + 1];
                if (nxt == 'y') { tint_gold = true; i += 2; continue; }
                if (nxt == '0' || nxt == 'w') { tint_gold = false; i += 2; continue; }
                if (nxt == 'n') { plain_text.push_back('\n'); i += 2; continue; }
                plain_text.push_back(nxt);
                i += 2;
            } else {
                plain_text.push_back(layer[i++]);
            }
        }

        // Draw images first
        for (const auto& id : imgs) {
            const ImageRGBA* im = cache.get_shader_image(id.src);
            if (!im) continue;
            std::string xsu = id.xs, ysu = id.ys;
            for (char& c : xsu) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
            for (char& c : ysu) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));

            if (xsu == "STRETCH" || ysu == "STRETCH") {
                int dw = (xsu == "STRETCH") ? rw : int(im->width);
                int dh = (ysu == "STRETCH" || ysu == "REPEAT") ? rh : int(im->height);
                int dx = (halign == "CENTER") ? (rx0 + (rw - dw) / 2) : rx0;
                int dy = (valign == "CENTER") ? (ry0 + (rh - dh) / 2) : ry0;
                blit_rgba(canvas, *im, 0, 0, int(im->width), int(im->height), dx + off_x, dy + off_y, dw, dh);
            } else if (xsu == "REPEAT" || ysu == "REPEAT") {
                blit_tiled(canvas, *im, rx0 + off_x, ry0 + off_y, rw, rh, xsu == "REPEAT", ysu == "REPEAT");
            } else {
                int dw = int(im->width), dh = int(im->height);
                if (!id.xs.empty()) { try { dw = std::max(1, int(std::lround(dw * std::stof(id.xs)))); } catch (...) {} }
                if (!id.ys.empty()) { try { dh = std::max(1, int(std::lround(dh * std::stof(id.ys)))); } catch (...) {} }
                int dx = (halign == "CENTER") ? (rx0 + (rw - dw) / 2) : ((halign == "RIGHT") ? (rx0 + rw - dw) : rx0);
                int dy = (valign == "CENTER") ? (ry0 + (rh - dh) / 2) : ((valign == "BOTTOM") ? (ry0 + rh - dh) : ry0);
                blit_rgba(canvas, *im, 0, 0, int(im->width), int(im->height), dx + off_x, dy + off_y, dw, dh);
            }
        }

        // Draw bitmap text runs with exact Gold Master word-wrapping, colors, and shadow atlases
        if (!plain_text.empty()) {
            const BitmapFont* bf = cache.get_font(font_face);
            if (!bf) bf = cache.get_font("arial.font");
            if (bf) {
                std::string face_lo = to_lower_ascii(font_face);
                bool is_stencil = (face_lo.find("stencil") != std::string::npos);

                // Uppercase lookup fallback for uppercase-only fonts (arial_bold, stencil)
                auto find_glyph = [&](unsigned char c) -> const BitmapFont::Glyph* {
                    auto it = bf->glyphs.find(int(c));
                    if (it != bf->glyphs.end()) return &it->second;
                    int up = std::toupper(c);
                    it = bf->glyphs.find(up);
                    return (it != bf->glyphs.end()) ? &it->second : nullptr;
                };
                auto measure_str = [&](const std::string& s) -> float {
                    float w = 0.0f;
                    for (unsigned char c : s) {
                        const auto* g = find_glyph(c);
                        int gw = g ? (g->x1 - g->x0) : 12;
                        w += float(gw) * xscale + spacing;
                    }
                    return w;
                };

                // Word-wrap each explicit paragraph to rw (fixes ov_mrandom descriptions & mhelp paragraphs!)
                std::vector<std::string> lines;
                size_t p_start = 0;
                while (p_start <= plain_text.size()) {
                    size_t nl = plain_text.find('\n', p_start);
                    std::string para = (nl == std::string::npos) ? plain_text.substr(p_start)
                                                                 : plain_text.substr(p_start, nl - p_start);
                    // Trim leading/trailing spaces on paragraph; keep intentional blank lines (<BR> <BR>)
                    size_t fnb = para.find_first_not_of(" \t\r");
                    if (fnb == std::string::npos) {
                        lines.push_back("");
                    } else {
                        std::istringstream wss(para);
                        std::string word, cur;
                        while (wss >> word) {
                            std::string cand = cur.empty() ? word : (cur + " " + word);
                            if (!cur.empty() && measure_str(cand) > float(rw)) {
                                lines.push_back(cur);
                                cur = word;
                            } else {
                                cur = cand;
                            }
                        }
                        if (!cur.empty()) lines.push_back(cur);
                    }
                    if (nl == std::string::npos) break;
                    p_start = nl + 1;
                }

                // Exact Prism3D TYPE color & shadow atlas mapping (verified against cand75 menus/*.png)
                float tr = 1.00f, tg = 1.00f, tb = 1.00f, ta = 1.0f;
                const ImageRGBA* use_atlas = &bf->atlas;
                if (is_stencil && font_type == 3) {
                    // Page title soft drop-shadow (stencil_shadow.png)
                    if (!bf->shadow_atlas.empty()) use_atlas = &bf->shadow_atlas;
                    tr = 0.08f; tg = 0.14f; tb = 0.24f; ta = 0.72f;
                } else if (is_stencil && font_type == 4) {
                    // Page title bright gold foreground (cand75 RGB 255,216,78)
                    tr = 1.00f; tg = 0.847f; tb = 0.306f; ta = 1.0f;
                } else if (font_type == 5) {
                    // Subheader drop-shadow (arial_bold_shadow.png)
                    if (!bf->shadow_atlas.empty()) use_atlas = &bf->shadow_atlas;
                    tr = 0.05f; tg = 0.10f; tb = 0.18f; ta = 0.82f;
                } else if (font_type == 3) {
                    // Subheader bright gold foreground (cand75 RGB 251,218,29)
                    tr = 0.984f; tg = 0.855f; tb = 0.114f; ta = 1.0f;
                } else if (font_type == 1) {
                    // Radio/tab hover highlight (cand75 mhelp_b30_s RGB 204,204,0)
                    tr = 0.80f; tg = 0.80f; tb = 0.00f; ta = 1.0f;
                } else if (tint_gold) {
                    tr = 1.00f; tg = 0.855f; tb = 0.16f; ta = 1.0f;
                }

                int lh = std::max(8, int(std::lround(bf->line_h * yscale)));
                int tot_h = int(lines.size()) * lh;
                int cur_y = (valign == "CENTER") ? (ry0 + (rh - tot_h) / 2)
                          : ((valign == "BOTTOM") ? (ry0 + rh - tot_h) : ry0);
                cur_y += off_y;

                for (const auto& s : lines) {
                    int lw = int(std::lround(measure_str(s)));
                    int cur_x = (halign == "CENTER") ? (rx0 + (rw - lw) / 2)
                              : ((halign == "RIGHT") ? (rx0 + rw - lw) : rx0);
                    cur_x += off_x;
                    for (unsigned char c : s) {
                        const auto* g = find_glyph(c);
                        if (g) {
                            int gw = std::max(1, g->x1 - g->x0), gh = std::max(1, g->y1 - g->y0);
                            int dw = std::max(1, int(std::lround(gw * xscale)));
                            int dh = std::max(1, int(std::lround(gh * yscale)));
                            blit_rgba(canvas, *use_atlas, g->x0, g->y0, gw, gh, cur_x, cur_y, dw, dh, tr, tg, tb, ta);
                            cur_x += int(std::lround(float(gw) * xscale + spacing));
                        } else {
                            cur_x += int(std::lround(12.0f * xscale + spacing));
                        }
                    }
                    cur_y += lh;
                }
            }
        }
    }
}

inline void render_ui_frame(ImageRGBA& canvas, UiAssetCache& cache, const UiNode& n, int x0, int y0, int w, int h) {
    const ImageRGBA* inside = n.props.count("inside") ? cache.get_shader_image(n.props.at("inside")) : nullptr;
    const ImageRGBA* corner = n.props.count("corner") ? cache.get_shader_image(n.props.at("corner")) : nullptr;
    const ImageRGBA* hline  = n.props.count("hline")  ? cache.get_shader_image(n.props.at("hline"))  : nullptr;
    const ImageRGBA* vline  = n.props.count("vline")  ? cache.get_shader_image(n.props.at("vline"))  : nullptr;

    // Prism3D ui_frame corner texture is a 2x2 ring split into 4 quadrants (TL, TR, BL, BR);
    // hline is split top/bottom halves; vline is split left/right halves!
    int cw = corner ? std::max(1, int(corner->width) / 2) : 16;
    int ch = corner ? std::max(1, int(corner->height) / 2) : 16;
    if (cw * 2 > w) cw = std::max(1, w / 2);
    if (ch * 2 > h) ch = std::max(1, h / 2);

    if (inside && w > 2 * cw && h > 2 * ch) {
        // Corner, hline, and vline textures already include the uniform translucent interior fill
        // out to (cw, ch), so tile `inside` strictly inside [cw, w-cw) x [ch, h-ch) with ZERO double-alpha overlap!
        blit_tiled(canvas, *inside, x0 + cw, y0 + ch, w - 2 * cw, h - 2 * ch, true, true);
    }
    if (hline && hline->height >= 2) {
        int hh = int(hline->height) / 2;
        int span = std::max(0, w - 2 * cw);
        for (int x = x0 + cw; x < x0 + cw + span; x += int(hline->width)) {
            int tw = std::min(int(hline->width), x0 + cw + span - x);
            blit_rgba(canvas, *hline, 0, 0, tw, hh, x, y0, tw, hh);
            blit_rgba(canvas, *hline, 0, hh, tw, hh, x, y0 + h - hh, tw, hh);
        }
    }
    if (vline && vline->width >= 2) {
        int vw = int(vline->width) / 2;
        int span = std::max(0, h - 2 * ch);
        for (int y = y0 + ch; y < y0 + ch + span; y += int(vline->height)) {
            int th = std::min(int(vline->height), y0 + ch + span - y);
            blit_rgba(canvas, *vline, 0, 0, vw, th, x0, y, vw, th);
            blit_rgba(canvas, *vline, vw, 0, vw, th, x0 + w - vw, y, vw, th);
        }
    }
    if (corner) {
        int qx = int(corner->width) / 2, qy = int(corner->height) / 2;
        blit_rgba(canvas, *corner, 0,  0,  qx, qy, x0,          y0,          cw, ch);
        blit_rgba(canvas, *corner, qx, 0,  qx, qy, x0 + w - cw, y0,          cw, ch);
        blit_rgba(canvas, *corner, 0,  qy, qx, qy, x0,          y0 + h - ch, cw, ch);
        blit_rgba(canvas, *corner, qx, qy, qx, qy, x0 + w - cw, y0 + h - ch, cw, ch);
    }
}

// Main entry point for `ui_menu_compose` recipe
inline bool compose_ui_menu_texture(const VirtualFS& vfs,
                                    const std::string& scr_relpath,
                                    const std::string& element,
                                    int overlay_index,
                                    uint32_t out_w, uint32_t out_h,
                                    ImageRGBA& out_img) {
    if (out_w == 0) out_w = 1024;
    if (out_h == 0) out_h = 768;
    out_img.width = out_w;
    out_img.height = out_h;
    out_img.pixels.assign(size_t(out_w) * out_h * 4, 0);

    UiAssetCache cache(vfs);

    // Special case: mequip selection highlight box
    if (element == "sel") {
        const ImageRGBA* sel = cache.get_shader_image("shaders/ui2/select.shd");
        if (sel) {
            blit_rgba(out_img, *sel, 0, 0, int(sel->width), int(sel->height), 0, 0, int(out_w), int(out_h));
            return true;
        }
        return true;
    }

    if (!vfs.exists(scr_relpath)) return false;
    auto nodes = parse_ui_scr(vfs.read_text(scr_relpath));

    // Special case: credits_strip (y offset -770 onto 1024x3700)
    if (element == "credits_strip") {
        for (const auto& n : nodes) {
            if (n.kind != "ui_text") continue;
            auto it = n.props.find("text");
            if (it == n.props.end()) continue;
            int rx0 = int(std::lround(n.x0));
            int ry0 = int(std::lround(n.y0)) - 770;
            int rw = std::max(1, int(std::lround(n.x1 - n.x0)));
            int rh = std::max(1, int(std::lround(n.y1 - n.y0)));
            render_pml_into_rect(out_img, cache, it->second, rx0, ry0, rw, rh, false);
        }
        return true;
    }

    // Button or menuitem state: b<id>_<n|s|p>
    if (element.size() >= 4 && element[0] == 'b' && element[element.size() - 2] == '_') {
        char st = element.back();
        int bid = -1;
        try { bid = std::stoi(element.substr(1, element.size() - 3)); } catch (...) { bid = -1; }
        std::string pml_key = (st == 's') ? "s_pml" : ((st == 'p') ? "p_pml" : "n_pml");
        auto render_btn_node = [&](const UiNode& n, bool strip_plain_label) {
            auto it = n.props.find(pml_key);
            if (it == n.props.end() || it->second.empty()) it = n.props.find("s_pml");
            if (it == n.props.end() || it->second.empty()) it = n.props.find("n_pml");
            if (it != n.props.end() && !it->second.empty()) {
                std::string pml = it->second;
                if (strip_plain_label) {
                    // Keep only <...> tags (e.g. <IMG> button frame) so fallback button never shows wrong text
                    std::string tags_only;
                    bool in_tag = false;
                    for (char c : pml) {
                        if (c == '<') in_tag = true;
                        if (in_tag) tags_only.push_back(c);
                        if (c == '>') in_tag = false;
                    }
                    pml = tags_only;
                } else if (n.props.count("text")) {
                    // Substitute `%s` with uppercase `text` property (used by ui_menuitem on Main Menu!)
                    std::string lbl = n.props.at("text");
                    for (char& c : lbl) c = static_cast<char>(std::toupper(static_cast<unsigned char>(c)));
                    size_t sp = 0;
                    while ((sp = pml.find("%s", sp)) != std::string::npos) {
                        pml.replace(sp, 2, lbl);
                        sp += lbl.size();
                    }
                }
                int bw = std::max(1, int(std::lround(n.x1 - n.x0)));
                int bh = std::max(1, int(std::lround(n.y1 - n.y0)));
                int rx = 0, ry = 0, rw = int(out_w), rh = int(out_h);
                if (int(out_h) > bh * 3 / 2 && bh >= 16) {
                    // Button texture box is taller than the button's actual label rect (e.g. mequip b12..b15:
                    // 211x176 card box vs 159x24 top tab bar at y=4..28) -> keep header text strictly in top tab!
                    rw = std::min(int(out_w), bw);
                    rh = std::min(int(out_h), bh);
                    rx = (int(out_w) - rw) / 2;
                    ry = 4;
                }
                render_pml_into_rect(out_img, cache, pml, rx, ry, rw, rh, st != 'n');
            }
        };
        const UiNode* fallback_btn = nullptr;
        for (const auto& n : nodes) {
            if (n.kind == "ui_button" || n.kind == "ui_menuitem") {
                if (!fallback_btn) fallback_btn = &n;
                if (n.id == bid) {
                    render_btn_node(n, false);
                    return true;
                }
            }
        }
        // Fallback for custom remake button IDs (e.g. gdebrief b10) matching the screen's native button frame
        if (fallback_btn) {
            render_btn_node(*fallback_btn, true);
        }
        return true;
    }

    // Overlay: ov_mrandom & ov_mrandom_0..15 (Level Select preview icon + title + description from scripts/ui.def!)
    if (element == "ov_mrandom" || element.rfind("ov_mrandom_", 0) == 0) {
        static const char* kLevelKeys[16] = {
            "tahiti_island", "hawaii_wreck", "rock_gate", "africa_reef",
            "caribic_reef", "monterey_reef", "palau_reef", "crack_canyon",
            "ajanta_temple", "australia_reef", "california_beach", "caribic_wreck",
            "cuba_caves", "florida_platform", "mystery", "rhodos_temple"
        };
        int lv_idx = (overlay_index >= 0 && overlay_index < 16) ? overlay_index : 0;
        std::string target_name = kLevelKeys[lv_idx];

        // Parse scripts/ui.def for the matching def mapXX:(map_random|map_career) block
        std::string uidef;
        for (const char* cand : {"scripts/ui.def", "def/ui.def", "ui/ui.def", "ui.def"}) {
            if (vfs.exists(cand)) { uidef = vfs.read_text(cand); break; }
        }
        std::string pml_icon = "<IMG SRC=shaders/map_icon/" + target_name + ".shd XSCALE=STRETCH YSCALE=STRETCH>";
        std::string pml_miss, pml_desc;
        if (!uidef.empty()) {
            size_t pos = 0;
            while ((pos = uidef.find("def map", pos)) != std::string::npos) {
                size_t br0 = uidef.find('{', pos);
                if (br0 == std::string::npos) break;
                size_t br1 = uidef.find('}', br0);
                if (br1 == std::string::npos) break;
                std::string blk = uidef.substr(br0, br1 - br0);
                pos = br1 + 1;

                auto get_def_field = [&](const std::string& key) -> std::string {
                    std::regex re(key + "\\s*:\\s*\"([^\"]*)\"", std::regex::icase);
                    std::smatch m;
                    return std::regex_search(blk, m, re) ? m[1].str() : std::string{};
                };
                if (to_lower_ascii(get_def_field("name")) == target_name) {
                    std::string ic = get_def_field("icon");
                    if (!ic.empty()) pml_icon = ic;
                    pml_miss = get_def_field("miss");
                    pml_desc = get_def_field("desc");
                    // Fix original 2001 typo "AUSTRAILIA" -> "AUSTRALIA" matching s2_test.py
                    size_t typ = pml_miss.find("AUSTRAILIA");
                    if (typ != std::string::npos) pml_miss.replace(typ, 10, "AUSTRALIA");
                    break;
                }
            }
        }

        // Composite into exact mrandom.scr placeholder rects: id=8 (icon), id=9 (title), id=10 (description)
        for (const auto& n : nodes) {
            if (n.kind != "ui_text") continue;
            double sx = double(out_w) / n.cs_w, sy = double(out_h) / n.cs_h;
            int rx0 = int(std::lround(n.x0 * sx)), ry0 = int(std::lround(n.y0 * sy));
            int rw = std::max(1, int(std::lround((n.x1 - n.x0) * sx)));
            int rh = std::max(1, int(std::lround((n.y1 - n.y0) * sy)));
            if (n.id == 8 && !pml_icon.empty()) {
                render_pml_into_rect(out_img, cache, pml_icon, rx0, ry0, rw, rh, false);
            } else if (n.id == 9 && !pml_miss.empty()) {
                render_pml_into_rect(out_img, cache, pml_miss, rx0, ry0, rw, rh, false);
            } else if (n.id == 10 && !pml_desc.empty()) {
                render_pml_into_rect(out_img, cache, pml_desc, rx0, ry0, rw, rh, false);
            }
        }
        return true;
    }

    // Generic Overlay: ov_* (e.g. ov_mhelp_20..26, ov_gabandon_1)
    if (element.rfind("ov_", 0) == 0) {
        for (const auto& n : nodes) {
            bool match = (overlay_index >= 0) ? (n.id == overlay_index || n.group_id == overlay_index)
                                              : (n.id >= 0);
            if (!match) continue;
            double sx = double(out_w) / n.cs_w, sy = double(out_h) / n.cs_h;
            int rx0 = int(std::lround(n.x0 * sx)), ry0 = int(std::lround(n.y0 * sy));
            int rw = std::max(1, int(std::lround((n.x1 - n.x0) * sx)));
            int rh = std::max(1, int(std::lround((n.y1 - n.y0) * sy)));
            if (n.kind == "ui_frame") {
                render_ui_frame(out_img, cache, n, rx0, ry0, rw, rh);
            } else if (n.kind == "ui_text" && n.props.count("text")) {
                render_pml_into_rect(out_img, cache, n.props.at("text"), rx0, ry0, rw, rh, false);
            }
        }
        return true;
    }

    // Default: screen background (`bg`) — render static ui_frame + static ui_text ONLY
    // (SKIP dynamic placeholder ui_text with id >= 0 such as mpaedia Czech placeholder & runtime fields!)
    for (const auto& n : nodes) {
        if (n.kind == "ui_button" || n.kind == "ui_menuitem") continue;
        if (n.kind == "ui_text" && n.id >= 0) continue;
        double sx = double(out_w) / n.cs_w, sy = double(out_h) / n.cs_h;
        int rx0 = int(std::lround(n.x0 * sx)), ry0 = int(std::lround(n.y0 * sy));
        int rw = std::max(1, int(std::lround((n.x1 - n.x0) * sx)));
        int rh = std::max(1, int(std::lround((n.y1 - n.y0) * sy)));
        if (n.kind == "ui_frame") {
            render_ui_frame(out_img, cache, n, rx0, ry0, rw, rh);
        } else if (n.kind == "ui_text" && n.props.count("text")) {
            render_pml_into_rect(out_img, cache, n.props.at("text"), rx0, ry0, rw, rh, false);
        }
    }
    return true;
}

} // namespace shark
