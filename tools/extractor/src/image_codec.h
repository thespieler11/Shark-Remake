#pragma once
// Clean-room image codec (WIC PNG/JPG/BMP + pure C++ TGA/DDS) & deterministic
// upscaling / alpha-bleed / normal-map / roughness-map synthesis (Windows x64, zero deps).

#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <wincodec.h>
#include <objbase.h>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <string>
#include <vector>

#pragma comment(lib, "windowscodecs.lib")
#pragma comment(lib, "ole32.lib")

namespace shark {

struct ImageRGBA {
    uint32_t width = 0;
    uint32_t height = 0;
    std::vector<uint8_t> pixels; // width * height * 4 (R, G, B, A)

    bool empty() const { return width == 0 || height == 0 || pixels.size() < size_t(width) * height * 4; }

    bool has_meaningful_alpha() const {
        if (empty()) return false;
        size_t total = size_t(width) * height;
        for (size_t i = 0; i < total; ++i) {
            if (pixels[i * 4 + 3] < 254) return true;
        }
        return false;
    }
};

// Process-wide WIC factory (COM MTA thread-safe; explicitly initialized & released in main()
// AFTER all worker threads join and BEFORE CoUninitialize() — zero thread_local COM teardown races!)
inline IWICImagingFactory*& global_wic_factory_slot() {
    static IWICImagingFactory* s_factory = nullptr;
    return s_factory;
}

inline bool init_global_wic() {
    auto& fac = global_wic_factory_slot();
    if (fac) return true;
    HRESULT hr = CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER,
                                  IID_PPV_ARGS(&fac));
    return SUCCEEDED(hr) && fac != nullptr;
}

inline void shutdown_global_wic() {
    auto& fac = global_wic_factory_slot();
    if (fac) {
        fac->Release();
        fac = nullptr;
    }
}

inline IWICImagingFactory* thread_wic_factory() {
    return global_wic_factory_slot();
}

