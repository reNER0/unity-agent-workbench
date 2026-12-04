# Signal Dodge implementation notes

## Runtime
`Assets/Scripts/PilotState.cs` owns the score and alive state. `SignalDodgeGame.cs` owns lane movement, spawning, collision routing and the HUD. Prefer pure PilotState behavior for scoring features. Use the MonoBehaviour for rendering, input and frame updates.

## Tests
The PlayMode suite lives under `Assets/Tests/PlayMode`. Preserve the existing scoring and direct-hit checks. Add a focused test for a new state transition. A state test does not prove that the rendered HUD is readable.

## Editor and build
Use Unity 2022.3.62f2. The project keeps tracked asset metadata and an enabled Main scene. Keep generated caches and player builds outside the source project.

## Unity references

- [Unity Test Framework command-line options](https://docs.unity3d.com/Packages/com.unity.test-framework@1.1/manual/reference-command-line.html) documents PlayMode selection, exact test filters and XML results.
- [Unity 2022.3 BuildPipeline.BuildPlayer](https://docs.unity3d.com/2022.3/Documentation/ScriptReference/BuildPipeline.BuildPlayer.html) documents how scene paths and the target are supplied to the editor build call.
- [Unity 2022.3 command-line arguments](https://docs.unity3d.com/2022.3/Documentation/Manual/EditorCommandLineArguments.html) documents batch mode, project location and build target selection.
