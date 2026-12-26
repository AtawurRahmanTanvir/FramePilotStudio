# Verification

Local package verification covers:

- ZIP integrity
- Python installer syntax
- JavaScript syntax with `node --check`
- HTML parse and required control IDs
- Confirming the new page contains no preview, stage or sequence markup
- Installation into an isolated FramePilot fixture
- Timestamped backup creation
- Byte-for-byte restore of the three modified UI files

A live run inside the user's Windows installation is not claimed by this package. The update retains the existing renderer service and IPC calls and does not change video encoding behavior.
