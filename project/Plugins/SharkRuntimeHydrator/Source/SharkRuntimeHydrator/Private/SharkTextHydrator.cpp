#include "SharkTextHydrator.h"
#include "SharkHydratorTypes.h"

#include "Engine/DataTable.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/HUD.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "UObject/TextProperty.h"
#include "UObject/UObjectIterator.h"
#include "UObject/UnrealType.h"

void FSharkTextHydrator::IndexJsonValuesRecursive(const FString& Category, const FString& Prefix, const TSharedPtr<FJsonObject>& Obj)
{
	if (!Obj.IsValid())
	{
		return;
	}

	const FString CatLower = Category.ToLower();
	for (const TPair<FString, TSharedPtr<FJsonValue>>& Pair : Obj->Values)
	{
		if (!Pair.Value.IsValid())
		{
			continue;
		}
		const FString FullKey = Prefix.IsEmpty() ? Pair.Key : (Prefix + TEXT(".") + Pair.Key);
		const FString LookupKey = CatLower + TEXT(":") + FullKey.ToLower();

		FString StrVal;
		if (Pair.Value->TryGetString(StrVal))
		{
			FlatStringLookup.Add(LookupKey, StrVal);
			continue;
		}

		const TSharedPtr<FJsonObject>* SubObjPtr = nullptr;
		if (Pair.Value->TryGetObject(SubObjPtr) && SubObjPtr && SubObjPtr->IsValid())
		{
			IndexJsonValuesRecursive(Category, FullKey, *SubObjPtr);
		}
	}
}

