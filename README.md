# Video Copy Finder

A read-only Kodi Program add-on for reviewing possible duplicate videos on local disks and NAS shares. The first target is Kodi 21 Omega, starting with movies.

This preview scans, compares and simulates file actions. It leaves media files, folders and Kodi library entries unchanged. No cloud service or AI is required to run it.

See the [first-release scope](docs/read-only-scope.md) and [development issues](https://github.com/kcook98765/video-copy-finder/issues). For a test ZIP and current limits, see the [tester guide](docs/testing.md).

## Watch the 0.1.14 walkthrough

[![Play the Video Copy Finder 0.1.14 walkthrough on YouTube](docs/screenshots/walkthrough-014.png)](https://youtu.be/Vi4XaTD23Fo)

[Watch on YouTube (2:48, captioned)](https://youtu.be/Vi4XaTD23Fo). The walkthrough uses a fictional collection in disposable Kodi 22 Piers. It shows the simpler scan and review screens. Delete and Move are Dry Run only; they do not change any files or library entries.

- [0:59 — Compare two files side by side](https://youtu.be/Vi4XaTD23Fo?t=59)
- [1:30 — Review a Delete Dry Run](https://youtu.be/Vi4XaTD23Fo?t=90)
- [2:07 — See why a Move Dry Run stops without a holding folder](https://youtu.be/Vi4XaTD23Fo?t=127)

[Older 0.1.7 walkthrough](https://youtu.be/MZbU5WX9avg) (previous interface).


## How the report matches videos

Scan Kodi library reports metadata-based candidates. Scan selected folders checks actual file bytes for exact copies and shows a separate filename-only report for possible matches.

| Result | How it is found | What it means |
| --- | --- | --- |
| **Same file listed more than once** | Two Kodi library rows reference the exact same path. | This can be a duplicate library entry, but is not evidence of two stored files. Different-looking paths may still point to the same underlying file. Display paths hide URL credentials; matching still uses the underlying path value. |
| **Likely same movie** | Entries on different paths share a typed IMDb or TMDb ID and have no conflicting known IDs in the group. | Kodi identifies them as the same title; they may be different encodes, languages, cuts, or editions. |
| **Possible match · title and year** | Entries on different paths share a title after case and whitespace normalization and the same known year, without conflicting known IDs. | A lead to review, not proof. Similar titles, missing years, and conflicting IDs are not enough to confirm a match. |
| **Identical files** | In the folder scan, files with matching sizes have all their bytes read and produce the same SHA-256 hash. | The files match byte for byte. This does not imply their folders, external subtitles, or artwork match, or that removing one path would free space. |
| **Possible match · filename** | Scan selected folders compares normalized filenames, ignoring the extension and a limited set of trailing format and transfer tags. A trailing year can strengthen a hint. Conflicting years, common episode and disc-part patterns, and generic names are screened out. | This is a filename hint, not a content comparison. A missing year weakens it. Different names or an unrecognized trailing tag can still hide a true duplicate. |

**Scan Kodi library** looks at all movies indexed in the active Kodi profile across all sources, regardless of what you were browsing. It does not read file contents. **Scan selected folders** inspects local or NAS folders you select, including video files Kodi hasn't indexed. It only hashes viable candidates. Inaccessible sources, files that change during verification, and cancelled scans are reported separately. An incomplete scan is not evidence that a source has no duplicates.

No scan changes your media, folders, or Kodi library.

## Install on Kodi 21 Omega

### Preferred: kcook-lab-repo

1. Follow the [kcook-lab-repo setup instructions](https://kcook98765.github.io/kcook-lab-repo/) to add the repository in Kodi.
2. Once Video Copy Finder is listed, choose **Add-ons → Install from repository → kcook-lab-repo → Program add-ons → Video Copy Finder → Install**. Installing from the repository lets Kodi offer catalog updates.
3. Open **Add-ons → Program add-ons → Video Copy Finder**. Start with **Scan Kodi library** for indexed movies or **Scan selected folders** for one or two folders you know well.

If Video Copy Finder isn't listed yet, use the standalone GitHub ZIP below.

### Alternative: install the ZIP from GitHub

1. [Download the ZIP from main](https://github.com/kcook98765/video-copy-finder/archive/refs/heads/main.zip), or choose **Code → Download ZIP**. Leave the ZIP intact.
2. In Kodi, choose **Add-ons → Install from zip file** and select the saved ZIP. If Kodi asks to enable **Unknown sources**, do so only if you trust the download.
3. Open **Add-ons → Program add-ons → Video Copy Finder**.

The main ZIP installs the current development branch, not a subscription to updates. For a fixed version, use the named install ZIP under [GitHub Releases](https://github.com/kcook98765/video-copy-finder/releases) when available.

## Start here

1. Choose **Scan Kodi library** to check all movies indexed in this Kodi profile. For a byte comparison, choose **Scan selected folders**, open a folder, choose **Use this folder**, then start the scan. Add another folder on the same screen if you want to compare across sources.
2. Open a match with **OK** to see its files. Highlight a file and press **OK** to review it. Press **OK** again to see nearby subtitles, artwork, other videos and subfolders.
3. Use **Right** for options. **Mark / unmark** adds or removes the highlighted file from the **Shortlist**. **Choose a copy to keep** records a reference for this review. It makes no change to either file. **Back** returns to the previous list and selection.

The right pane follows the highlighted file and shows its folder, scan size and any video details Kodi supplied. **Compare** shows two entries side by side. A Kodi entry with a missing or unusable path stays visible as library evidence, including its last known path when available. It does not become a verified duplicate or gain file actions. Compare can show each entry’s own local Kodi poster, or one unambiguous file-specific local poster in a folder scan. It does not fetch remote artwork. **In Extras** marks a file under a folder named Extras; it is context, not a recommendation to remove it. For Kodi library matches, each entry shows its watched status when Kodi supplies it; folder-only scans do not infer it. In larger groups you choose the second entry. **Full path** opens the complete displayed path when a long folder name is shortened in the pane.

**Filter** narrows the displayed results without rescanning. Open **Reports** for a shareable summary with paths removed, or a private JSON report with filenames and paths. Keep the private report for your own use.

Use **Tools → Folder Health** to browse artwork and see how many folders were checked, what was found, and whether the scan hit a limit. **Size filter…** and **Show all sizes** update the current report without rescanning. The highlighted row can preview a checked local JPEG or PNG on POSIX systems such as Linux. Windows and network folders show file details without artwork thumbnails. Open **View folder report** for sizes, scan limits and warnings. Folder totals include checked subfolders; do not add overlapping rows. Optional filename hints flag unmatched or uncertain sidecars.

From a file review, open **File actions · Dry Run** and choose **Delete (Dry Run)** or **Move (Dry Run)**. Review the selected file, checks and any reasons the plan is blocked. **Confirm Dry Run** closes the review with **No files changed**. Add-on Settings offers **Dry Run** as the only choice for each mode.

Move shows a proposed holding destination and conflicts where they can be checked. Choose **Holding folders for Move (Dry Run)** inside the move preview to pair a media source with an existing preview destination or forget a pairing. Mappings last for the current session only. **Folder Health** is separate: it reports artwork and folder sizes, not move destinations. A name missing from a listing does not establish that a destination is safe. Optional **Developer details** shows inert proposed Kodi Python for verified local POSIX cases. The example stays on screen and is excluded from both reports.

## What the scans look like

These historical screenshots use fictional data in Kodi 21.3 Omega. Labels and shortcuts have changed since they were taken.

![Dark Scan Kodi library results filtered to one group, showing the paths from both sources](docs/screenshots/filtered-results-017.png)

![Version 0.1.7 move simulation reviewing one marked entry with Confirm disabled](docs/screenshots/move-simulation-017.png)



![Review the selected folders with Start read-only scan already focused](docs/screenshots/selected-folders-017.png)

**Library scan:** The example shows shared movie-ID groups. Those results do not prove the files are identical.

![Library scan overview in dark mode with the first nonempty category selected](docs/screenshots/library-results-017.png)

**Scan selected folders:** Two copies of *Night at the Dunes* on different paths match byte for byte. The older AVI and newer MKV of *The Long Road* are only a filename hint. Open a match to see why it was reported.

![Full-screen results showing separate verified and possible matches, warning details, and redacted and private export buttons](docs/screenshots/folder-results-017.png)

![Verified identical bytes report with the shared SHA-256 hash and the two synthetic paths](resources/screenshots/exact-match.png)

![Possible filename match showing an AVI and an MKV, explicitly not a byte match](resources/screenshots/possible-match.png)

## Preview limits

- To leave bonus clips out of a folder scan, turn on **Settings → Scan options → Skip Extras subfolders**. It skips subfolders named `extras` (case-insensitive) and reports how many it skipped. It is off by default, and you can still scan an Extras folder by selecting it directly. This does not change Kodi library scans or any files.
- Scan Kodi library uses rows returned by Kodi for indexed movies. It is not a complete inventory of hidden alternate editions or extras. Scan selected folders reads only selected folders and recognizes common video file extensions and whole `.iso` disc-image files. It can verify two identical ISO images, but it does not mount them, index their contents, or compare an embedded title to a standalone video.
- Scan selected folders reports complete, partial, or cancelled results. Open **Scan details and warnings** to see which folder was skipped. An empty network directory may be reported as unavailable because the filesystem API cannot always distinguish the two. Local symbolic links are skipped. The scan is bounded to 100,000 queued entries and 40 levels of subfolders.
- Hashes establish the bytes read, not storage consumption, file ownership, or whether titles are safe to remove. No automatic scanning or background service is installed. Report export is optional and only writes a new local report after you approve it.
- POSIX folder checks use descriptor-relative, no-follow traversal. Windows accepts ordinary absolute drive and UNC paths with checked component spelling and stable volume and file IDs from Win32 attribute-only handles. It checks attributes before and after listing and stops at junctions, reparse points, offline or opaque entries, and detected changes. Windows uses path-based checks, so a path can still change between checks. Windows holding previews show observed conflicts and keep absent destinations unverified because aliases can disguise overlap. Windows Folder health reports sizes and omits sidecar hints because file read permissions are unverified.
- Kodi VFS can filter hidden entries and returns an entire network listing in one call. The add-on bounds how many entries it processes, treats an empty SMB/NFS response as unverified and marks filtered listings partial. A share may hide entries based on permissions.
- The [qualification record](docs/preview-validation.md) separates native Kodi tests, local filesystem fixtures and mocked SMB/NFS coverage.

See [real-library test scenarios](docs/real-library-cases.md) for cross-folder copies, older transfers, distinct artwork, and known limits.

## Export a redacted test report

Open **Reports** and choose **Shareable report (no paths)** for a summary. From a highlighted match, the same menu offers **Shareable report for this match**. Read the preview, confirm saving, then choose a writable local folder, USB drive, or mounted filesystem path. The add-on creates a new .txt file and never replaces an existing file. Direct Kodi SMB/NFS export paths are not supported; save locally and copy the file with Kodi's File Manager if needed.

The text contains scan counts, known warning categories, source types, and optionally the selected group's match reason and count. A NAS mounted by the OS may be reported as Local. It does not contain media filenames, titles, paths, hostnames, account details, IDs, hashes, or raw logs. Nothing is uploaded. Share the file manually if it helps, and add anonymized examples to the issue if needed.

![Redacted report preview with counts, the match reason, and anonymous File 1 and File 2 labels](resources/screenshots/redacted-report.png)

## License

The original add-on code is licensed under GPL-2.0-or-later. See [LICENSE.txt](LICENSE.txt) and [COPYRIGHT.txt](COPYRIGHT.txt).
