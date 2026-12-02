# Paper Highlight Studio — Implementation Notes

This update adds a native FramePilot Studio workspace around the repository's existing PaperAnimation renderer.

- Renderer entry point: `PaperAnimation/skills/paper-animation/scripts/make.py`
- UI: `src/renderer/paper-highlight/`
- Electron service: `src/main/paper-animation-service.js`
- Preload API: allow-listed `paperAnimation*` methods only
- Preview transport: `framepilot://paper-output/`, restricted to output roots approved by the main-process folder picker
- Export: vertical 2160×3840 and landscape 3840×2160 MP4, 60 FPS; 3-second upstream sequence
- Both-format export is deliberately sequential to lower peak memory use.

Every render is placed in a unique timestamped subfolder. Existing MP4 files are not overwritten by the integration.


## Installer hotfix v3

The renderer index patch appends `paper-highlight.js` immediately before the unique closing `</body>` tag rather than matching a specific Motion Studio script tag. This supports local FramePilot builds where the existing renderer script list differs. The new module still loads after all existing renderer scripts.