int32 FSharkTextHydrator::LoadTextTables(const FString& RetailCacheDir, const TMap<FString, FString>& TextBindings)
{
	RootObjectsByCategory.Reset();
	FlatStringLookup.Reset();
	ObjectPropertyBindings.Reset();
	DataTableBindings.Reset();

	int32 LoadedCount = 0;
	for (const TPair<FString, FString>& Pair : TextBindings)
	{
		const FString& Category = Pair.Key;
		const FString FullPath = FPaths::Combine(RetailCacheDir, Pair.Value);
		if (!FPaths::FileExists(FullPath))
		{
			UE_LOG(LogSharkHydrator, Warning, TEXT("Missing text cache file '%s' for category '%s'"), *FullPath, *Category);
			continue;
		}

		FString JsonText;
		if (!FFileHelper::LoadFileToString(JsonText, *FullPath))
		{
			UE_LOG(LogSharkHydrator, Warning, TEXT("Failed reading text cache file '%s'"), *FullPath);
			continue;
		}

		TSharedPtr<FJsonObject> Root;
		const TSharedRef<TJsonReader<>> Reader = TJsonReaderFactory<>::Create(JsonText);
		if (!FJsonSerializer::Deserialize(Reader, Root) || !Root.IsValid())
		{
			UE_LOG(LogSharkHydrator, Warning, TEXT("Failed parsing JSON text file '%s'"), *FullPath);
			continue;
		}

		RootObjectsByCategory.Add(Category, Root);
		IndexJsonValuesRecursive(Category, FString(), Root);

		// Parse explicit hud_arrays block written by shark_extract.exe (#449):
		// { "hud_arrays": { "EqDesc": [...], "CarDesc": [...], "PaDesc": [...] } }
		const TSharedPtr<FJsonObject>* HudArraysPtr = nullptr;
		if (Root->TryGetObjectField(TEXT("hud_arrays"), HudArraysPtr) && HudArraysPtr && HudArraysPtr->IsValid())
		{
			TMap<FString, TSharedPtr<FJsonValue>>& HudMap = ObjectPropertyBindings.FindOrAdd(TEXT("BP_SharkHUD"));
			for (const TPair<FString, TSharedPtr<FJsonValue>>& HudPair : (*HudArraysPtr)->Values)
			{
				HudMap.Add(HudPair.Key, HudPair.Value);
			}
		}

		// Also auto-map well-known BP_SharkHUD blanked array properties directly if present at top level
		// (EqDesc in weapons.json; CarDesc/CarObj/CarSucc/CarBonT/CarAch in career.json; PaDesc in species.json).
		static const TCHAR* KnownHudArrayProps[] = {
			TEXT("EqDesc"),
			TEXT("CarDesc"),
			TEXT("CarObj"),
			TEXT("CarSucc"),
			TEXT("CarBonT"),
			TEXT("CarAch"),
			TEXT("PaDesc")
		};
		for (const TCHAR* PropName : KnownHudArrayProps)
		{
			if (TSharedPtr<FJsonValue> ArrVal = Root->TryGetField(PropName))
			{
				ObjectPropertyBindings.FindOrAdd(TEXT("BP_SharkHUD")).Add(PropName, ArrVal);
			}
		}

		// Parse optional explicit object_properties / blueprint_properties bindings:
		// { "object_properties": { "BP_SharkHUD": { "PropName": value, ... } } }
		auto ParseObjectBindings = [this](const TSharedPtr<FJsonObject>& BindingsObj)
		{
			if (!BindingsObj.IsValid())
			{
				return;
			}
			for (const TPair<FString, TSharedPtr<FJsonValue>>& TargetPair : BindingsObj->Values)
			{
				const TSharedPtr<FJsonObject>* PropsObjPtr = nullptr;
				if (TargetPair.Value.IsValid() && TargetPair.Value->TryGetObject(PropsObjPtr) && PropsObjPtr && PropsObjPtr->IsValid())
				{
					TMap<FString, TSharedPtr<FJsonValue>>& TargetMap = ObjectPropertyBindings.FindOrAdd(TargetPair.Key);
					for (const TPair<FString, TSharedPtr<FJsonValue>>& PropPair : (*PropsObjPtr)->Values)
					{
						TargetMap.Add(PropPair.Key, PropPair.Value);
					}
				}
			}
		};

		const TSharedPtr<FJsonObject>* ObjBindingsPtr = nullptr;
		if (Root->TryGetObjectField(TEXT("object_properties"), ObjBindingsPtr) && ObjBindingsPtr)
		{
			ParseObjectBindings(*ObjBindingsPtr);
		}
		if (Root->TryGetObjectField(TEXT("blueprint_properties"), ObjBindingsPtr) && ObjBindingsPtr)
		{
			ParseObjectBindings(*ObjBindingsPtr);
		}

		// Parse optional explicit datatables bindings:
		// { "datatables": { "DT_Species": { "RowName": { "FieldName": "Value" } } } }
		const TSharedPtr<FJsonObject>* DtBindingsPtr = nullptr;
		if (Root->TryGetObjectField(TEXT("datatables"), DtBindingsPtr) && DtBindingsPtr && DtBindingsPtr->IsValid())
		{
			for (const TPair<FString, TSharedPtr<FJsonValue>>& DtPair : (*DtBindingsPtr)->Values)
			{
				const TSharedPtr<FJsonObject>* RowsObjPtr = nullptr;
				if (!DtPair.Value.IsValid() || !DtPair.Value->TryGetObject(RowsObjPtr) || !RowsObjPtr || !RowsObjPtr->IsValid())
				{
					continue;
				}
				TMap<FName, TMap<FString, TSharedPtr<FJsonValue>>>& TableMap = DataTableBindings.FindOrAdd(DtPair.Key);
				for (const TPair<FString, TSharedPtr<FJsonValue>>& RowPair : (*RowsObjPtr)->Values)
				{
					const TSharedPtr<FJsonObject>* FieldsObjPtr = nullptr;
					if (!RowPair.Value.IsValid() || !RowPair.Value->TryGetObject(FieldsObjPtr) || !FieldsObjPtr || !FieldsObjPtr->IsValid())
					{
						continue;
					}
					TMap<FString, TSharedPtr<FJsonValue>>& FieldMap = TableMap.FindOrAdd(FName(*RowPair.Key));
					for (const TPair<FString, TSharedPtr<FJsonValue>>& FieldPair : (*FieldsObjPtr)->Values)
					{
						FieldMap.Add(FieldPair.Key, FieldPair.Value);
					}
				}
			}
		}

		++LoadedCount;
	}

	UE_LOG(LogSharkHydrator, Log, TEXT("Loaded %d retail text JSON files (%d indexed strings, %d object binding groups, %d DataTable binding groups)"),
		LoadedCount, FlatStringLookup.Num(), ObjectPropertyBindings.Num(), DataTableBindings.Num());
	return LoadedCount;
}

