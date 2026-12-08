using UnrealBuildTool;

public class SharkRuntimeHydrator : ModuleRules
{
	public SharkRuntimeHydrator(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		PublicDependencyModuleNames.AddRange(new string[]
		{
			"Core",
			"CoreUObject",
			"Engine"
		});

		PrivateDependencyModuleNames.AddRange(new string[]
		{
			"RenderCore",
			"RHI",
			"ImageCore",
			"ImageWrapper",
			"Json",
			"JsonUtilities",
			"AudioExtensions",
			"AudioMixer",
			"PhysicsCore",
			"Chaos",
			"InputCore",
			"Slate",
			"SlateCore"
		});

		if (Target.Platform == UnrealTargetPlatform.Win64)
		{
			PublicSystemLibraries.Add("windowscodecs.lib");
		}
	}
}
