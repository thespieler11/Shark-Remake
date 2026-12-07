using UnrealBuildTool;

public class SharkRemake : ModuleRules
{
	public SharkRemake(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		PublicDependencyModuleNames.AddRange(new string[]
		{
			"Core",
			"CoreUObject",
			"Engine",
			"SharkRuntimeHydrator"
		});
	}
}
