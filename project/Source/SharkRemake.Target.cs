using UnrealBuildTool;
using System.Collections.Generic;

public class SharkRemakeTarget : TargetRules
{
	public SharkRemakeTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Game;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.AddRange(new string[] { "SharkRemake" });
	}
}
