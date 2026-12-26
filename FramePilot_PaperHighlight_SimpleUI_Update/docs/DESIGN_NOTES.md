# Design Notes

The live FramePilot Studio source was reviewed before this update. Its production workspaces use:

- `.page-heading` and `.page-intro` for page identity
- `.workflow-main` for a single-column task flow
- `.surface-panel` with `.input-panel` and `.settings-panel`
- `.setting-row` for compact choices
- `.action-panel` with one primary action
- `.job-progress-panel` / `.output-result-panel` conventions for results

Paper Highlight now follows that established system instead of introducing a separate three-column creative-editor layout.

Intentionally removed from the visible page:

- Decorative newspaper mock preview
- Video preview player
- 23-page thumbnail sequence
- Separate renderer status/inspector column
- Redundant capability badges and explanatory microcopy

The feature remains functional through the existing `window.framepilot` PaperAnimation IPC API. The format values remain `both`, `vertical`, and `horizontal`.
