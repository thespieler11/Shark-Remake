#include "SharkHydratorSubsystem.h"
#include "SharkRuntimeHydratorModule.h"
#include "SharkTextHydrator.h"

void USharkHydratorSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);

	if (FSharkRuntimeHydratorModule::IsAvailable())
	{
		FSharkRuntimeHydratorModule& Module = FSharkRuntimeHydratorModule::Get();
		Module.SweepLoadedAssets();
		if (UWorld* World = GetWorld())
		{
			Module.OnWorldReady(World);
		}
	}
}

void USharkHydratorSubsystem::Deinitialize()
{
	Super::Deinitialize();
}

bool USharkHydratorSubsystem::IsRetailCacheReady() const
{
	return FSharkRuntimeHydratorModule::IsAvailable() && FSharkRuntimeHydratorModule::Get().IsCacheReady();
}

FString USharkHydratorSubsystem::GetRetailCacheDirectory() const
{
	return FSharkRuntimeHydratorModule::IsAvailable() ? FSharkRuntimeHydratorModule::Get().GetRetailCacheDir() : FString();
}

void USharkHydratorSubsystem::ForceSweepLoadedAssets()
{
	if (FSharkRuntimeHydratorModule::IsAvailable())
	{
		FSharkRuntimeHydratorModule& Module = FSharkRuntimeHydratorModule::Get();
		Module.SweepLoadedAssets();
		if (UWorld* World = GetWorld())
		{
			Module.OnWorldReady(World);
		}
	}
}

bool USharkHydratorBlueprintLibrary::IsRetailCacheReady()
{
	return FSharkRuntimeHydratorModule::IsAvailable() && FSharkRuntimeHydratorModule::Get().IsCacheReady();
}

FString USharkHydratorBlueprintLibrary::GetHydratedTextString(const FString& Category, const FString& Key, const FString& DefaultValue)
{
	if (FSharkRuntimeHydratorModule::IsAvailable())
	{
		if (const FSharkTextHydrator* TextHydrator = FSharkRuntimeHydratorModule::Get().GetTextHydrator())
		{
			FString Found;
			if (TextHydrator->TryGetString(Category, Key, Found))
			{
				return Found;
			}
		}
	}
	return DefaultValue;
}

FText USharkHydratorBlueprintLibrary::GetHydratedText(const FString& Category, const FString& Key, const FText& DefaultValue)
{
	if (FSharkRuntimeHydratorModule::IsAvailable())
	{
		if (const FSharkTextHydrator* TextHydrator = FSharkRuntimeHydratorModule::Get().GetTextHydrator())
		{
			FString Found;
			if (TextHydrator->TryGetString(Category, Key, Found))
			{
				return FText::FromString(Found);
			}
		}
	}
	return DefaultValue;
}
