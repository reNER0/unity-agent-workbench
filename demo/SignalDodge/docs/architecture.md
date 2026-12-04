# Signal Dodge implementation notes

## Runtime
`Assets/Scripts/PilotState.cs` owns the score and alive state. `SignalDodgeGame.cs` owns lane movement, spawning, collision routing and the HUD. Prefer pure PilotState behavior for scoring features. Use the MonoBehaviour for rendering, input and frame updates.

## Tests
The PlayMode suite lives under `Assets/Tests/PlayMode`. Preserve the existing scoring and direct-hit checks. Add a focused test for a new state transition. A state test does not prove that the rendered HUD is readable.

## Editor and build
Use Unity 2022.3.62f2. The project keeps tracked asset metadata and an enabled Main scene. Keep generated caches and player builds outside the source project.