bool FSharkTextHydrator::TryGetString(const FString& Category, const FString& Key, FString& OutValue) const
{
	const FString LookupKey = Category.ToLower() + TEXT(":") + Key.ToLower();
	if (const FString* Found = FlatStringLookup.Find(LookupKey))
	{
		OutValue = *Found;
		return true;
	}
	return false;
}

bool FSharkTextHydrator::TryResolveTokenString(const FString& InStr, FString& OutResolved) const
{
	// Supports placeholder token format: {{SHARK_TEXT:category:key}}
	static const FString TokenPrefix = TEXT("{{SHARK_TEXT:");
	static const FString TokenSuffix = TEXT("}}");

	if (!InStr.Contains(TokenPrefix))
	{
		return false;
	}

	FString Working = InStr;
	bool bAnyReplaced = false;

	int32 SearchPos = 0;
	while (true)
	{
		const int32 StartIdx = Working.Find(TokenPrefix, ESearchCase::CaseSensitive, ESearchDir::FromStart, SearchPos);
		if (StartIdx == INDEX_NONE)
		{
			break;
		}
		const int32 EndIdx = Working.Find(TokenSuffix, ESearchCase::CaseSensitive, ESearchDir::FromStart, StartIdx + TokenPrefix.Len());
		if (EndIdx == INDEX_NONE)
		{
			break;
		}

		const FString TokenBody = Working.Mid(StartIdx + TokenPrefix.Len(), EndIdx - (StartIdx + TokenPrefix.Len()));
		if (const FString* Replacement = FlatStringLookup.Find(TokenBody.ToLower()))
		{
			Working = Working.Left(StartIdx) + *Replacement + Working.Mid(EndIdx + TokenSuffix.Len());
			SearchPos = StartIdx + Replacement->Len();
			bAnyReplaced = true;
		}
		else
		{
			SearchPos = EndIdx + TokenSuffix.Len();
		}
	}

	if (bAnyReplaced)
	{
		OutResolved = MoveTemp(Working);
	}
	return bAnyReplaced;
}

bool FSharkTextHydrator::ApplyJsonValueToProperty(FProperty* Prop, void* ContainerPtr, const TSharedPtr<FJsonValue>& JsonVal) const
{
	if (!Prop || !ContainerPtr || !JsonVal.IsValid())
	{
		return false;
	}

	if (FStrProperty* StrProp = CastField<FStrProperty>(Prop))
	{
		FString Val;
		if (JsonVal->TryGetString(Val))
		{
			StrProp->SetPropertyValue_InContainer(ContainerPtr, Val);
			return true;
		}
	}
	else if (FTextProperty* TextProp = CastField<FTextProperty>(Prop))
	{
		FString Val;
		if (JsonVal->TryGetString(Val))
		{
			TextProp->SetPropertyValue_InContainer(ContainerPtr, FText::FromString(Val));
			return true;
		}
	}
	else if (FArrayProperty* ArrayProp = CastField<FArrayProperty>(Prop))
	{
		const TArray<TSharedPtr<FJsonValue>>* JsonArr = nullptr;
		if (JsonVal->TryGetArray(JsonArr) && JsonArr)
		{
			FScriptArrayHelper Helper(ArrayProp, ArrayProp->ContainerPtrToValuePtr<void>(ContainerPtr));
			Helper.Resize(JsonArr->Num());
			bool bAny = false;
			for (int32 i = 0; i < JsonArr->Num(); ++i)
			{
				const TSharedPtr<FJsonValue>& ElemJson = (*JsonArr)[i];
				if (!ElemJson.IsValid())
				{
					continue;
				}
				if (FStrProperty* InnerStr = CastField<FStrProperty>(ArrayProp->Inner))
				{
					FString Val;
					if (ElemJson->TryGetString(Val))
					{
						InnerStr->SetPropertyValue(Helper.GetRawPtr(i), Val);
						bAny = true;
					}
				}
				else if (FTextProperty* InnerText = CastField<FTextProperty>(ArrayProp->Inner))
				{
					FString Val;
					if (ElemJson->TryGetString(Val))
					{
						InnerText->SetPropertyValue(Helper.GetRawPtr(i), FText::FromString(Val));
						bAny = true;
					}
				}
			}
			return bAny;
		}
	}

	return false;
}

