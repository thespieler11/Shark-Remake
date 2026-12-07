#pragma once

#include "CoreMinimal.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "SharkHydratorSubsystem.generated.h"

UCLASS()
class SHARKRUNTIMEHYDRATOR_API USharkHydratorSubsystem : public UGameInstanceSubsystem
{
	GENERATED_BODY()

public:
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;

	UFUNCTION(BlueprintPure, Category = "Shark|Hydrator")
	bool IsRetailCacheReady() const;

	UFUNCTION(BlueprintPure, Category = "Shark|Hydrator")
	FString GetRetailCacheDirectory() const;

	UFUNCTION(BlueprintCallable, Category = "Shark|Hydrator")
	void ForceSweepLoadedAssets();
};

UCLASS()
class SHARKRUNTIMEHYDRATOR_API USharkHydratorBlueprintLibrary : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	UFUNCTION(BlueprintPure, Category = "Shark|Hydrator")
	static bool IsRetailCacheReady();

	UFUNCTION(BlueprintPure, Category = "Shark|Hydrator")
	static FString GetHydratedTextString(const FString& Category, const FString& Key, const FString& DefaultValue = TEXT(""));

	UFUNCTION(BlueprintPure, Category = "Shark|Hydrator")
	static FText GetHydratedText(const FString& Category, const FString& Key, const FText& DefaultValue);
};
