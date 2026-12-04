# Recorded evidence

| Run | Evidence |
| --- | --- |
| [Streak milestone](streak-five/report.json) | Live Codex plan, implementation and read-only review. All three PlayMode tests passed and Unity produced a playable build. |
| [Streak milestone with a controlled fault](streak-five-injected/report.json) | The evaluation driver injected CS1525 after the first edit. The agent repaired the error and the next compilation, test suite and build passed. |
| [One-hit shield through the browser service](one-hit-shield-web/report.json) | A separate exploratory Codex task. A live plan was approved via HTTP, reviewed and exported as a downloadable build. |
| [Round integration](round-integration/report.json) | Unity checks for the baseline, including real game-controller dispatch of score, collision and reset behavior. |

Project paths in the exported evidence are relative placeholders. Usage files contain observed Codex token counts and no API price estimate. These cases demonstrate an implementation and a repair path. They do not form a model ranking or a repeated-run reliability estimate.

## Codex reasoning comparison

Both runs used the same streak task, Unity 2022.3.62f2, baseline tree `9661b519`, one allowed repair and a separate review. An evaluator-owned PlayMode test exercised the real lane crossings, the exact score threshold, the fatal hit and the round reset. Both runs passed it, all five PlayMode tests and the build, with no critical review findings.

| Effort | PlayMode | Repair cycles | Time excluding approval | Input tokens | Cached input tokens | Output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Low](streak-contract-low/report.json) | 5/5 | 0 | 104.3 s | 159,862 | 107,008 | 1,690 |
| [Medium](streak-contract-medium/report.json) | 5/5 | 0 | 203.5 s | 812,156 | 734,720 | 4,556 |

This is one run per setting. The two runs overlapped on one Mac, so these times include shared-machine effects. The medium reviewer made more inspection calls, including a long check of Unity's editor assemblies. The automatable behavior passed at both efforts; HUD readability and manual input still require visual verification. Token counts are observations from Codex, with no API prices attached.
