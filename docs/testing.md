# Test Video Copy Finder

Use a disposable Kodi profile and synthetic fixtures for the 0.1.14 draft. Video Copy Finder only reviews files and library entries. It has no background service.

[Watch the captioned Kodi 21.3 walkthrough](https://youtu.be/MZbU5WX9avg). The video shows 0.1.7. To follow it exactly, use the 0.1.7 test ZIP; older builds may have different scan names and shortcuts.

1. Use the versioned test ZIP if one was provided, or [download the main ZIP](https://github.com/kcook98765/video-copy-finder/archive/refs/heads/main.zip), or use **Code → Download ZIP** on the GitHub repository. Install the ZIP through **Install from zip file** without extracting it. Open **Program add-ons → Video Copy Finder**. This is a manual preview install, not an update feed.
2. Start with a small local folder or a disposable share. Try **Scan Kodi library** for indexed movies. **Scan selected folders** opens the folder chooser directly. Choose a subfolder, select **Use this folder**, and verify the setup shows the selected subfolder. Add a second folder or start the scan. Test Back from the chooser and confirm the scan has not started.
3. Use a byte-for-byte copy and a pair with similar names and differing contents. Compare **Identical files** with **Possible matches**. Press **OK** on a match to show its files, then **OK** on a file to review it. Press **OK** again for nearby files and use **Back** to return to the same file.
4. Use **Right** to find **Choose a copy to keep**. Choose another copy, cancel a subsequent choice, then clear it with **None selected**. Check the reference appears only after selection and that Back from its picker preserves it. In the file list, choose **Mark / unmark** on two entries and open **Shortlist** to review the second. Back should preserve the highlighted file and the marks.
5. Report your add-on version, Kodi version and platform, local/SMB/NFS source type, scan mode, roughly how many files were scanned, and what you expected versus what appeared. For a false match or missed pair, include anonymized example filenames and the label shown. Do not include login details, private paths, or an unredacted Kodi log. [Open a test report](https://github.com/kcook98765/video-copy-finder/issues/new?template=preview-test.md).

The preview compares no frames or playback quality. ISO files are compared as whole images. On Windows, check navigation and Windows paths in the private JSON.

## Focused details and Compare

1. In a match with two eligible files, use **Up/Down** to switch between them. The right pane should follow the highlight and show the file name, folder and size right away. For library matches, also check resolution, codec and runtime. Missing scan information should show as **Unknown**.
2. On the second file, use **Right → Compare**. The comparison should open with the highlighted file on the left and the other file on the right without a picker. Open **Full paths** if a long folder was shortened. Back returns to Compare and then to the same file. **Left** returns the cursor to the file list.
3. In a group with three eligible files, use **Compare** and choose the other file explicitly. Check that Back from the chooser returns to the original list and that comparing leaves the shortlist unchanged. Check both layouts at 1080p and 720p. On a display below 1280×720, the comparison uses a stacked text view.

## Cleanup inventory, Folder health and holding destinations

1. Put a video, subtitle, NFO, poster, second video and a subfolder named `extras` in one synthetic directory. From the candidate preview, choose **See nearby files**. Verify each category, then repeat with more than 256 entries, an unavailable directory and a symlink in a local path. The preview should show a stopping message and distinguish truncated, partial and unverified listings. On a disposable SMB/NFS share, repeat with a genuine empty folder and then a disconnected share. The VFS empty response should remain unverified. Test with Kodi’s hidden-file display setting enabled and disabled inside the disposable profile. A listing with unverified visibility is partial.
2. Open **Tools → Folder Health**. Choose the fixture root. Check the artwork file ranking and the artwork and total folder sizes. For local sidecar hints, try `Film Title.en.srt` beside `Film Title.mkv`, shared `poster.jpg` and an unmatched `Different Title.nfo`. Add unknown files and an inaccessible child folder, then repeat and try Cancel. Verify incomplete coverage and suppressed hints. Compare fixture hashes before and after.
3. Scan and open **Move (Dry Run)** for a synthetic file. From that preview, open **Holding folders for Move (Dry Run)**. Pair an existing holding folder with the media root and then add a more specific mapping for a nested source. Preview one file from the nested source. Verify the destination preserves the path relative to the nested root. Repeat with a sibling root with a similar prefix, an existing target file, a directory in the target file’s place, overlapping roots and a vanished target. An existing target or overlap should stop the preview. An unavailable or ambiguous check should be unverified. Verify the holding tree stays unchanged. Back out of the mapping screen without editing; the preview should stay open without repeating its checks. Confirm that Delete and Tools do not expose destination setup.
4. Exercise both scan exports. Check that the private JSON includes expected duplicate-scan paths with URL credentials and options stripped. The redacted report should exclude names and paths entirely. Both exports should omit the shortlist, inventory and holding settings.

For native qualification, repeat with isolated Omega and Piers profiles using the exact draft ZIP. Use a fresh synthetic library and holding tree for each. Record the Kodi version, installation method, visible status and before/after fixture hashes. Test live SMB/NFS only against a disposable share. Label mocked VFS results separately.

## Delete and Move Dry Run

1. In add-on Settings, open **Delete mode** and **Move mode**. Each must show **Dry Run** and offer only that value. Scan a disposable local folder containing two identical videos, open the group and review one file. Press **Right** to reach **File actions · Dry Run**.
2. Open **Delete (Dry Run)**. On local POSIX, expect the scan-time byte match and current metadata match to be shown separately. Open **Developer details** and check that the proposed `xbmcvfs.delete` appears as commented source with one operand. Use a filename with double quotes and brackets. Back should return to the final review. Cancel once and check that the Delete row stays selected. Reopen it and choose **Confirm Dry Run**. Expect **No files changed**.
3. Open **Move (Dry Run)**. Start without a mapping, then pair the synthetic source with an existing holding folder. For a verified POSIX case use an existing destination parent on the same filesystem. Developer details should show commented `xbmcvfs.rename` with the exact source and proposed destination. Repeat with an existing destination, overlapping folder or missing destination parent. Verify **Blocked** and that no exact proposed call appears. Confirming a blocked run should still report **No files changed**.
4. Repeat from a possible match, a shared library path and a partial scan. Inspect the blocking reasons. On Windows, a missing target remains unverified. On a disposable NAS share, disconnect before the review and verify that the listing and identity checks stop. Check that the file selection, shortlist and fixture digest stay unchanged and neither report includes proposed code or settings.

### Windows drive and UNC checks

- For the Omega regression, use the exact candidate ZIP in a disposable Kodi 21.3 profile and record its SHA-256, the embedded Python version, and whether Kodi installed it or loaded an exact extraction. Use the existing synthetic media folder, video, artwork and holding conflict. Verify Folder health uses the handle sizes when Kodi lists a file as zero bytes. Include a truly empty synthetic file. Use explicit failures in test scripts so optimized Kodi Python still checks expected states.
- Start with an ordinary path such as `C:\TestMedia\Films`, then repeat on a disposable UNC share such as `\\TestNAS\Samples\Films` if available. Use the exact spelling shown in the folder chooser. The draft accepts legacy Win32 path lengths and checks up to 256 entries in each ancestor to confirm the named component. A larger ancestor, a missing volume or file ID, and case collisions can stop a check.
- Compare Folder health sizes and the containing-folder inventory. Use disposable fixtures with a junction or symlink in an ancestor or listed entry, a directory renamed during inspection, or a disconnected UNC share. Those checks should stop with incomplete or unverified coverage. The Windows scan uses repeated path-based metadata checks and omits orphan-sidecar hints.
- Test holding with an ordinary existing target file, a target inside a media root and a target name absent from the observed listing. Expect a conflict, overlap and an unverified destination respectively. Repeat with a mapped drive and UNC path to the same disposable share. A Windows path name or different volume/file IDs cannot rule out aliases.
- If a check stops, record its exact reason and keep the fixture unchanged. The draft distinguishes an unavailable path, an unavailable handle API, and missing or inconsistent volume/file IDs. An inaccessible or unsupported provider must leave the destination unverified.

## Optional redacted report

After scanning, open **Reports** and choose **Shareable report (no paths)**. The same menu offers **Shareable report for this match** when a match is highlighted. Preview the text and save it only if you want a file. Use a local folder, USB drive, or mounted filesystem path that Kodi can write to. File Manager can copy the saved text to a share; direct Kodi network destinations are not used by the add-on. Check the preview and attach the text to the issue yourself. No upload happens automatically.

## Optional private report with paths

In **Reports**, choose **Private report (includes paths)** to save the match list as a new local JSON file. It includes actual filenames and paths, so keep it private. Use the redacted export for anything you post or attach. If the scan is marked Partial, open **Scan details and warnings** before treating the results as complete.

### Extras and two selected folders

1. In a fresh test profile, prepare two synthetic roots named Classics and Drama. Place an exact byte-for-byte video copy across the two roots, an unrelated same-size video, and two different encodings with the same title and year in their filenames.
2. Under Classics, place an `Extras` folder with a byte-for-byte copy of the first video. Put a different video in a folder named `Extras Collection`.
3. Run **Scan Selected Folders** with both sources. By default, the verified group has three files, and the different encodings are possible matches only.
4. Enable **Settings → Scan options → Skip Extras subfolders** and repeat. The verified group has two files, the summary reports one skipped subfolder, and Extras Collection remains in scope. Select Extras itself as an additional root once to verify that an explicit selection overrides the filter.
5. Repeat on authorized disposable SMB and NFS shares using only test data. Compare source names, sizes, modification times and file hashes before and after. Check an unavailable source separately; the result should be partial, not success with zero matches. Do not use a household media share for this test.
