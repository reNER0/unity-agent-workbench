# Working on Unity Agent Workbench

- Preserve the original Unity project. Apply changes to the per-run copy and return a diff for review.
- Keep provider-specific behavior in the OpenAI adapter and project operations in the shared tool layer.
- Record verification outcomes from Unity processes and reports. Describe missing or failed evidence explicitly.
- Keep credentials out of source, logs, traces and Unity subprocess environments.
- Keep approval before edits. Bound API requests, tool calls, Unity subprocess duration and repair attempts.