// ---------------------------------------------------------------------------
// Pure C++ TGA Decoder (uncompressed & RLE, 8/16/24/32-bit, colormap/RGB/gray)
// ---------------------------------------------------------------------------
inline bool decode_tga_memory(const uint8_t* data, size_t len, ImageRGBA& out) {
    if (len < 18) return false;
    uint8_t id_len = data[0];
    uint8_t cmap_type = data[1];
    uint8_t img_type = data[2];
    uint16_t cmap_first = uint16_t(data[3]) | (uint16_t(data[4]) << 8);
    uint16_t cmap_len = uint16_t(data[5]) | (uint16_t(data[6]) << 8);
    uint8_t cmap_bpp = data[7];
    uint16_t width = uint16_t(data[12]) | (uint16_t(data[13]) << 8);
    uint16_t height = uint16_t(data[14]) | (uint16_t(data[15]) << 8);
    uint8_t bpp = data[16];
    uint8_t desc = data[17];

    if (width == 0 || height == 0 || width > 16384 || height > 16384) return false;
    bool rle = (img_type == 9 || img_type == 10 || img_type == 11);
    uint8_t base_type = rle ? static_cast<uint8_t>(img_type - 8) : img_type;
    if (base_type != 1 && base_type != 2 && base_type != 3) return false;

    size_t off = 18 + id_len;
    if (off > len) return false;

    size_t cmap_entry_bytes = (cmap_bpp + 7) / 8;
    const uint8_t* cmap_ptr = nullptr;
    if (cmap_type == 1 && cmap_len > 0) {
        size_t cmap_bytes = size_t(cmap_len) * cmap_entry_bytes;
        if (off + cmap_bytes > len) return false;
        cmap_ptr = data + off;
        off += cmap_bytes;
    }

    size_t pix_bytes = (bpp + 7) / 8;
    if (pix_bytes == 0 || pix_bytes > 4) return false;

    auto read_color = [&](const uint8_t* p, uint8_t bitdepth, uint8_t rgba[4]) {
        if (bitdepth == 32) {
            rgba[0] = p[2]; rgba[1] = p[1]; rgba[2] = p[0]; rgba[3] = p[3];
        } else if (bitdepth == 24) {
            rgba[0] = p[2]; rgba[1] = p[1]; rgba[2] = p[0]; rgba[3] = 255;
        } else if (bitdepth == 16 || bitdepth == 15) {
            uint16_t v = uint16_t(p[0]) | (uint16_t(p[1]) << 8);
            rgba[0] = static_cast<uint8_t>(((v >> 10) & 31) * 255 / 31);
            rgba[1] = static_cast<uint8_t>(((v >> 5) & 31) * 255 / 31);
            rgba[2] = static_cast<uint8_t>((v & 31) * 255 / 31);
            rgba[3] = (bitdepth == 16 && (desc & 0x0F)) ? ((v & 0x8000) ? 255 : 0) : 255;
        } else {
            rgba[0] = rgba[1] = rgba[2] = p[0]; rgba[3] = 255;
        }
    };

    auto decode_pixel = [&](const uint8_t* p, uint8_t rgba[4]) {
        if (base_type == 1 && cmap_ptr) {
            uint32_t idx = (pix_bytes == 1) ? p[0] : (uint32_t(p[0]) | (uint32_t(p[1]) << 8));
            if (idx >= cmap_first && idx - cmap_first < cmap_len) {
                read_color(cmap_ptr + (idx - cmap_first) * cmap_entry_bytes, cmap_bpp, rgba);
            } else {
                rgba[0] = rgba[1] = rgba[2] = 0; rgba[3] = 255;
            }
        } else if (base_type == 3) {
            rgba[0] = rgba[1] = rgba[2] = p[0];
            rgba[3] = (pix_bytes == 2) ? p[1] : 255;
        } else {
            read_color(p, bpp, rgba);
        }
    };

    size_t total = size_t(width) * height;
    std::vector<uint8_t> raw(total * 4);
    size_t out_idx = 0;

    if (!rle) {
        if (off + total * pix_bytes > len) return false;
        for (size_t i = 0; i < total; ++i) {
            decode_pixel(data + off + i * pix_bytes, &raw[i * 4]);
        }
    } else {
        while (out_idx < total && off < len) {
            uint8_t hdr = data[off++];
            size_t count = (hdr & 0x7F) + 1;
            if (hdr & 0x80) {
                if (off + pix_bytes > len) return false;
                uint8_t rgba[4];
                decode_pixel(data + off, rgba);
                off += pix_bytes;
                for (size_t k = 0; k < count && out_idx < total; ++k, ++out_idx) {
                    std::memcpy(&raw[out_idx * 4], rgba, 4);
                }
            } else {
                if (off + count * pix_bytes > len) return false;
                for (size_t k = 0; k < count && out_idx < total; ++k, ++out_idx) {
                    decode_pixel(data + off, &raw[out_idx * 4]);
                    off += pix_bytes;
                }
            }
        }
        if (out_idx < total) return false;
    }

    bool top_origin = (desc & 0x20) != 0;
    bool right_origin = (desc & 0x10) != 0;
    out.width = width;
    out.height = height;
    out.pixels.resize(total * 4);
    for (uint32_t y = 0; y < height; ++y) {
        uint32_t sy = top_origin ? y : (height - 1 - y);
        for (uint32_t x = 0; x < width; ++x) {
            uint32_t sx = right_origin ? (width - 1 - x) : x;
            std::memcpy(&out.pixels[(size_t(y) * width + x) * 4],
                        &raw[(size_t(sy) * width + sx) * 4], 4);
        }
    }
    return true;
}

// ---------------------------------------------------------------------------
// Pure C++ DDS Decoder (DXT1 / DXT3 / DXT5 / Uncompressed BGRA/RGBA)
// ---------------------------------------------------------------------------
namespace dds_detail {

inline void unpack_565(uint16_t c, uint8_t rgb[3]) {
    uint8_t r = static_cast<uint8_t>((c >> 11) & 31);
    uint8_t g = static_cast<uint8_t>((c >> 5) & 63);
    uint8_t b = static_cast<uint8_t>(c & 31);
    rgb[0] = static_cast<uint8_t>((r << 3) | (r >> 2));
    rgb[1] = static_cast<uint8_t>((g << 2) | (g >> 4));
    rgb[2] = static_cast<uint8_t>((b << 3) | (b >> 2));
}

inline void decode_bc1_block(const uint8_t* blk, uint8_t out_rgba[16][4], bool allow_alpha) {
    uint16_t c0 = uint16_t(blk[0]) | (uint16_t(blk[1]) << 8);
    uint16_t c1 = uint16_t(blk[2]) | (uint16_t(blk[3]) << 8);
    uint8_t pal[4][4];
    unpack_565(c0, pal[0]); pal[0][3] = 255;
    unpack_565(c1, pal[1]); pal[1][3] = 255;
    if (!allow_alpha || c0 > c1) {
        for (int k = 0; k < 3; ++k) {
            pal[2][k] = static_cast<uint8_t>((2 * pal[0][k] + pal[1][k] + 1) / 3);
            pal[3][k] = static_cast<uint8_t>((pal[0][k] + 2 * pal[1][k] + 1) / 3);
        }
        pal[2][3] = 255; pal[3][3] = 255;
    } else {
        for (int k = 0; k < 3; ++k) {
            pal[2][k] = static_cast<uint8_t>((pal[0][k] + pal[1][k]) / 2);
            pal[3][k] = 0;
        }
        pal[2][3] = 255; pal[3][3] = 0;
    }
    uint32_t bits = uint32_t(blk[4]) | (uint32_t(blk[5]) << 8) | (uint32_t(blk[6]) << 16) | (uint32_t(blk[7]) << 24);
    for (int i = 0; i < 16; ++i) {
        int code = (bits >> (i * 2)) & 3;
        std::memcpy(out_rgba[i], pal[code], 4);
    }
}

inline void decode_bc3_alpha(const uint8_t* blk, uint8_t out_a[16]) {
    uint8_t a[8];
    a[0] = blk[0]; a[1] = blk[1];
    if (a[0] > a[1]) {
        for (int i = 1; i <= 6; ++i) a[i + 1] = static_cast<uint8_t>(((7 - i) * a[0] + i * a[1] + 3) / 7);
    } else {
        for (int i = 1; i <= 4; ++i) a[i + 1] = static_cast<uint8_t>(((5 - i) * a[0] + i * a[1] + 2) / 5);
        a[6] = 0; a[7] = 255;
    }
    uint64_t bits = 0;
    for (int i = 0; i < 6; ++i) bits |= uint64_t(blk[2 + i]) << (i * 8);
    for (int i = 0; i < 16; ++i) out_a[i] = a[(bits >> (i * 3)) & 7];
}

} // namespace dds_detail

