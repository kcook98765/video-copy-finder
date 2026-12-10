# Video Copy Finder

A read-only Kodi Program add-on for reviewing possible duplicate videos on local disks and NAS shares. The first target is Kodi 21 Omega, starting with movies.

This preview only scans and reports. It does not delete, rename, move, or modify media files, folders, or Kodi library entries. No cloud service or AI is required to run it.

See the [first-release scope](docs/read-only-scope.md) and [development issues](https://github.com/kcook98765/video-copy-finder/issues). For a test ZIP and current limits, see the [tester guide](docs/testing.md).

## How the report matches videos

Quick Scan reports metadata-based candidates. Full Scan checks actual file bytes for exact copies and shows a separate filename-only report for possible matches.

| Result | How it is found | What it means |
| --- | --- | --- |
| **Same library path** | Two Kodi library rows reference the exact same path. | This can be a duplicate library entry, but is not evidence of two stored files. Different-looking paths may still point to the same underlying file. Display paths hide URL credentials; matching still uses the underlying path value. |
| **Same movie ID** | Entries on different paths share a typed IMDb or TMDb ID and have no conflicting known IDs in the group. | Kodi identifies them as the same title; they may be different encodes, languages, cuts, or editions. |
| **Title and year hint** | Entries on different paths share a title after case and whitespace normalization and the same known year, without conflicting known IDs. | A lead to review, not proof. Similar titles, missing years, and conflicting IDs are not enough to confirm a match. |
| **Verified identical bytes** | In Full Scan, files with matching sizes have all their bytes read and produce the same SHA-256 hash. | The files match byte for byte. This does not imply their folders, external subtitles, or artwork match, or that removing one path would free space. |
| **Possible filename match** | Full Scan compares normalized filenames, ignoring the extension and a limited set of trailing format and transfer tags. A trailing year can strengthen a hint. Conflicting years, common episode and disc-part patterns, and generic names are screened out. | This is a filename hint, not a content comparison. A missing year weakens it. Different names or an unrecognized trailing tag can still hide a true duplicate. |

**Quick Scan** looks at movies indexed by Kodi. **Full Scan** inspects local or NAS folders you select, including video files Kodi hasn't indexed. It only hashes viable candidates. Inaccessible sources, files that change during verification, and cancelled scans are reported separately. An incomplete scan is not evidence that a source has no duplicates.

No scan changes your media, folders, or Kodi library. Delete, rename, and move are out of scope for this release.

## Install on Kodi 21 Omega

### Preferred: kcook-lab-repo

1. Follow the [kcook-lab-repo setup instructions](https://kcook98765.github.io/kcook-lab-repo/) to add the repository in Kodi.
2. Once Video Copy Finder is listed, choose **Add-ons → Install from repository → kcook-lab-repo → Program add-ons → Video Copy Finder → Install**. Installing from the repository lets Kodi offer catalog updates.
3. Open **Add-ons → Program add-ons → Video Copy Finder**. Start with **Quick Scan** for indexed movies or **Full Scan** for one or two folders you know well.

If Video Copy Finder isn't listed yet, use the standalone GitHub ZIP below.

### Alternative: install the ZIP from GitHub

1. [Download the ZIP from main](https://github.com/kcook98765/video-copy-finder/archive/refs/heads/main.zip), or choose **Code → Download ZIP**. Leave the ZIP intact.
2. In Kodi, choose **Add-ons → Install from zip file** and select the saved ZIP. If Kodi asks to enable **Unknown sources**, do so only if you trust the download.
3. Open **Add-ons → Program add-ons → Video Copy Finder**.

The main ZIP installs the current development branch, not a subscription to updates. For a fixed version, use the named install ZIP under [GitHub Releases](https://github.com/kcook98765/video-copy-finder/releases) when available.

## Select folders and review results

For **Full Scan**, choose **Browse Kodi video sources** or **Browse drives and network locations**. Pick a starting location, then open subfolders in the add-on's folder list. Choose **Scan this folder** only when the displayed path is the one you want. You can add another folder before confirming. To compare two copies filed under different genres without scanning the whole drive, add those two genre folders.

In results, use **Up/Down** to move between groups, **OK** to open a group, **Right** to reach the report buttons, and **Left** to return to the list. **Back** returns to the previous level without rescanning. Large groups-of-results lists are paged; exports include all matches, not just the current page.

- **Export private report with paths** saves the current scan's match groups and paths as a local JSON file. It also records available sizes, the scan status, and reported warnings. URL credentials and query strings are removed, but real filenames and NAS names may remain. Keep this file private.
- **Export redacted test report** is the previewable text summary for sharing. Neither export uploads anything or modifies your library.

## What the scans look like

These screenshots use fictional data in Kodi 21.3 Omega. The full-scan overview shows the new 0.1.3 results browser; the other screenshots show the scan chooser and detailed reports. There is no separate settings page: choose the scan mode when you launch the add-on. For Full Scan, pick one or more folders and confirm before file hashing starts.

![Video Copy Finder menu offering Quick Scan and Full Scan](docs/screenshots/scan-choices.png)

**Quick Scan:** Kodi reports one group with a shared movie ID and one title-and-year hint. Neither result proves the files are identical.

![Quick Scan results for five movies, with one shared movie-ID group and one title-and-year group](resources/screenshots/quick-scan.png)

**Full Scan:** Two copies of *Harbor Signal* on different paths match byte for byte. The older AVI and newer MKV of *The Long Road* are only a filename hint. Open a match to see why it was reported.

![Full-screen results showing separate verified and possible matches, warning details, and redacted and private export buttons](docs/screenshots/full-scan-013.png)

![Verified identical bytes report with the shared SHA-256 hash and the two synthetic paths](resources/screenshots/exact-match.png)

![Possible filename match showing an AVI and an MKV, explicitly not a byte match](resources/screenshots/possible-match.png)

## Preview limits

- Quick Scan uses rows returned by Kodi for indexed movies. It is not a complete inventory of hidden alternate editions or extras. Full Scan reads only selected folders and recognizes common video file extensions and whole `.iso` disc-image files. It can verify two identical ISO images, but it does not mount them, index their contents, or compare an embedded title to a standalone video.
- Full Scan reports complete, partial, or cancelled results. Open **Scan overview and warnings** to see which folder was skipped. An empty network directory may be reported as unavailable because the filesystem API cannot always distinguish the two. Local symbolic links are skipped. The scan is bounded to 100,000 queued entries and 40 levels of subfolders.
- Hashes establish the bytes read, not storage consumption, file ownership, or whether titles are safe to remove. No automatic scanning or background service is installed. Report export is optional and only writes a new local report after you approve it.
- Local folders and the Omega UI are the first qualification targets. SMB behavior is covered by an adapter test; real SMB/NFS shares and Shield are not yet qualified. A community smoke test ran 0.1.2 on Windows 10 with Kodi 22; that does not qualify the new 0.1.3 folder picker or navigation on Windows/Piers.

See [real-library test scenarios](docs/real-library-cases.md) for cross-folder copies, older transfers, distinct artwork, and known limits.

## Export a redacted test report

Choose **Export redacted test report** from the scan results for a summary, or open a group and choose **Export redacted report for this match**. Read the preview, confirm saving, then choose a writable local folder, USB drive, or mounted filesystem path. The add-on creates a new .txt file and never replaces an existing file. Direct Kodi SMB/NFS export paths are not supported; save locally and copy the file with Kodi's File Manager if needed.

The text contains scan counts, known warning categories, source types, and optionally the selected group's match reason and count. A NAS mounted by the OS may be reported as Local. It does not contain media filenames, titles, paths, hostnames, account details, IDs, hashes, or raw logs. Nothing is uploaded. Share the file manually if it helps, and add anonymized examples to the issue if needed.

![Redacted report preview with counts, the match reason, and anonymous File 1 and File 2 labels](resources/screenshots/redacted-report.png)

## License

The original add-on code is licensed under GPL-2.0-or-later. See [LICENSE.txt](LICENSE.txt) and [COPYRIGHT.txt](COPYRIGHT.txt).
