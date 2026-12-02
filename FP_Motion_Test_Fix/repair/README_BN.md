# FramePilot Studio — Motion Test Alignment Patch

এই Patch শুধু দুটি Motion Producer test file পরিবর্তন করে। Production runtime, Audio Engine, project, media, model, settings বা output পরিবর্তন করে না।

## প্রয়োগ
1. FramePilot Studio বন্ধ করো।
2. Patch folder-টি অবশ্যই `E:\FramePilot_Studio`-এর ভেতরে রাখো। অন্য drive বা unrelated folder থেকে চালালে project root খুঁজে পাবে না.
3. ZIP Extract করলে `FP_Motion_Test_Fix` নামে wrapper folder তৈরি হতে পারে। সেটি `E:\FramePilot_Studio`-এর ভেতরে থাকলেই হবে; patch এখন parent folder-গুলোতে খুঁজে আসল project root নিজে শনাক্ত করবে।
4. `APPLY_MOTION_TEST_FIX.bat` Double-click করো।
5. Patch একটি timestamped backup তৈরি করবে।

## কী পরিবর্তন হবে
- `process_tree_containment`-এর দুটি stale assertion এখন conservative runtime status-এর সঙ্গে মিলবে। Job Object তৈরি হওয়া মাত্র production worker tree validated বলে দাবি করা হবে না।
- Active Process Limit test helper-কে আগে Job Object-এ assign করবে, তারপর stdin signal দিয়ে child process তৈরি করতে দেবে। এতে আগের startup race দূর হবে এবং failure হলে stdout, stderr ও exit code দেখা যাবে।
- আলাদা descendant process-tree test অপরিবর্তিত থাকবে।

## এরপর Test চালানো
PowerShell:

```powershell
Set-Location E:\FramePilot_Studio
.\.build-runtime-venv\Scripts\python.exe -m unittest discover -s .\product-assets\motion-producer\tests -p "test_*.py" -v
```

## Rollback
`ROLLBACK_MOTION_TEST_FIX.bat` চালালে সর্বশেষ Patch backup থেকে শুধু ওই দুটি test file restore হবে।

**Security note:** এই Patch imported-project rendering unlock করে না। Filesystem scope এবং outbound network denial স্বাধীনভাবে implement ও adversarialভাবে যাচাই না হওয়া পর্যন্ত rendering BLOCKED থাকবে। Test pass হওয়া production security certification নয়।