inline bool decode_dds_memory(const uint8_t* data, size_t len, ImageRGBA& out) {
    if (len < 128 || std::memcmp(data, "DDS ", 4) != 0) return false;
    auto rd32 = [](const uint8_t* p) -> uint32_t {
        return uint32_t(p[0]) | (uint32_t(p[1]) << 8) | (uint32_t(p[2]) << 16) | (uint32_t(p[3]) << 24);
    };
    uint32_t height = rd32(data + 12);
    uint32_t width = rd32(data + 16);
    uint32_t pf_flags = rd32(data + 80);
    uint32_t fourcc = rd32(data + 84);
    uint32_t rgb_bits = rd32(data + 88);
    uint32_t rmask = rd32(data + 92);
    if (width == 0 || height == 0 || width > 16384 || height > 16384) return false;

    const uint8_t* src = data + 128;
    size_t avail = len - 128;

    out.width = width;
    out.height = height;
    out.pixels.assign(size_t(width) * height * 4, 255);

    if (pf_flags & 0x4) { // DDPF_FOURCC
        bool is_dxt1 = (fourcc == 0x31545844u); // "DXT1"
        bool is_dxt3 = (fourcc == 0x33545844u); // "DXT3"
        bool is_dxt5 = (fourcc == 0x35545844u); // "DXT5"
        if (!is_dxt1 && !is_dxt3 && !is_dxt5) return false;
        uint32_t bw = (width + 3) / 4;
        uint32_t bh = (height + 3) / 4;
        size_t bsize = is_dxt1 ? 8 : 16;
        if (size_t(bw) * bh * bsize > avail) return false;

        for (uint32_t by = 0; by < bh; ++by) {
            for (uint32_t bx = 0; bx < bw; ++bx) {
                const uint8_t* blk = src + (size_t(by) * bw + bx) * bsize;
                uint8_t rgba[16][4];
                if (is_dxt1) {
                    dds_detail::decode_bc1_block(blk, rgba, true);
                } else if (is_dxt3) {
                    dds_detail::decode_bc1_block(blk + 8, rgba, false);
                    for (int i = 0; i < 16; ++i) {
                        uint8_t nib = (i & 1) ? (blk[i / 2] >> 4) : (blk[i / 2] & 0x0F);
                        rgba[i][3] = static_cast<uint8_t>(nib * 17);
                    }
                } else {
                    uint8_t a[16];
                    dds_detail::decode_bc3_alpha(blk, a);
                    dds_detail::decode_bc1_block(blk + 8, rgba, false);
                    for (int i = 0; i < 16; ++i) rgba[i][3] = a[i];
                }
                for (uint32_t py = 0; py < 4; ++py) {
                    uint32_t y = by * 4 + py;
                    if (y >= height) continue;
                    for (uint32_t px = 0; px < 4; ++px) {
                        uint32_t x = bx * 4 + px;
                        if (x >= width) continue;
                        std::memcpy(&out.pixels[(size_t(y) * width + x) * 4], rgba[py * 4 + px], 4);
                    }
                }
            }
        }
        return true;
    } else if (rgb_bits == 32 || rgb_bits == 24) {
        size_t step = rgb_bits / 8;
        if (size_t(width) * height * step > avail) return false;
        bool bgra = (rmask == 0x00FF0000u);
        for (size_t i = 0; i < size_t(width) * height; ++i) {
            const uint8_t* p = src + i * step;
            out.pixels[i * 4 + 0] = bgra ? p[2] : p[0];
            out.pixels[i * 4 + 1] = p[1];
            out.pixels[i * 4 + 2] = bgra ? p[0] : p[2];
            out.pixels[i * 4 + 3] = (step == 4) ? p[3] : 255;
        }
        return true;
    }
    return false;
}

