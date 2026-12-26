# FramePilot Studio — Paper Highlight Simple UI Update

এই আপডেটটি Paper Highlight page-কে FramePilot Studio-র Audio to CSV, Script-to-Image এবং Timeline Engine page-এর native workflow layout-এর সঙ্গে মিলিয়ে দেয়।

## কী পরিবর্তন হবে

- FramePilot-এর বর্তমান `page-heading`, `workflow-main` এবং `surface-panel` design ব্যবহার করবে।
- শুধু প্রয়োজনীয় control থাকবে: keyword/phrase, output format, mechanical sound effect, save location এবং Generate button।
- আলাদা preview canvas, 23-page thumbnail strip, renderer inspector বা decorative status card থাকবে না।
- Render চললে ছোট progress panel দেখাবে। Render শেষ হলে MP4 file list, Copy path এবং Open folder action দেখাবে।
- Existing PaperAnimation Python engine, main-process service, preload IPC, package.json ও অন্য workspace পরিবর্তন হবে না।

## Installation

1. FramePilot Studio বন্ধ করুন।
2. ZIP-এর সবকিছু FramePilot Studio root-এ Extract করুন—যে folder-এ `package.json` আছে।
3. `INSTALL_PAPER_HIGHLIGHT_SIMPLE_UI.bat` ডাবল-ক্লিক করুন।
4. সফল হলে FramePilot Studio বন্ধ করে আবার চালু করুন।

## Restore

`RESTORE_PAPER_HIGHLIGHT_SIMPLE_UI.bat` চালালে এই update install করার ঠিক আগের Paper Highlight UI ফিরিয়ে আনবে। Backup রাখা হবে:

`backups/PaperHighlightSimpleUI/<timestamp>/original/`

Restore করার সময় বর্তমান UI-এরও আলাদা safety copy তৈরি হবে।

## Safety

Installer structural validation শেষ না হওয়া পর্যন্ত কোনো backup বা source modification করে না। তিনটি ফাইলের timestamped backup তৈরি করে তারপর পরিবর্তন করে:

- `src/renderer/index.html`
- `src/renderer/paper-highlight/paper-highlight.js`
- `src/renderer/paper-highlight/paper-highlight.css`

Python renderer, renderer service, Electron IPC, package configuration, Motion Studio, Timeline Engine, user media বা অন্য project file পরিবর্তন করে না।
