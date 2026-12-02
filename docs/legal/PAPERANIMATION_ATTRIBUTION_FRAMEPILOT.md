# PaperAnimation — Third-party attribution

FramePilot Studio integrates the PaperAnimation newspaper-highlight renderer from:

- Upstream project: https://github.com/meetjunaid/PaperAnimation
- Local source: `PaperAnimation/skills/paper-animation/`
- Declared license: MIT (as identified by the upstream `SKILL.md` and project README)
- Entrypoint: `PaperAnimation/skills/paper-animation/scripts/make.py`
- Pinned Python dependencies: `PaperAnimation/skills/paper-animation/scripts/requirements.txt`

The upstream source and its bundled license/attribution files are retained in the project. The renderer's first run creates a separate user-cache virtual environment and installs its pinned Python packages; it does not modify FramePilot Studio's existing Python runtime. Review the individual dependency licenses before redistributing a packaged build.
