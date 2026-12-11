# Test Video Copy Finder

This is a read-only Kodi 21 Omega preview. It does not move, rename, resize, delete, or change any Kodi library entries. It has no background service.

[Watch the captioned Kodi 21.3 walkthrough](https://youtu.be/MZbU5WX9avg). The video shows 0.1.7. To follow it exactly, use the 0.1.7 test ZIP; older builds may have different scan names and shortcuts.

1. Use the versioned test ZIP if one was provided, or [download the main ZIP](https://github.com/kcook98765/video-copy-finder/archive/refs/heads/main.zip), or use **Code → Download ZIP** on the GitHub repository. Install the ZIP through **Install from zip file** without extracting it. Open **Program add-ons → Video Copy Finder**. This is a manual preview install, not an update feed.
2. Start with a small local folder or a small share you can already read from Kodi. Try **Scan Kodi Movie Library** for indexed movies. Try **Scan Selected Folders** on two small folders if you want to find files across sources. Start at a Kodi source or drive, open the exact subfolder, then choose **Scan this folder**. The setup list should show that subfolder, not the whole drive. Choose Start read-only scan to begin.
3. Review **Verified identical bytes** and **Possible matches** separately. A useful test is a byte-for-byte copy in another folder, plus an older AVI and newer MKV with similar title/year names but different contents. The former should be verified; the latter should only be a hint. Intentional editions may also be listed as hints. Test Up/Down in the list, Right/Left between results and report buttons, and Back out of a match. Your prior selection should stay highlighted.
4. In a match group, press **OK** to mark one entry, then **Right → OK** to open **Review shortlist**. Open **Preview an action**, choose a simulation, and verify that the path is correct and **Confirm** cannot be selected. Back out and unmark the entry. No file or library action should occur.
5. Report your add-on version, Kodi version and platform, local/SMB/NFS source type, scan mode, roughly how many files were scanned, and what you expected versus what appeared. For a false match or missed pair, include anonymized example filenames and the label shown. Do not include login details, private paths, or an unredacted Kodi log. [Open a test report](https://github.com/kcook98765/video-copy-finder/issues/new?template=preview-test.md).

The preview does not analyze frames, compare playback quality, or test whether storage could safely be freed. If testing Windows and Kodi 22, retry the subfolder within the same drive, check whether the private JSON has the expected Windows paths, and flag any navigation difference. Real SMB/NFS and Kodi 22 behavior still need field feedback. ISO files are compared as whole images; videos stored inside are not examined.

## Optional redacted report

After scanning, choose **Export redacted test report** for a summary, or highlight a group and choose **Export redacted report for this match** in the right-hand actions. Preview the text and save it only if you want a file. Use a local folder, USB drive, or mounted filesystem path that Kodi can write to. File Manager can copy the saved text to a share; direct Kodi network destinations are not used by the add-on. Check the preview and attach the text to the issue yourself. No upload happens automatically.

## Optional private report with paths

Choose **Export private report with paths** to save the match list as a new local JSON file. It includes actual filenames and paths, so keep it private. Use the redacted export for anything you post or attach. If the scan is marked Partial, open **Scan overview and warnings** before treating the results as complete.
