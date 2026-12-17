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

		// Compile out scratch/QA-only -StartMap/-StartMapOpts/qasnap/murk_qa.txt hooks by default.
		// QA scratch builds can re-enable them by setting SHARK_ENABLE_STARTMAP_QA=1.
		PublicDefinitions.Add("SHARK_ENABLE_STARTMAP_QA=0");
	}
}