// ---------------------------------------------------------------------------
// WIC Decoder (PNG / JPG / BMP / TIF / GIF) & WIC PNG Encoder
// ---------------------------------------------------------------------------
inline bool decode_wic_memory(const uint8_t* data, size_t len, ImageRGBA& out) {
    IWICImagingFactory* fac = thread_wic_factory();
    if (!fac) return false;

    IWICStream* stream = nullptr;
    if (FAILED(fac->CreateStream(&stream))) return false;
    HRESULT hr = stream->InitializeFromMemory(const_cast<BYTE*>(data), static_cast<DWORD>(len));
    if (FAILED(hr)) { stream->Release(); return false; }

    IWICBitmapDecoder* decoder = nullptr;
    hr = fac->CreateDecoderFromStream(stream, nullptr, WICDecodeMetadataCacheOnLoad, &decoder);
    stream->Release();
    if (FAILED(hr)) return false;

    IWICBitmapFrameDecode* frame = nullptr;
    hr = decoder->GetFrame(0, &frame);
    decoder->Release();
    if (FAILED(hr)) return false;

    UINT w = 0, h = 0;
    frame->GetSize(&w, &h);
    if (w == 0 || h == 0) { frame->Release(); return false; }

    IWICFormatConverter* conv = nullptr;
    hr = fac->CreateFormatConverter(&conv);
    if (FAILED(hr)) { frame->Release(); return false; }

    hr = conv->Initialize(frame, GUID_WICPixelFormat32bppRGBA, WICBitmapDitherTypeNone,
                          nullptr, 0.0, WICBitmapPaletteTypeCustom);
    frame->Release();
    if (FAILED(hr)) { conv->Release(); return false; }

    out.width = w;
    out.height = h;
    out.pixels.resize(size_t(w) * h * 4);
    hr = conv->CopyPixels(nullptr, w * 4, static_cast<UINT>(out.pixels.size()), out.pixels.data());
    conv->Release();
    return SUCCEEDED(hr);
}

inline bool decode_image_memory(const uint8_t* data, size_t len, const std::string& ext_lower, ImageRGBA& out) {
    if (ext_lower == ".tga") {
        return decode_tga_memory(data, len, out);
    }
    if (ext_lower == ".dds") {
        return decode_dds_memory(data, len, out);
    }
    if (decode_wic_memory(data, len, out)) return true;
    // Fallback try DDS then TGA
    if (decode_dds_memory(data, len, out)) return true;
    return decode_tga_memory(data, len, out);
}

