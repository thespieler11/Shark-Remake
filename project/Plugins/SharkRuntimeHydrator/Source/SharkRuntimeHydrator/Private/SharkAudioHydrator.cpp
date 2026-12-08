#include "SharkAudioHydrator.h"
#include "SharkHydratorManifest.h"

PRAGMA_DISABLE_EXPERIMENTAL_WARNINGS
#include "AudioDecompress.h"
PRAGMA_ENABLE_EXPERIMENTAL_WARNINGS
#include "Interfaces/IAudioFormat.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Misc/ScopeLock.h"
#include "Sound/SoundWave.h"

namespace
{
	class FSharkPcmStreamDecoder final : public ICompressedAudioInfo
	{
	public:
		FSharkPcmStreamDecoder(const FSharkAudioDecoderOverride* InOwner, FName InInitialAssetName)
			: Owner(InOwner)
			, InitialAssetName(InInitialAssetName)
		{
		}

		virtual ~FSharkPcmStreamDecoder() override = default;

		virtual bool ReadCompressedInfo(const uint8* InSrcBufferData, uint32 InSrcBufferDataSize, FSoundQualityInfo* QualityInfo) override
		{
			if (!EnsurePcmLoaded(NAME_None, InitialAssetName))
			{
				bHasError = true;
				return false;
			}
			FillQualityInfo(QualityInfo);
			ReadOffsetBytes = 0;
			return true;
		}

		virtual bool ReadCompressedData(uint8* Destination, bool bLooping, uint32 BufferSize) override
		{
			int32 DummyStreamed = 0;
			return StreamCompressedData(Destination, bLooping, BufferSize, DummyStreamed);
		}

		virtual void SeekToTime(const float SeekTime) override
		{
			if (!PcmData.IsValid() || PcmData->SampleRate == 0 || PcmData->NumChannels == 0)
			{
				ReadOffsetBytes = 0;
				return;
			}
			const uint32 BytesPerFrame = static_cast<uint32>(PcmData->NumChannels) * sizeof(int16);
			const uint32 FrameIdx = static_cast<uint32>(FMath::Max(0.0f, SeekTime) * static_cast<float>(PcmData->SampleRate));
			SeekToFrame(FrameIdx);
		}

		virtual void SeekToFrame(const uint32 Frame) override
		{
			if (!PcmData.IsValid() || PcmData->NumChannels == 0)
			{
				ReadOffsetBytes = 0;
				return;
			}
			const uint64 BytesPerFrame = static_cast<uint64>(PcmData->NumChannels) * sizeof(int16);
			const uint64 TargetByte = static_cast<uint64>(Frame) * BytesPerFrame;
			const uint64 TotalBytes = static_cast<uint64>(PcmData->PcmBytes.Num());
			ReadOffsetBytes = (TotalBytes > 0) ? static_cast<uint32>(FMath::Min(TargetByte, TotalBytes)) : 0u;
		}

		virtual void ExpandFile(uint8* DstBuffer, FSoundQualityInfo* QualityInfo) override
		{
			if (!PcmData.IsValid())
			{
				EnsurePcmLoaded(NAME_None, InitialAssetName);
			}
			if (PcmData.IsValid() && DstBuffer && PcmData->PcmBytes.Num() > 0)
			{
				FMemory::Memcpy(DstBuffer, PcmData->PcmBytes.GetData(), PcmData->PcmBytes.Num());
				FillQualityInfo(QualityInfo);
			}
		}

		virtual void EnableHalfRate(bool HalfRate) override {}
		virtual uint32 GetSourceBufferSize() const override { return PcmData.IsValid() ? static_cast<uint32>(PcmData->PcmBytes.Num()) : 0u; }
		virtual bool UsesVorbisChannelOrdering() const override { return false; }
		virtual int GetStreamBufferSize() const override { return static_cast<int>(MONO_PCM_BUFFER_SIZE * (PcmData.IsValid() ? FMath::Max<uint32>(1u, PcmData->NumChannels) : 2u)); }
		virtual bool SupportsStreaming() const override { return true; }
		virtual bool ReleaseStreamChunk(bool bBlockUntilReleased) override { return true; }
		virtual int32 GetCurrentChunkIndex() const override { return 0; }
		virtual int32 GetCurrentChunkOffset() const override { return static_cast<int32>(ReadOffsetBytes); }

