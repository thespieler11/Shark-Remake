#pragma once

#include "CoreMinimal.h"
#include "IAudioDecoderOverride.h"
#include "SharkHydratorTypes.h"

class USoundWave;

struct FSharkWavPcmData
{
	uint32 SampleRate = 0;
	uint16 NumChannels = 0;
	uint16 BitsPerSample = 16;
	float DurationSeconds = 0.0f;
	TArray<uint8> PcmBytes;
};

/**
 * UE 5.8 Shipping-safe audio decoder override registered via IAudioInfoFactoryRegistry::Get().RegisterOverride.
 * Intercepts streaming USoundWave playback for all 52 retail-derived audio assets and feeds decoded 16-bit PCM
 * from retail_cache/audio/*.wav with full looping and seeking support.
 */
PRAGMA_DISABLE_EXPERIMENTAL_WARNINGS
class FSharkAudioDecoderOverride : public IAudioDecoderOverride
{
public:
	FSharkAudioDecoderOverride();
	virtual ~FSharkAudioDecoderOverride() override;

	void RegisterWithAudioRegistry();
	void UnregisterFromAudioRegistry();

	void Configure(const FString& InRetailCacheDir, const TMap<FName, FSharkSoundWaveManifestEntry>& InSoundEntries);

	/** Updates Duration / NumChannels / SampleRate / bLooping metadata on a loaded USoundWave. */
	bool SyncSoundWaveMetadata(USoundWave* SoundWave, const FSharkSoundWaveManifestEntry& Entry);

	/** Thread-safe lookup of cached PCM data by full package path or fallback short asset name. */
	TSharedPtr<const FSharkWavPcmData> ResolvePcmData(FName PackagePath, FName AssetName) const;

	//~ Begin IAudioDecoderOverride
	virtual ICompressedAudioInfo* CreateOverrideDecoder(const FName InAssetName) override;
	virtual bool WantToOverrideDecoder(const FName SoundAssetName) override;
	//~ End IAudioDecoderOverride

	static bool LoadWavFile(const FString& FilePath, FSharkWavPcmData& OutData);

private:
	mutable FCriticalSection DataLock;
	bool bRegistered = false;
	FString RetailCacheDir;

	TMap<FName, FSharkSoundWaveManifestEntry> EntriesByPackage;
	TMap<FName, TArray<FName>> AssetNameToPackages;
	mutable TMap<FString, TSharedPtr<const FSharkWavPcmData>> PcmCacheByRelPath;
};
PRAGMA_ENABLE_EXPERIMENTAL_WARNINGS