inline bool save_png_file(const std::filesystem::path& path, const ImageRGBA& img, bool force_rgba = true) {
    if (img.empty()) return false;
    IWICImagingFactory* fac = thread_wic_factory();
    if (!fac) return false;

    std::error_code ec;
    std::filesystem::create_directories(path.parent_path(), ec);

    IWICStream* stream = nullptr;
    if (FAILED(fac->CreateStream(&stream))) return false;
    HRESULT hr = stream->InitializeFromFilename(path.wstring().c_str(), GENERIC_WRITE);
    if (FAILED(hr)) { stream->Release(); return false; }

    IWICBitmapEncoder* enc = nullptr;
    hr = fac->CreateEncoder(GUID_ContainerFormatPng, nullptr, &enc);
    if (FAILED(hr)) { stream->Release(); return false; }
    hr = enc->Initialize(stream, WICBitmapEncoderNoCache);
    if (FAILED(hr)) { enc->Release(); stream->Release(); return false; }

    IWICBitmapFrameEncode* frame = nullptr;
    hr = enc->CreateNewFrame(&frame, nullptr);
    if (FAILED(hr)) { enc->Release(); stream->Release(); return false; }
    hr = frame->Initialize(nullptr);
    if (FAILED(hr)) { frame->Release(); enc->Release(); stream->Release(); return false; }

    frame->SetSize(img.width, img.height);
    bool keep_alpha = force_rgba || img.has_meaningful_alpha();
    if (keep_alpha) {
        // WIC PNG encoder prefers BGRA32
        WICPixelFormatGUID fmt = GUID_WICPixelFormat32bppBGRA;
        frame->SetPixelFormat(&fmt);
        std::vector<uint8_t> bgra(img.pixels.size());
        size_t n = size_t(img.width) * img.height;
        for (size_t i = 0; i < n; ++i) {
            bgra[i * 4 + 0] = img.pixels[i * 4 + 2];
            bgra[i * 4 + 1] = img.pixels[i * 4 + 1];
            bgra[i * 4 + 2] = img.pixels[i * 4 + 0];
            bgra[i * 4 + 3] = img.pixels[i * 4 + 3];
        }
        hr = frame->WritePixels(img.height, img.width * 4, static_cast<UINT>(bgra.size()), bgra.data());
    } else {
        WICPixelFormatGUID fmt = GUID_WICPixelFormat24bppBGR;
        frame->SetPixelFormat(&fmt);
        std::vector<uint8_t> bgr(size_t(img.width) * img.height * 3);
        size_t n = size_t(img.width) * img.height;
        for (size_t i = 0; i < n; ++i) {
            bgr[i * 3 + 0] = img.pixels[i * 4 + 2];
            bgr[i * 3 + 1] = img.pixels[i * 4 + 1];
            bgr[i * 3 + 2] = img.pixels[i * 4 + 0];
        }
        hr = frame->WritePixels(img.height, img.width * 3, static_cast<UINT>(bgr.size()), bgr.data());
    }

    if (SUCCEEDED(hr)) hr = frame->Commit();
    if (SUCCEEDED(hr)) hr = enc->Commit();
    frame->Release();
    enc->Release();
    stream->Release();
    return SUCCEEDED(hr);
}

// ---------------------------------------------------------------------------
// Deterministic Image Upscaling & PBR Synthesis (Lanczos-3, Alpha Bleed, Normal)
// ---------------------------------------------------------------------------
inline float lanczos3_weight(float x) {
    x = std::fabs(x);
    if (x < 1e-6f) return 1.0f;
    if (x >= 3.0f) return 0.0f;
    constexpr float PI = 3.14159265358979323846f;
    float pix = PI * x;
    return (std::sin(pix) / pix) * (std::sin(pix / 3.0f) / (pix / 3.0f));
}

inline ImageRGBA resize_lanczos3(const ImageRGBA& src, uint32_t dst_w, uint32_t dst_h, bool tile_wrap = false) {
    if (src.width == dst_w && src.height == dst_h) return src;
    ImageRGBA tmp;
    tmp.width = dst_w;
    tmp.height = src.height;
    tmp.pixels.resize(size_t(dst_w) * src.height * 4);

    // Horizontal pass
    float scale_x = float(src.width) / float(dst_w);
    float support_x = std::max(1.0f, scale_x) * 3.0f;
    float inv_scale_x = 1.0f / std::max(1.0f, scale_x);

    std::vector<float> hbuf(size_t(dst_w) * src.height * 4);
    for (uint32_t dx = 0; dx < dst_w; ++dx) {
        float center = (dx + 0.5f) * scale_x - 0.5f;
        int left = static_cast<int>(std::floor(center - support_x));
        int right = static_cast<int>(std::ceil(center + support_x));
        std::vector<float> wts(right - left + 1);
        float wsum = 0.0f;
        for (int sx = left; sx <= right; ++sx) {
            float w = lanczos3_weight((sx - center) * inv_scale_x);
            wts[sx - left] = w;
            wsum += w;
        }
        float norm = (wsum > 1e-6f) ? (1.0f / wsum) : 1.0f;
        for (float& w : wts) w *= norm;

        for (uint32_t y = 0; y < src.height; ++y) {
            float acc[4] = {0, 0, 0, 0};
            for (int sx = left; sx <= right; ++sx) {
                int cx = tile_wrap
                    ? (((sx % int(src.width)) + int(src.width)) % int(src.width))
                    : std::clamp(sx, 0, int(src.width) - 1);
                float w = wts[sx - left];
                const uint8_t* p = &src.pixels[(size_t(y) * src.width + cx) * 4];
                acc[0] += p[0] * w; acc[1] += p[1] * w; acc[2] += p[2] * w; acc[3] += p[3] * w;
            }
            float* dst = &hbuf[(size_t(y) * dst_w + dx) * 4];
            dst[0] = acc[0]; dst[1] = acc[1]; dst[2] = acc[2]; dst[3] = acc[3];
        }
    }

    // Vertical pass
    ImageRGBA out;
    out.width = dst_w;
    out.height = dst_h;
    out.pixels.resize(size_t(dst_w) * dst_h * 4);

    float scale_y = float(src.height) / float(dst_h);
    float support_y = std::max(1.0f, scale_y) * 3.0f;
    float inv_scale_y = 1.0f / std::max(1.0f, scale_y);

    for (uint32_t dy = 0; dy < dst_h; ++dy) {
        float center = (dy + 0.5f) * scale_y - 0.5f;
        int top = static_cast<int>(std::floor(center - support_y));
        int bot = static_cast<int>(std::ceil(center + support_y));
        std::vector<float> wts(bot - top + 1);
        float wsum = 0.0f;
        for (int sy = top; sy <= bot; ++sy) {
            float w = lanczos3_weight((sy - center) * inv_scale_y);
            wts[sy - top] = w;
            wsum += w;
        }
        float norm = (wsum > 1e-6f) ? (1.0f / wsum) : 1.0f;
        for (float& w : wts) w *= norm;

        for (uint32_t dx = 0; dx < dst_w; ++dx) {
            float acc[4] = {0, 0, 0, 0};
            for (int sy = top; sy <= bot; ++sy) {
                int cy = tile_wrap
                    ? (((sy % int(src.height)) + int(src.height)) % int(src.height))
                    : std::clamp(sy, 0, int(src.height) - 1);
                float w = wts[sy - top];
                const float* p = &hbuf[(size_t(cy) * dst_w + dx) * 4];
                acc[0] += p[0] * w; acc[1] += p[1] * w; acc[2] += p[2] * w; acc[3] += p[3] * w;
            }
            uint8_t* dst = &out.pixels[(size_t(dy) * dst_w + dx) * 4];
            for (int c = 0; c < 4; ++c) {
                dst[c] = static_cast<uint8_t>(std::clamp(std::lround(acc[c]), 0L, 255L));
            }
        }
    }
    return out;
}