		virtual bool StreamCompressedInfoInternal(const TSharedRef<const FSoundWaveData>& InWaveData, FSoundQualityInfo* QualityInfo) override
		{
			StreamingSoundWaveData = InWaveData;
			const FName PackageName = FSharkHydratorManifest::NormalizePackagePath(InWaveData->GetPackageName().ToString());
			const FName WaveAssetName = InWaveData->GetFName();

			if (!EnsurePcmLoaded(PackageName, WaveAssetName.IsNone() ? InitialAssetName : WaveAssetName))
			{
				bHasError = true;
				return false;
			}

			FillQualityInfo(QualityInfo);
			ReadOffsetBytes = 0;
			return true;
		}

		virtual bool StreamCompressedData(uint8* Destination, bool bLooping, uint32 BufferSize, int32& OutNumBytesStreamed) override
		{
			OutNumBytesStreamed = 0;
			if (!Destination || BufferSize == 0)
			{
				return true;
			}

			if (!PcmData.IsValid() || PcmData->PcmBytes.Num() == 0)
			{
				FMemory::Memzero(Destination, BufferSize);
				OutNumBytesStreamed = static_cast<int32>(BufferSize);
				return true;
			}

			const uint8* Src = PcmData->PcmBytes.GetData();
			const uint32 TotalBytes = static_cast<uint32>(PcmData->PcmBytes.Num());

			uint32 Written = 0;
			bool bReachedEnd = false;

			while (Written < BufferSize)
			{
				if (ReadOffsetBytes >= TotalBytes)
				{
					bReachedEnd = true;
					if (bLooping)
					{
						ReadOffsetBytes = 0;
					}
					else
					{
						FMemory::Memzero(Destination + Written, BufferSize - Written);
						break;
					}
				}

				const uint32 RemainingSrc = TotalBytes - ReadOffsetBytes;
				const uint32 ToCopy = FMath::Min(BufferSize - Written, RemainingSrc);
				FMemory::Memcpy(Destination + Written, Src + ReadOffsetBytes, ToCopy);
				ReadOffsetBytes += ToCopy;
				Written += ToCopy;

				if (ReadOffsetBytes >= TotalBytes)
				{
					bReachedEnd = true;
					if (bLooping)
					{
						ReadOffsetBytes = 0;
					}
					else if (Written < BufferSize)
					{
						FMemory::Memzero(Destination + Written, BufferSize - Written);
						break;
					}
				}
			}

			OutNumBytesStreamed = static_cast<int32>(Written);
			return bReachedEnd;
		}

	private:
		bool EnsurePcmLoaded(FName PackagePath, FName AssetName)
		{
			if (PcmData.IsValid())
			{
				return true;
			}
			if (!Owner)
			{
				return false;
			}
			PcmData = Owner->ResolvePcmData(PackagePath, AssetName);
			return PcmData.IsValid() && PcmData->PcmBytes.Num() > 0;
		}

		void FillQualityInfo(FSoundQualityInfo* QualityInfo) const
		{
			if (!QualityInfo || !PcmData.IsValid())
			{
				return;
			}
			QualityInfo->Quality = 100;
			QualityInfo->NumChannels = PcmData->NumChannels;
			QualityInfo->SampleRate = PcmData->SampleRate;
			QualityInfo->SampleDataSize = static_cast<uint32>(PcmData->PcmBytes.Num());
			QualityInfo->Duration = PcmData->DurationSeconds;
			QualityInfo->bStreaming = true;
		}