bool FSharkTextHydrator::ReplaceTokensInStruct(const UStruct* StructType, void* ContainerPtr) const
{
	if (!StructType || !ContainerPtr || FlatStringLookup.Num() == 0)
	{
		return false;
	}

	bool bModified = false;
	for (TFieldIterator<FProperty> PropIt(StructType); PropIt; ++PropIt)
	{
		FProperty* Prop = *PropIt;
		if (FStrProperty* StrProp = CastField<FStrProperty>(Prop))
		{
			const FString Current = StrProp->GetPropertyValue_InContainer(ContainerPtr);
			FString Resolved;
			if (TryResolveTokenString(Current, Resolved))
			{
				StrProp->SetPropertyValue_InContainer(ContainerPtr, Resolved);
				bModified = true;
			}
		}
		else if (FTextProperty* TextProp = CastField<FTextProperty>(Prop))
		{
			const FString Current = TextProp->GetPropertyValue_InContainer(ContainerPtr).ToString();
			FString Resolved;
			if (TryResolveTokenString(Current, Resolved))
			{
				TextProp->SetPropertyValue_InContainer(ContainerPtr, FText::FromString(Resolved));
				bModified = true;
			}
		}
		else if (FArrayProperty* ArrayProp = CastField<FArrayProperty>(Prop))
		{
			FScriptArrayHelper Helper(ArrayProp, ArrayProp->ContainerPtrToValuePtr<void>(ContainerPtr));
			if (FStrProperty* InnerStr = CastField<FStrProperty>(ArrayProp->Inner))
			{
				for (int32 i = 0; i < Helper.Num(); ++i)
				{
					const FString Current = InnerStr->GetPropertyValue(Helper.GetRawPtr(i));
					FString Resolved;
					if (TryResolveTokenString(Current, Resolved))
					{
						InnerStr->SetPropertyValue(Helper.GetRawPtr(i), Resolved);
						bModified = true;
					}
				}
			}
			else if (FTextProperty* InnerText = CastField<FTextProperty>(ArrayProp->Inner))
			{
				for (int32 i = 0; i < Helper.Num(); ++i)
				{
					const FString Current = InnerText->GetPropertyValue(Helper.GetRawPtr(i)).ToString();
					FString Resolved;
					if (TryResolveTokenString(Current, Resolved))
					{
						InnerText->SetPropertyValue(Helper.GetRawPtr(i), FText::FromString(Resolved));
						bModified = true;
					}
				}
			}
		}
	}

	return bModified;
}

bool FSharkTextHydrator::HydrateDataTable(UDataTable* DataTable) const
{
	if (!IsValid(DataTable) || !DataTable->GetRowStruct())
	{
		return false;
	}

	const UScriptStruct* RowStruct = DataTable->GetRowStruct();
	const TMap<FName, uint8*>& RowMap = DataTable->GetRowMap();
	bool bModified = false;

	// 1. Explicit DataTable bindings by asset name or package path
	const FString TableName = DataTable->GetName();
	const FString TablePath = DataTable->GetOutermost()->GetName();
	const TMap<FName, TMap<FString, TSharedPtr<FJsonValue>>>* BindingRows = DataTableBindings.Find(TableName);
	if (!BindingRows)
	{
		BindingRows = DataTableBindings.Find(TablePath);
	}

	if (BindingRows)
	{
		for (const TPair<FName, uint8*>& RowPair : RowMap)
		{
			if (!RowPair.Value)
			{
				continue;
			}
			if (const TMap<FString, TSharedPtr<FJsonValue>>* FieldMap = BindingRows->Find(RowPair.Key))
			{
				for (const TPair<FString, TSharedPtr<FJsonValue>>& FieldPair : *FieldMap)
				{
					if (FProperty* Prop = RowStruct->FindPropertyByName(FName(*FieldPair.Key)))
					{
						bModified |= ApplyJsonValueToProperty(Prop, RowPair.Value, FieldPair.Value);
					}
				}
			}
		}
	}

	// 2. Token replacement sweep across all rows
	for (const TPair<FName, uint8*>& RowPair : RowMap)
	{
		if (RowPair.Value)
		{
			bModified |= ReplaceTokensInStruct(RowStruct, RowPair.Value);
		}
	}

	return bModified;
}