// Bleed RGB into transparent pixels (eliminates dark mipmap fringes on foliage/UI cutouts)
inline void bleed_alpha_edges(ImageRGBA& img, int passes = 4) {
    if (img.empty() || !img.has_meaningful_alpha()) return;
    std::vector<uint8_t> mask(size_t(img.width) * img.height);
    for (size_t i = 0; i < mask.size(); ++i) mask[i] = (img.pixels[i * 4 + 3] > 8) ? 1 : 0;

    std::vector<uint8_t> next_px = img.pixels;
    std::vector<uint8_t> next_mask = mask;
    for (int pass = 0; pass < passes; ++pass) {
        bool changed = false;
        for (uint32_t y = 0; y < img.height; ++y) {
            for (uint32_t x = 0; x < img.width; ++x) {
                size_t idx = size_t(y) * img.width + x;
                if (mask[idx]) continue;
                int sr = 0, sg = 0, sb = 0, cnt = 0;
                for (int dy = -1; dy <= 1; ++dy) {
                    int ny = int(y) + dy;
                    if (ny < 0 || ny >= int(img.height)) continue;
                    for (int dx = -1; dx <= 1; ++dx) {
                        int nx = int(x) + dx;
                        if (nx < 0 || nx >= int(img.width)) continue;
                        size_t nidx = size_t(ny) * img.width + nx;
                        if (mask[nidx]) {
                            sr += img.pixels[nidx * 4 + 0];
                            sg += img.pixels[nidx * 4 + 1];
                            sb += img.pixels[nidx * 4 + 2];
                            ++cnt;
                        }
                    }
                }
                if (cnt > 0) {
                    next_px[idx * 4 + 0] = static_cast<uint8_t>(sr / cnt);
                    next_px[idx * 4 + 1] = static_cast<uint8_t>(sg / cnt);
                    next_px[idx * 4 + 2] = static_cast<uint8_t>(sb / cnt);
                    next_mask[idx] = 1;
                    changed = true;
                }
            }
        }
        img.pixels.swap(next_px);
        mask.swap(next_mask);
        if (!changed) break;
    }
}