		const FSharkAudioDecoderOverride* Owner = nullptr;
		FName InitialAssetName;
		TSharedPtr<const FSharkWavPcmData> PcmData;
		uint32 ReadOffsetBytes = 0;
	};

	FORCEINLINE uint16 ReadU16LE(const uint8* P)
	{
		return static_cast<uint16>(P[0]) | (static_cast<uint16>(P[1]) << 8);
	}

	FORCEINLINE uint32 ReadU32LE(const uint8* P)
	{
		return static_cast<uint32>(P[0])
			| (static_cast<uint32>(P[1]) << 8)
			| (static_cast<uint32>(P[2]) << 16)
			| (static_cast<uint32>(P[3]) << 24);
	}
}

PRAGMA_DISABLE_EXPERIMENTAL_WARNINGS

FSharkAudioDecoderOverride::FSharkAudioDecoderOverride() = default;

FSharkAudioDecoderOverride::~FSharkAudioDecoderOverride()
{
	UnregisterFromAudioRegistry();
}

void FSharkAudioDecoderOverride::RegisterWithAudioRegistry()
{
	if (!bRegistered)
	{
		IAudioInfoFactoryRegistry::Get().RegisterOverride(this);
		bRegistered = true;
		UE_LOG(LogSharkHydrator, Log, TEXT("Registered FSharkAudioDecoderOverride with UE 5.8 IAudioInfoFactoryRegistry"));
	}
}

void FSharkAudioDecoderOverride::UnregisterFromAudioRegistry()
{
	if (bRegistered)
	{
		IAudioInfoFactoryRegistry::Get().UnregisterOverride(this);
		bRegistered = false;
	}
}

void FSharkAudioDecoderOverride::Configure(const FString& InRetailCacheDir, const TMap<FName, FSharkSoundWaveManifestEntry>& InSoundEntries)
{
	FScopeLock Lock(&DataLock);
	RetailCacheDir = InRetailCacheDir;
	EntriesByPackage = InSoundEntries;
	AssetNameToPackages.Reset();
	PcmCacheByRelPath.Reset();

	for (const TPair<FName, FSharkSoundWaveManifestEntry>& Pair : EntriesByPackage)
	{
		if (!Pair.Value.AssetName.IsNone())
		{
			AssetNameToPackages.FindOrAdd(Pair.Value.AssetName).AddUnique(Pair.Key);
		}
	}

	UE_LOG(LogSharkHydrator, Log, TEXT("Configured audio override with %d retail SoundWave mappings"), EntriesByPackage.Num());
}

