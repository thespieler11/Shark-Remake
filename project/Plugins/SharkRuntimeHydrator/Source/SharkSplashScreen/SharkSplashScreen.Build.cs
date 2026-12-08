using UnrealBuildTool;

public class SharkSplashScreen : ModuleRules
{
	public SharkSplashScreen(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		PublicDependencyModuleNames.AddRange(new string[]
		{
			"Core"
		});

		PrivateDependencyModuleNames.AddRange(new string[]
		{
			"CoreUObject",
			"ApplicationCore",
			"MoviePlayer",
			"Slate",
			"SlateCore"
		});

		if (Target.Platform == UnrealTargetPlatform.Win64)
		{
			PublicSystemLibraries.Add("windowscodecs.lib");
		}
	}
}
