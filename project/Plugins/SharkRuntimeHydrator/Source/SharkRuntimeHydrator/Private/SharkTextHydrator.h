#pragma once

#include "CoreMinimal.h"
#include "Dom/JsonObject.h"

class UDataTable;
class UObject;
class UWorld;

class FSharkTextHydrator
{
public:
	/** Loads all JSON files configured in hydrator_manifest.json text_bindings. */
	int32 LoadTextTables(const FString& RetailCacheDir, const TMap<FString, FString>& TextBindings);

	/** Hydrate a UDataTable in-place from matching table/row data or {{SHARK_TEXT:...}} tokens. */
	bool HydrateDataTable(UDataTable* DataTable) const;

	/** Hydrate matching string/text/array properties on a Blueprint actor/object (e.g. BP_SharkHUD, BP_SharkGameMode). */
	bool HydrateObjectProperties(UObject* TargetObject) const;

	/** Sweep all relevant Blueprint HUD/GameMode/DataTable objects in a loaded world. */
	void HydrateWorldObjects(UWorld* World) const;

	/** Lookup a hydrated string by category & key. */
	bool TryGetString(const FString& Category, const FString& Key, FString& OutValue) const;

	bool HasLoadedTables() const { return RootObjectsByCategory.Num() > 0; }

private:
	void IndexJsonValuesRecursive(const FString& Category, const FString& Prefix, const TSharedPtr<FJsonObject>& Obj);
	bool TryResolveTokenString(const FString& InStr, FString& OutResolved) const;
	bool ApplyJsonValueToProperty(FProperty* Prop, void* ContainerPtr, const TSharedPtr<FJsonValue>& JsonVal) const;
	bool ReplaceTokensInStruct(const UStruct* StructType, void* ContainerPtr) const;

	TMap<FString, TSharedPtr<FJsonObject>> RootObjectsByCategory;
	// Flattened lookup: "category:key" (lowercase) -> string value
	TMap<FString, FString> FlatStringLookup;
	// Explicit class/object name -> property name -> JSON value
	TMap<FString, TMap<FString, TSharedPtr<FJsonValue>>> ObjectPropertyBindings;
	// Explicit DataTable name -> RowName -> FieldName -> JSON value
	TMap<FString, TMap<FName, TMap<FString, TSharedPtr<FJsonValue>>>> DataTableBindings;
};