bool FSharkAudioDecoderOverride::LoadWavFile(const FString& FilePath, FSharkWavPcmData& OutData)
{
	OutData = FSharkWavPcmData();

	TArray<uint8> RawBytes;
	if (!FFileHelper::LoadFileToArray(RawBytes, *FilePath))
	{
		return false;
	}

	if (RawBytes.Num() < 44)
	{
		return false;
	}

	const uint8* Data = RawBytes.GetData();
	const int32 Size = RawBytes.Num();

	if (FMemory::Memcmp(Data, "RIFF", 4) != 0 || FMemory::Memcmp(Data + 8, "WAVE", 4) != 0)
	{
		return false;
	}

	bool bFoundFmt = false;
	bool bFoundData = false;
	uint16 AudioFormat = 0;
	uint16 NumChannels = 0;
	uint32 SampleRate = 0;
	uint16 BitsPerSample = 0;
	int32 DataOffset = 0;
	int32 DataSize = 0;

	int32 Offset = 12;
	while (Offset + 8 <= Size)
	{
		const uint8* ChunkId = Data + Offset;
		const uint32 ChunkSize = ReadU32LE(Data + Offset + 4);
		const int32 PayloadOffset = Offset + 8;

		if (PayloadOffset > Size)
		{
			break;
		}
		const int32 SafeChunkSize = static_cast<int32>(FMath::Min<uint64>(ChunkSize, static_cast<uint64>(Size - PayloadOffset)));

		if (FMemory::Memcmp(ChunkId, "fmt ", 4) == 0 && SafeChunkSize >= 16)
		{
			AudioFormat = ReadU16LE(Data + PayloadOffset + 0);
			NumChannels = ReadU16LE(Data + PayloadOffset + 2);
			SampleRate = ReadU32LE(Data + PayloadOffset + 4);
			BitsPerSample = ReadU16LE(Data + PayloadOffset + 14);
			bFoundFmt = true;
		}
		else if (FMemory::Memcmp(ChunkId, "data", 4) == 0)
		{
			DataOffset = PayloadOffset;
			DataSize = SafeChunkSize;
			bFoundData = true;
		}

		// RIFF chunks are word-aligned (padded to even byte count).
		const uint64 PaddedSize = static_cast<uint64>(ChunkSize) + (ChunkSize & 1u);
		if (static_cast<uint64>(PayloadOffset) + PaddedSize > static_cast<uint64>(Size))
		{
			break;
		}
		Offset = PayloadOffset + static_cast<int32>(PaddedSize);
	}

	if (!bFoundFmt || !bFoundData || AudioFormat != 1 || NumChannels == 0 || SampleRate == 0 || BitsPerSample != 16 || DataSize <= 0)
	{
		UE_LOG(LogSharkHydrator, Error,
			TEXT("Unsupported WAV format in '%s' (fmt=%u ch=%u sr=%u bits=%u data=%d)"),
			*FilePath, AudioFormat, NumChannels, SampleRate, BitsPerSample, DataSize);
		return false;
	}

	// Align PCM payload to full sample frames.
	const int32 BytesPerFrame = static_cast<int32>(NumChannels) * static_cast<int32>(sizeof(int16));
	const int32 AlignedDataSize = (DataSize / BytesPerFrame) * BytesPerFrame;
	if (AlignedDataSize <= 0)
	{
		return false;
	}

	OutData.SampleRate = SampleRate;
	OutData.NumChannels = NumChannels;
	OutData.BitsPerSample = BitsPerSample;
	OutData.PcmBytes.SetNumUninitialized(AlignedDataSize);
	FMemory::Memcpy(OutData.PcmBytes.GetData(), Data + DataOffset, AlignedDataSize);

	const int32 NumFrames = AlignedDataSize / BytesPerFrame;
	OutData.DurationSeconds = static_cast<float>(NumFrames) / static_cast<float>(SampleRate);
	return true;
}

TSharedPtr<const FSharkWavPcmData> FSharkAudioDecoderOverride::ResolvePcmData(FName PackagePath, FName AssetName) const
{
	FScopeLock Lock(&DataLock);

	const FSharkSoundWaveManifestEntry* Entry = nullptr;
	if (!PackagePath.IsNone())
	{
		Entry = EntriesByPackage.Find(PackagePath);
	}
	if (!Entry && !AssetName.IsNone())
	{
		if (const TArray<FName>* PkgList = AssetNameToPackages.Find(AssetName))
		{
			if (PkgList->Num() > 0)
			{
				Entry = EntriesByPackage.Find((*PkgList)[0]);
			}
		}
	}

	if (!Entry)
	{
		return nullptr;
	}

	if (const TSharedPtr<const FSharkWavPcmData>* Cached = PcmCacheByRelPath.Find(Entry->CacheRelPath))
	{
		return *Cached;
	}

	const FString FullPath = FPaths::Combine(RetailCacheDir, Entry->CacheRelPath);
	TSharedPtr<FSharkWavPcmData> Loaded = MakeShared<FSharkWavPcmData>();
	if (!LoadWavFile(FullPath, *Loaded))
	{
		UE_LOG(LogSharkHydrator, Warning, TEXT("Failed to load cached WAV '%s' for '%s'"), *FullPath, *Entry->PackagePath.ToString());
		return nullptr;
	}

	TSharedPtr<const FSharkWavPcmData> ConstLoaded = Loaded;
	PcmCacheByRelPath.Add(Entry->CacheRelPath, ConstLoaded);
	return ConstLoaded;
}