// Crisp edge recovery (unsharp mask on RGB only, preserves alpha; optional periodic tile wrap)
inline void apply_unsharp_mask(ImageRGBA& img, float amount = 0.45f, bool tile_wrap = false) {
    if (img.empty() || amount <= 0.0f) return;
    const uint32_t w = img.width, h = img.height;
    std::vector<uint8_t> orig = img.pixels;
    for (uint32_t y = 0; y < h; ++y) {
        uint32_t ym = (y > 0) ? (y - 1) : (tile_wrap ? (h - 1) : 0);
        uint32_t yp = (y + 1 < h) ? (y + 1) : (tile_wrap ? 0 : (h - 1));
        for (uint32_t x = 0; x < w; ++x) {
            uint32_t xm = (x > 0) ? (x - 1) : (tile_wrap ? (w - 1) : 0);
            uint32_t xp = (x + 1 < w) ? (x + 1) : (tile_wrap ? 0 : (w - 1));
            const uint8_t* c  = &orig[(size_t(y) * w + x) * 4];
            const uint8_t* n1 = &orig[(size_t(ym) * w + x) * 4];
            const uint8_t* n2 = &orig[(size_t(yp) * w + x) * 4];
            const uint8_t* n3 = &orig[(size_t(y) * w + xm) * 4];
            const uint8_t* n4 = &orig[(size_t(y) * w + xp) * 4];
            uint8_t* dst = &img.pixels[(size_t(y) * w + x) * 4];
            for (int ch = 0; ch < 3; ++ch) {
                float blur = (4.0f * c[ch] + n1[ch] + n2[ch] + n3[ch] + n4[ch]) * 0.125f;
                float sharp = c[ch] + amount * (c[ch] - blur);
                dst[ch] = static_cast<uint8_t>(std::clamp(std::lround(sharp), 0L, 255L));
            }
        }
    }
}

// Deterministic tangent-space normal map from albedo luminance (Scharr operator, seamless wrap)
inline ImageRGBA synthesize_normal_map(const ImageRGBA& albedo, float strength = 2.0f, bool flip_green = true) {
    ImageRGBA out;
    out.width = albedo.width;
    out.height = albedo.height;
    out.pixels.resize(size_t(albedo.width) * albedo.height * 4);
    const uint32_t w = albedo.width, h = albedo.height;

    std::vector<float> lum(size_t(w) * h);
    for (size_t i = 0; i < lum.size(); ++i) {
        const uint8_t* p = &albedo.pixels[i * 4];
        lum[i] = (0.299f * p[0] + 0.587f * p[1] + 0.114f * p[2]) / 255.0f;
    }

    auto sample = [&](int x, int y) -> float {
        int wx = ((x % int(w)) + int(w)) % int(w);
        int wy = ((y % int(h)) + int(h)) % int(h);
        return lum[size_t(wy) * w + wx];
    };

    for (uint32_t y = 0; y < h; ++y) {
        for (uint32_t x = 0; x < w; ++x) {
            float tl = sample(int(x) - 1, int(y) - 1), t = sample(int(x), int(y) - 1), tr = sample(int(x) + 1, int(y) - 1);
            float l  = sample(int(x) - 1, int(y)),                                      r  = sample(int(x) + 1, int(y));
            float bl = sample(int(x) - 1, int(y) + 1), b = sample(int(x), int(y) + 1), br = sample(int(x) + 1, int(y) + 1);
            float gx = (3.0f * tr + 10.0f * r + 3.0f * br - 3.0f * tl - 10.0f * l - 3.0f * bl) * (1.0f / 32.0f) * strength;
            float gy = (3.0f * bl + 10.0f * b + 3.0f * br - 3.0f * tl - 10.0f * t - 3.0f * tr) * (1.0f / 32.0f) * strength;
            float nx = -gx;
            float ny = flip_green ? gy : -gy;
            float nz = 1.0f;
            float inv = 1.0f / std::sqrt(nx * nx + ny * ny + nz * nz + 1e-8f);
            uint8_t* dst = &out.pixels[(size_t(y) * w + x) * 4];
            dst[0] = static_cast<uint8_t>(std::clamp(std::lround((nx * inv * 0.5f + 0.5f) * 255.0f), 0L, 255L));
            dst[1] = static_cast<uint8_t>(std::clamp(std::lround((ny * inv * 0.5f + 0.5f) * 255.0f), 0L, 255L));
            dst[2] = static_cast<uint8_t>(std::clamp(std::lround((nz * inv * 0.5f + 0.5f) * 255.0f), 0L, 255L));
            dst[3] = 255;
        }
    }
    return out;
}