bool FSharkTextHydrator::HydrateObjectProperties(UObject* TargetObject) const
{
	if (!IsValid(TargetObject))
	{
		return false;
	}

	const UClass* ObjClass = TargetObject->GetClass();
	if (!ObjClass)
	{
		return false;
	}

	bool bModified = false;

	// Match explicit bindings by class name (with or without _C suffix) or object name
	const FString ClassName = ObjClass->GetName();
	FString BaseClassName = ClassName;
	if (BaseClassName.EndsWith(TEXT("_C")))
	{
		BaseClassName.LeftChopInline(2, EAllowShrinking::No);
	}

	auto ApplyBindingGroup = [&](const FString& KeyName)
	{
		if (const TMap<FString, TSharedPtr<FJsonValue>>* PropMap = ObjectPropertyBindings.Find(KeyName))
		{
			for (const TPair<FString, TSharedPtr<FJsonValue>>& PropPair : *PropMap)
			{
				if (FProperty* Prop = ObjClass->FindPropertyByName(FName(*PropPair.Key)))
				{
					bModified |= ApplyJsonValueToProperty(Prop, TargetObject, PropPair.Value);
				}
			}
		}
	};

	ApplyBindingGroup(ClassName);
	if (BaseClassName != ClassName)
	{
		ApplyBindingGroup(BaseClassName);
	}
	ApplyBindingGroup(TargetObject->GetName());

	// Also resolve any {{SHARK_TEXT:category:key}} tokens in-place on string/text/array properties
	bModified |= ReplaceTokensInStruct(ObjClass, TargetObject);

	return bModified;
}

void FSharkTextHydrator::HydrateWorldObjects(UWorld* World) const
{
	if (!IsValid(World) || !HasLoadedTables())
	{
		return;
	}

	// Hydrate all loaded UDataTable assets
	for (TObjectIterator<UDataTable> It; It; ++It)
	{
		UDataTable* Table = *It;
		if (IsValid(Table) && Table->GetOutermost()->GetName().StartsWith(TEXT("/Game/Shark")))
		{
			HydrateDataTable(Table);
		}
	}

	// Hydrate BP_SharkHUD / BP_SharkGameMode CDOs so any newly spawned instances inherit hydrated text immediately.
	for (TObjectIterator<UClass> It; It; ++It)
	{
		UClass* Cls = *It;
		if (!IsValid(Cls))
		{
			continue;
		}
		const FString ClassName = Cls->GetName();
		if (ClassName.StartsWith(TEXT("BP_SharkHUD")) || ClassName.StartsWith(TEXT("BP_SharkGameMode")))
		{
			if (UObject* CDO = Cls->GetDefaultObject(false))
			{
				HydrateObjectProperties(CDO);
			}
		}
	}

	// Hydrate HUD, GameMode, and any Shark Blueprint actors in the world
	for (TActorIterator<AActor> It(World); It; ++It)
	{
		AActor* Actor = *It;
		if (!IsValid(Actor))
		{
			continue;
		}
		const FString ClassName = Actor->GetClass()->GetName();
		if (Actor->IsA<AHUD>() || Actor->IsA<AGameModeBase>() || ClassName.StartsWith(TEXT("BP_Shark")))
		{
			HydrateObjectProperties(Actor);
		}
	}
}