bool FSharkAudioDecoderOverride::SyncSoundWaveMetadata(USoundWave* SoundWave, const FSharkSoundWaveManifestEntry& Entry)
{
	if (!IsValid(SoundWave))
	{
		return false;
	}

	const TSharedPtr<const FSharkWavPcmData> Pcm = ResolvePcmData(Entry.PackagePath, Entry.AssetName);
	if (!Pcm.IsValid() || Pcm->SampleRate == 0 || Pcm->NumChannels == 0)
	{
		return false;
	}

	const uint32 NumFrames = static_cast<uint32>(Pcm->PcmBytes.Num() / (static_cast<int32>(Pcm->NumChannels) * sizeof(int16)));
	SoundWave->Duration = Pcm->DurationSeconds;
	SoundWave->NumChannels = Pcm->NumChannels;
	SoundWave->SetSampleRate(Pcm->SampleRate, /*bFromDecoders=*/true);
	SoundWave->SetNumFrames(NumFrames);
	SoundWave->TotalSamples = static_cast<uint64>(NumFrames) * static_cast<uint64>(Pcm->NumChannels);
	SoundWave->RawPCMDataSize = Pcm->PcmBytes.Num();
	SoundWave->NumPrecacheFrames = 0;
	SoundWave->bLooping = Entry.bLooping ? 1 : 0;

	if (SoundWave->CachedRealtimeFirstBuffer != nullptr)
	{
		FMemory::Free(SoundWave->CachedRealtimeFirstBuffer);
		SoundWave->CachedRealtimeFirstBuffer = nullptr;
	}

	// Refresh published FSoundWaveData proxy so UE 5.8 AudioMixer sees the hydrated
	// SampleRate (e.g. 44100 Hz stereo instead of the 22050 Hz mono 0.05s stub), NumFrames, Duration & Looping.
	const TSharedRef<const FSoundWaveProxy> Proxy = SoundWave->GetSoundWaveProxy();
	const_cast<FSoundWaveData&>(*Proxy->GetSoundWaveData()).InitializeDataFromSoundWave(*SoundWave);

	// Re-latch sample rate after proxy refresh so GetSampleRateForCurrentPlatform() always returns hydrated SR.
	SoundWave->SetSampleRate(Pcm->SampleRate, /*bFromDecoders=*/true);
	const float EffectiveSR = SoundWave->GetSampleRateForCurrentPlatform();
	UE_LOG(LogSharkHydrator, Verbose,
		TEXT("Hydrated SoundWave '%s': sr=%u (eff=%.0f) ch=%u dur=%.2fs frames=%u loop=%d"),
		*Entry.AssetName.ToString(), Pcm->SampleRate, EffectiveSR, Pcm->NumChannels,
		Pcm->DurationSeconds, NumFrames, SoundWave->bLooping ? 1 : 0);

	return true;
}

bool FSharkAudioDecoderOverride::WantToOverrideDecoder(const FName SoundAssetName)
{
	if (SoundAssetName.IsNone())
	{
		return false;
	}

	FScopeLock Lock(&DataLock);
	return AssetNameToPackages.Contains(SoundAssetName);
}

ICompressedAudioInfo* FSharkAudioDecoderOverride::CreateOverrideDecoder(const FName InAssetName)
{
	if (InAssetName.IsNone())
	{
		return nullptr;
	}

	FScopeLock Lock(&DataLock);
	if (!AssetNameToPackages.Contains(InAssetName))
	{
		return nullptr;
	}

	return new FSharkPcmStreamDecoder(this, InAssetName);
}

PRAGMA_ENABLE_EXPERIMENTAL_WARNINGS