// Multi-scale tangent-space normal synthesis (fine + medium + macro Scharr blend)
inline ImageRGBA synthesize_multiscale_normal(const ImageRGBA& albedo,
                                              float fine_strength,
                                              float med_strength,
                                              float macro_strength,
                                              bool flip_green) {
    const uint32_t w = albedo.width, h = albedo.height;
    std::vector<float> lum(size_t(w) * h);
    for (size_t i = 0; i < lum.size(); ++i) {
        const uint8_t* p = &albedo.pixels[i * 4];
        lum[i] = (0.299f * p[0] + 0.587f * p[1] + 0.114f * p[2]) / 255.0f;
    }

    auto box_blur = [&](const std::vector<float>& src, int radius) {
        std::vector<float> tmp(src.size()), dst(src.size());
        float inv = 1.0f / float(2 * radius + 1);
        for (uint32_t y = 0; y < h; ++y) {
            for (uint32_t x = 0; x < w; ++x) {
                float s = 0.0f;
                for (int k = -radius; k <= radius; ++k) {
                    int wx = ((int(x) + k) % int(w) + int(w)) % int(w);
                    s += src[size_t(y) * w + wx];
                }
                tmp[size_t(y) * w + x] = s * inv;
            }
        }
        for (uint32_t y = 0; y < h; ++y) {
            for (uint32_t x = 0; x < w; ++x) {
                float s = 0.0f;
                for (int k = -radius; k <= radius; ++k) {
                    int wy = ((int(y) + k) % int(h) + int(h)) % int(h);
                    s += tmp[size_t(wy) * w + x];
                }
                dst[size_t(y) * w + x] = s * inv;
            }
        }
        return dst;
    };

    auto lum_med = (med_strength > 0.0f) ? box_blur(lum, 2) : std::vector<float>{};
    auto lum_mac = (macro_strength > 0.0f) ? box_blur(lum, 5) : std::vector<float>{};

    auto grad = [&](const std::vector<float>& fld, int x, int y, float& gx, float& gy) {
        auto S = [&](int px, int py) {
            int wx = ((px % int(w)) + int(w)) % int(w);
            int wy = ((py % int(h)) + int(h)) % int(h);
            return fld[size_t(wy) * w + wx];
        };
        float tl = S(x - 1, y - 1), t = S(x, y - 1), tr = S(x + 1, y - 1);
        float l  = S(x - 1, y),                      r  = S(x + 1, y);
        float bl = S(x - 1, y + 1), b = S(x, y + 1), br = S(x + 1, y + 1);
        gx = (3.0f * tr + 10.0f * r + 3.0f * br - 3.0f * tl - 10.0f * l - 3.0f * bl) * (1.0f / 32.0f);
        gy = (3.0f * bl + 10.0f * b + 3.0f * br - 3.0f * tl - 10.0f * t - 3.0f * tr) * (1.0f / 32.0f);
    };

    ImageRGBA out;
    out.width = w; out.height = h;
    out.pixels.resize(size_t(w) * h * 4);
    for (uint32_t y = 0; y < h; ++y) {
        for (uint32_t x = 0; x < w; ++x) {
            float gx = 0.0f, gy = 0.0f, tx, ty;
            grad(lum, int(x), int(y), tx, ty);
            gx += tx * fine_strength; gy += ty * fine_strength;
            if (!lum_med.empty()) {
                grad(lum_med, int(x), int(y), tx, ty);
                gx += tx * med_strength; gy += ty * med_strength;
            }
            if (!lum_mac.empty()) {
                grad(lum_mac, int(x), int(y), tx, ty);
                gx += tx * macro_strength; gy += ty * macro_strength;
            }
            float nx = -gx;
            float ny = flip_green ? gy : -gy;
            float nz = 1.0f;
            float inv = 1.0f / std::sqrt(nx * nx + ny * ny + nz * nz + 1e-8f);
            uint8_t* dst = &out.pixels[(size_t(y) * w + x) * 4];
            dst[0] = static_cast<uint8_t>(std::clamp(std::lround((nx * inv * 0.5f + 0.5f) * 255.0f), 0L, 255L));
            dst[1] = static_cast<uint8_t>(std::clamp(std::lround((ny * inv * 0.5f + 0.5f) * 255.0f), 0L, 255L));
            dst[2] = static_cast<uint8_t>(std::clamp(std::lround((nz * inv * 0.5f + 0.5f) * 255.0f), 0L, 255L));
            dst[3] = 255;
        }
    }
    return out;
}

// Deterministic subtle procedural micro-grain for upscaled 2001 albedo textures
inline void add_deterministic_micro_grain(ImageRGBA& img, uint32_t seed, float amplitude = 3.2f) {
    if (img.empty() || amplitude <= 0.0f) return;
    const uint32_t w = img.width, h = img.height;
    for (uint32_t y = 0; y < h; ++y) {
        for (uint32_t x = 0; x < w; ++x) {
            uint32_t hsh = (x * 374761393u) ^ (y * 668265263u) ^ (seed * 2246822519u);
            hsh = (hsh ^ (hsh >> 13)) * 1274126177u;
            hsh ^= (hsh >> 16);
            float n = (float(hsh & 0xFFFFu) / 32767.5f - 1.0f) * amplitude;
            uint8_t* p = &img.pixels[(size_t(y) * w + x) * 4];
            for (int c = 0; c < 3; ++c) {
                p[c] = static_cast<uint8_t>(std::clamp(std::lround(float(p[c]) + n), 0L, 255L));
            }
        }
    }
}

} // namespace shark
