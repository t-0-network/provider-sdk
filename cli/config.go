package main

var Config = CLIConfig{
	ProductName:      "t0",
	Command:          "t0 init",
	Description:      "a new T-0 Network provider project",
	RoleRequired:     false,
	DefaultRole:      "",
	Languages:        []string{"go", "node", "python", "java", "csharp"},
	JavaSDKArtifacts: []string{"com.github.t-0-network:provider-sdk"},
}
