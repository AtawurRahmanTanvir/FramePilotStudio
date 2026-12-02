# FramePilot Studio — Paper Highlight Studio Update (Installer Hotfix v3)

## কীভাবে ইনস্টল করবেন

1. ZIP-এর সব ফাইল `FramePilotStudio` project root-এ Extract করুন। `package.json` এবং `src/` যে ফোল্ডারে আছে, সেটিই root।
2. Root-এর `INSTALL_PAPER_HIGHLIGHT.bat`-এ ডাবল-ক্লিক করুন।
3. Installer প্রথমে project files যাচাই করবে, তারপর PaperAnimation-এর Python dependency-গুলো আলাদা user-cache virtual environment-এ install/verify করবে। প্রথমবার প্রায় 250 MB download হতে পারে।
4. প্রয়োজনীয় source files backup করে নতুন workspace, secure IPC bridge এবং build packaging entry যুক্ত করবে। Root-এর README.md ছাড়া অন্য root-level `.md`/`.txt` documentation `docs/`-এর subfolder-এ সরাবে।
5. Installation শেষে `npm start` দিয়ে FramePilot Studio চালু করার চেষ্টা করবে।

## নতুন workspace

Sidebar-এ **Paper Highlight** tab যোগ হবে। Keyword/phrase লিখে Both, Vertical 9:16 অথবা Landscape 16:9 নির্বাচন করো। Mechanical projector sound ঐচ্ছিক। Render শেষে app-এর ভেতরে preview, output folder খোলা এবং file path copy করা যাবে।

## নিরাপত্তা ও আগের কাজ

- কোনো existing source বা project media delete করা হয় না।
- যেসব source/config file পরিবর্তন হয়, তাদের original copy `backups/PaperHighlightFeature/<timestamp>/`-এ থাকে।
- Root README.md রাখা হয়; অন্য root documentation সংগঠিত করা হয় এবং `docs/INDEX.md` বানানো হয়।
- Existing Audio-to-CSV, Timeline Engine এবং Motion Studio-এর renderer/backend logic পরিবর্তন করা হয় না।
- নতুন Electron feature renderer থেকে সরাসরি process চালায় না; allow-listed preload/IPC ব্যবহার করে।
- Existing PaperAnimation script ও pinned requirements reuse করা হয়।

## Rollback

Root-এর `RESTORE_PAPER_HIGHLIGHT.bat` চালালে সর্বশেষ backup ব্যবহার করে source patch আগের অবস্থায় ফিরবে। Installer-এর backup folder delete করো না, যতক্ষণ না app পরীক্ষা করে নিশ্চিত হয়েছ।

## সীমাবদ্ধতা

এই update project source tree-তে feature যোগ করে এবং dev app (`npm start`) চালু করার চেষ্টা করে। Microsoft Store/MSIX installer নিজে থেকে rebuild বা publish করে না। Release build করতে হলে project-এর স্বাভাবিক packaging/release validation workflow চালাতে হবে।

## Installer hotfix v3

v3-তে renderer index-এর script insertion আর `motion-studio.js`-এর নির্দিষ্ট tag-এর ওপর নির্ভর করে না। FramePilot-এর local build-এ script list বা versioned asset URL আলাদা হলেও Paper Highlight module সব existing script-এর পরে, unique `</body>` tag-এর আগে যুক্ত হবে। ফলে app initialization order বজায় থাকবে।

v2-এর Windows path quoting এবং exit-code fixes বহাল আছে। আগের run-এ installation `index.html`-এর অনুপস্থিত script anchor-এ থেমেছিল; সেই source-patching stage শুরুর আগেই preflight validation ব্যর্থ হওয়ায় তখন project source files পরিবর্তিত হয়নি এবং backup তৈরি হয়নি।

নতুন v3 ZIP সম্পূর্ণভাবে একই FramePilot Studio root-এ Extract করো। Replace prompt এলে `FramePilot_PaperHighlight_Update` payload folder-এর ফাইলগুলো এবং root-এর `INSTALL_PAPER_HIGHLIGHT.bat` ও `RESTORE_PAPER_HIGHLIGHT.bat` replace করবে। তারপর নতুন installer চালাবে।
