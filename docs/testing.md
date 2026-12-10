# Test Video Copy Finder 0.1.3

This is a read-only Kodi 21 Omega preview. It does not move, rename, resize, delete, or change any Kodi library entries. It has no background service.

1. [Download the main ZIP](https://github.com/kcook98765/video-copy-finder/archive/refs/heads/main.zip), or use **Code → Download ZIP** on the GitHub repository. Install `video-copy-finder-main.zip` through **Install from zip file** without extracting it. Open **Program add-ons → Video Copy Finder**. This is a manual preview install, not an update feed.
2. Start with a small local folder or a small share you can already read from Kodi. Try **Quick Scan** for indexed movies. Try **Full Scan** on two small folders if you want to find files across sources. Start at a Kodi source or drive, open the exact subfolder, then choose **Scan this folder**. The confirmation should list that subfolder, not the whole drive.
3. Review **Verified identical bytes** and **Possible matches** separately. A useful test is a byte-for-byte copy in another folder, plus an older AVI and newer MKV with similar title/year names but different contents. The former should be verified; the latter should only be a hint. Intentional editions may also be listed as hints. Test Up/Down in the list, Right/Left between results and report buttons, and Back out of a match. Your prior selection should stay highlighted.
4. Report your Kodi version and platform, local/SMB/NFS source type, scan mode, roughly how many files were scanned, and what you expected versus what appeared. For a false match or missed pair, include anonymized example filenames and the label shown. Do not include login details, private paths, or an unredacted Kodi log. [Open a test report](https://github.com/kcook98765/video-copy-finder/issues/new?template=preview-test.md).

The preview does not analyze frames, compare playback quality, or test whether storage could safely be freed. If testing Windows and Kodi 22, retry the subfolder within the same drive, check whether the private JSON has the expected Windows paths, and flag any navigation difference. Real SMB/NFS and Kodi 22 behavior still need field feedback. ISO files are compared as whole images; videos stored inside are not examined.

## Optional redacted report

After scanning, choose **Export redacted test report** for a summary, or choose the export option inside a selected match. Preview the text and save it only if you want a file. Use a local folder, USB drive, or mounted filesystem path that Kodi can write to. File Manager can copy the saved text to a share; direct Kodi network destinations are not used by the add-on. Check the preview and attach the text to the issue yourself. No upload happens automatically.

## Optional private report with paths

Choose **Export private report with paths** to save the match list as a new local JSON file. It includes actual filenames and paths, so keep it private. Use the redacted export for anything you post or attach. If the scan is marked Partial, open **Scan overview and warnings** before treating the results as complete.
