FRAMEPILOT STUDIO — MOTION PROCESS LIMIT TEST FIX

এই প্যাচ শুধু একটি automated test সংশোধন করে:
product-assets/motion-producer/tests/test_phase5_security_and_containment.py

যা বদলাবে:
- Parent helper process-কে Job Object-এ assign করার পরেই child spawn শুরু হবে।
- Windows WinError 1816 (Not enough quota) হলে সেটিকে ActiveProcessLimit enforcement-এর প্রত্যাশিত ফল হিসেবে শনাক্ত করবে।
- অন্য OSError হলে সেটিকে সফলতা হিসেবে গণ্য করবে না।
- Source test file-এর timestamped backup তৈরি হবে।
- Python syntax check ব্যর্থ হলে original test file restore হবে।

যা বদলাবে না:
- backend/motion/sandbox_launcher.py
- worker-policy.json / worker-policy.template.json
- process_tree_containment security status
- Render security gate (এটি BLOCKED-ই থাকবে যতক্ষণ filesystem/network isolation independently validated না হয়)

ব্যবহার:
1. ZIP extract করো। Extract করা folder-এর ভেতরে FP_Motion_ProcessLimit_Test_Fix থাকবে।
2. APPLY_PROCESS_LIMIT_TEST_FIX.bat চালাও।
   Script parent folders থেকে আসল FramePilot Studio root নিজে খুঁজে নেবে।
3. সফল হলে PowerShell-এ চালাও:

Set-Location E:\FramePilot_Studio
.\.build-runtime-venv\Scripts\python.exe -m unittest product-assets.motion-producer.tests.test_phase5_security_and_containment.TestPhase5JobObjectLimits.test_job_active_process_limit_enforced -v

উপরের unittest dotted path-এ folder name-এ hyphen থাকায় সেটি Python module path হিসেবে বৈধ নয়। তাই নির্ভরযোগ্য command হলো:

.\.build-runtime-venv\Scripts\python.exe -m unittest discover -s .\product-assets\motion-producer\tests -p "test_phase5_security_and_containment.py" -v

তারপর পুরো suite:
.\.build-runtime-venv\Scripts\python.exe -m unittest discover -s .\product-assets\motion-producer\tests -p "test_*.py" -v

নোট: প্যাচটি Windows PowerShell 5.1 target করে লেখা। এই পরিবেশে Windows Job Object execution চালিয়ে যাচাই করা সম্ভব হয়নি। Test output-ই চূড়ান্ত প্রমাণ।
