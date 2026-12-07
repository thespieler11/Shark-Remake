#pragma once
// Clean-room Audio Codec: Windows Media Foundation MP3 -> 16-bit PCM WAV decoder
// + standard RIFF PCM WAV validator/passthrough (Windows 10/11 native, zero external deps).

#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <mfapi.h>
#include <mfidl.h>
#include <mfreadwrite.h>
#include <mferror.h>
#include <shlwapi.h>

#include <cstdint>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <string>
#include <vector>

#pragma comment(lib, "mfplat.lib")
#pragma comment(lib, "mfreadwrite.lib")
#pragma comment(lib, "mfuuid.lib")
#pragma comment(lib, "shlwapi.lib")

namespace shark {

struct PcmAudio {
    uint32_t sample_rate = 22050;
    uint16_t channels = 1;
    uint16_t bits_per_sample = 16;
    std::vector<uint8_t> pcm_bytes; // signed 16-bit LE interleaved PCM
};

class MediaFoundationScope {
public:
    MediaFoundationScope() {
        HRESULT hr = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
        com_ok_ = SUCCEEDED(hr);
        hr = MFStartup(MF_VERSION, MFSTARTUP_LITE);
        mf_ok_ = SUCCEEDED(hr);
    }
    ~MediaFoundationScope() {
        if (mf_ok_) MFShutdown();
        if (com_ok_) CoUninitialize();
    }
    bool ok() const { return mf_ok_; }
private:
    bool com_ok_ = false;
    bool mf_ok_ = false;
};

inline bool write_pcm_wav_file(const std::filesystem::path& path, const PcmAudio& audio) {
    if (audio.pcm_bytes.empty() || audio.channels == 0 || audio.sample_rate == 0) return false;
    std::error_code ec;
    std::filesystem::create_directories(path.parent_path(), ec);

    std::ofstream ofs(path, std::ios::binary);
    if (!ofs) return false;

    uint32_t data_size = static_cast<uint32_t>(audio.pcm_bytes.size());
    uint32_t riff_size = 36 + data_size;
    uint16_t audio_format = 1; // PCM
    uint16_t block_align = static_cast<uint16_t>(audio.channels * (audio.bits_per_sample / 8));
    uint32_t byte_rate = audio.sample_rate * block_align;
    uint32_t fmt_size = 16;

    ofs.write("RIFF", 4);
    ofs.write(reinterpret_cast<const char*>(&riff_size), 4);
    ofs.write("WAVE", 4);
    ofs.write("fmt ", 4);
    ofs.write(reinterpret_cast<const char*>(&fmt_size), 4);
    ofs.write(reinterpret_cast<const char*>(&audio_format), 2);
    ofs.write(reinterpret_cast<const char*>(&audio.channels), 2);
    ofs.write(reinterpret_cast<const char*>(&audio.sample_rate), 4);
    ofs.write(reinterpret_cast<const char*>(&byte_rate), 4);
    ofs.write(reinterpret_cast<const char*>(&block_align), 2);
    ofs.write(reinterpret_cast<const char*>(&audio.bits_per_sample), 2);
    ofs.write("data", 4);
    ofs.write(reinterpret_cast<const char*>(&data_size), 4);
    ofs.write(reinterpret_cast<const char*>(audio.pcm_bytes.data()), static_cast<std::streamsize>(data_size));
    return ofs.good();
}

// Parse a standard PCM WAV (8-bit or 16-bit) into normalized 16-bit signed LE PCM
inline bool parse_pcm_wav_memory(const uint8_t* data, size_t len, PcmAudio& out) {
    if (len < 44 || std::memcmp(data, "RIFF", 4) != 0 || std::memcmp(data + 8, "WAVE", 4) != 0)
        return false;
    auto rd16 = [](const uint8_t* p) -> uint16_t { return uint16_t(p[0]) | (uint16_t(p[1]) << 8); };
    auto rd32 = [](const uint8_t* p) -> uint32_t {
        return uint32_t(p[0]) | (uint32_t(p[1]) << 8) | (uint32_t(p[2]) << 16) | (uint32_t(p[3]) << 24);
    };

    uint16_t fmt = 0, ch = 0, bps = 0;
    uint32_t sr = 0;
    const uint8_t* pcm_ptr = nullptr;
    uint32_t pcm_len = 0;

    size_t pos = 12;
    while (pos + 8 <= len) {
        const uint8_t* cid = data + pos;
        uint32_t csz = rd32(data + pos + 4);
        pos += 8;
        if (pos + csz > len) csz = static_cast<uint32_t>(len - pos);
        if (std::memcmp(cid, "fmt ", 4) == 0 && csz >= 16) {
            fmt = rd16(data + pos);
            ch = rd16(data + pos + 2);
            sr = rd32(data + pos + 4);
            bps = rd16(data + pos + 14);
        } else if (std::memcmp(cid, "data", 4) == 0) {
            pcm_ptr = data + pos;
            pcm_len = csz;
        }
        pos += csz + (csz & 1);
    }

    if (fmt != 1 || !pcm_ptr || pcm_len == 0 || ch == 0 || sr == 0) return false;
    out.sample_rate = sr;
    out.channels = ch;
    out.bits_per_sample = 16;

    if (bps == 16) {
        out.pcm_bytes.assign(pcm_ptr, pcm_ptr + pcm_len);
        return true;
    }
    if (bps == 8) {
        // Unsigned 8-bit PCM -> Signed 16-bit LE PCM
        out.pcm_bytes.resize(size_t(pcm_len) * 2);
        for (size_t i = 0; i < pcm_len; ++i) {
            int16_t s = static_cast<int16_t>((int(pcm_ptr[i]) - 128) << 8);
            out.pcm_bytes[i * 2 + 0] = static_cast<uint8_t>(s & 0xFF);
            out.pcm_bytes[i * 2 + 1] = static_cast<uint8_t>((s >> 8) & 0xFF);
        }
        return true;
    }
    return false;
}

// Decode MP3 (or non-PCM WAV like ADPCM) via Windows Media Foundation Source Reader -> 16-bit PCM
inline bool decode_audio_mf_memory(const uint8_t* data, size_t len, const std::wstring& hint_ext, PcmAudio& out) {
    // Write to an IStream backed by HGLOBAL and wrap with MFCreateMFByteStreamOnStreamEx
    // Note: MF source resolver uses IMFByteStream + URL/extension hint via MFCreateAttributes / SourceResolver!
    IStream* mem_stream = SHCreateMemStream(data, static_cast<UINT>(len));
    if (!mem_stream) return false;

    IMFByteStream* mf_bs = nullptr;
    HRESULT hr = MFCreateMFByteStreamOnStream(mem_stream, &mf_bs);
    mem_stream->Release();
    if (FAILED(hr) || !mf_bs) return false;

    // Provide MIME/extension hint on the byte stream attributes so MF MP3 source activates cleanly
    IMFAttributes* bs_attrs = nullptr;
    if (SUCCEEDED(mf_bs->QueryInterface(IID_PPV_ARGS(&bs_attrs))) && bs_attrs) {
        if (hint_ext == L".mp3") {
            bs_attrs->SetString(MF_BYTESTREAM_CONTENT_TYPE, L"audio/mpeg");
            bs_attrs->SetString(MF_BYTESTREAM_ORIGIN_NAME, L"input.mp3");
        } else {
            bs_attrs->SetString(MF_BYTESTREAM_CONTENT_TYPE, L"audio/wav");
            bs_attrs->SetString(MF_BYTESTREAM_ORIGIN_NAME, L"input.wav");
        }
        bs_attrs->Release();
    }

    IMFSourceReader* reader = nullptr;
    hr = MFCreateSourceReaderFromByteStream(mf_bs, nullptr, &reader);
    mf_bs->Release();
    if (FAILED(hr) || !reader) return false;

    reader->SetStreamSelection(static_cast<DWORD>(MF_SOURCE_READER_ALL_STREAMS), FALSE);
    reader->SetStreamSelection(static_cast<DWORD>(MF_SOURCE_READER_FIRST_AUDIO_STREAM), TRUE);

    IMFMediaType* partial = nullptr;
    hr = MFCreateMediaType(&partial);
    if (SUCCEEDED(hr)) {
        partial->SetGUID(MF_MT_MAJOR_TYPE, MFMediaType_Audio);
        partial->SetGUID(MF_MT_SUBTYPE, MFAudioFormat_PCM);
        partial->SetUINT32(MF_MT_AUDIO_BITS_PER_SAMPLE, 16);
        hr = reader->SetCurrentMediaType(static_cast<DWORD>(MF_SOURCE_READER_FIRST_AUDIO_STREAM), nullptr, partial);
        partial->Release();
    }
    if (FAILED(hr)) { reader->Release(); return false; }

    IMFMediaType* actual = nullptr;
    hr = reader->GetCurrentMediaType(static_cast<DWORD>(MF_SOURCE_READER_FIRST_AUDIO_STREAM), &actual);
    if (FAILED(hr) || !actual) { reader->Release(); return false; }

    UINT32 ch = 1, sr = 22050, bps = 16;
    actual->GetUINT32(MF_MT_AUDIO_NUM_CHANNELS, &ch);
    actual->GetUINT32(MF_MT_AUDIO_SAMPLES_PER_SECOND, &sr);
    actual->GetUINT32(MF_MT_AUDIO_BITS_PER_SAMPLE, &bps);
    actual->Release();

    out.channels = static_cast<uint16_t>(ch);
    out.sample_rate = sr;
    out.bits_per_sample = static_cast<uint16_t>(bps);
    out.pcm_bytes.clear();

    for (;;) {
        DWORD flags = 0;
        IMFSample* sample = nullptr;
        hr = reader->ReadSample(static_cast<DWORD>(MF_SOURCE_READER_FIRST_AUDIO_STREAM),
                                0, nullptr, &flags, nullptr, &sample);
        if (FAILED(hr)) break;
        if (flags & MF_SOURCE_READERF_ENDOFSTREAM) {
            if (sample) sample->Release();
            break;
        }
        if (sample) {
            IMFMediaBuffer* buf = nullptr;
            if (SUCCEEDED(sample->ConvertToContiguousBuffer(&buf)) && buf) {
                BYTE* ptr = nullptr;
                DWORD cur_len = 0;
                if (SUCCEEDED(buf->Lock(&ptr, nullptr, &cur_len)) && cur_len > 0) {
                    out.pcm_bytes.insert(out.pcm_bytes.end(), ptr, ptr + cur_len);
                    buf->Unlock();
                }
                buf->Release();
            }
            sample->Release();
        }
    }
    reader->Release();
    return !out.pcm_bytes.empty();
}

inline bool decode_audio_to_pcm(const uint8_t* data, size_t len, const std::string& ext_lower, PcmAudio& out) {
    if (ext_lower == ".wav") {
        if (parse_pcm_wav_memory(data, len, out)) return true;
        return decode_audio_mf_memory(data, len, L".wav", out);
    }
    return decode_audio_mf_memory(data, len, L".mp3", out);
}

} // namespace shark
