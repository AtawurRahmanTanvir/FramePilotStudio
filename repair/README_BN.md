# FramePilot Studio — One-Click Repair Pack

**ব্যবহার:** ZIP-টি সরাসরি `E:\FramePilot_Studio` project root-এ Extract করুন। তারপর FramePilot বন্ধ রেখে `FRAMEPILOT_ONE_CLICK_REPAIR.bat`-এ double-click করুন।

## কী ঠিক করে
- Development Audio Engine-এর Python selection `.build-runtime-venv`-কে অগ্রাধিকার দেয়; ইতিমধ্যে ঠিক থাকলে আবার পরিবর্তন করে না।
- Motion Runtime Manager-এ Install / Verify / Repair / Refresh চলাকালে একাধিক অপারেশন শুরু হতে দেয় না।
- চলমান Runtime operation-এর সময় বাটনগুলো disable হয় এবং শেষে আবার enable হয়।
- Worker Isolation-এর UI status-এ ভুলভাবে `NOT READY` না দেখিয়ে `SECURITY BLOCKED` দেখায়।
- নিরাপত্তা-সংক্রান্ত লেখা সংশোধন করে, যাতে Job Object capability check-কে পূর্ণ Sandbox হিসেবে দাবি না করে।
- Worker process-কে Job Object-এ যুক্ত ও যাচাই না করা পর্যন্ত `process_tree_containment` READY হতে পারে না—এটি fail-closed রাখা হয়।
- Runtime Manager-এর narrow-window layout উন্নত করে।
- পরিবর্তনের আগে প্রতিটি source file-এর backup নেয়; rollback BAT-ও আছে।

## স্বয়ংক্রিয় যাচাই
BAT চালালে PowerShell:
1. project root যাচাই করে;
2. FramePilot চালু থাকলে পরিবর্তন না করে থামে;
3. বদলানোর আগেই backup নেয়;
4. source patch করে;
5. JavaScript syntax check, Python compile, Audio runtime-info এবং Python test suite চালায় (যেখানে interpreter পাওয়া যায়);
6. report ও log backup folder-এ রাখে।

## গুরুত্বপূর্ণ সীমাবদ্ধতা
এই ZIP একটি **source repair overlay**, সম্পূর্ণ standalone app বা installer নয়। এটি `node_modules`, Python runtime, model weights, user settings, project files বা media বহন করে না।

**Motion imported-project rendering এখনো production-ready নয়।** Windows project-only filesystem restriction, outbound network denial এবং স্বাধীন adversarial verification সম্পন্ন হয়নি। এই কারণে Worker Isolation fail-closed থাকবে; ZIP-এর BAT কখনো security policy-কে জোর করে `validated` করবে না। এটা ইচ্ছাকৃত নিরাপত্তা ব্যবস্থা।

`ROLLBACK_REPAIR.bat` সর্বশেষ backup থেকে পরিবর্তিত source files ফিরিয়ে আনবে। Backup নিজে মুছে ফেলা হয় না।

### নতুন BAT সংশোধন
আগের BAT-এ Python runtime-info চালানোর সময় pyannote-এর stderr warning PowerShell terminating error হিসেবে ধরা পড়েছিল। নতুন সংস্করণে Node/Python command-এর stdout ও stderr আলাদা log-এ capture হয়; শুধু প্রকৃত non-zero exit code-কে command failure ধরা হয়। তাই warning-এর কারণে মাঝপথে source rollback হবে না।
