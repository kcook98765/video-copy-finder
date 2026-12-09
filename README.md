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

## Try the preview on Kodi 21 Omega

1. Build with `python3 scripts/build_zip.py`, or use the test ZIP if supplied. Install it from Kodi’s **Install from zip file** screen.
2. Open **Program add-ons → Video Copy Finder**. Choose **Quick Scan** for your indexed movie library. Choose a match category and a group to compare titles, paths, resolution, runtime, and watched status when Kodi provides them.
3. For **Full Scan**, choose one or more folders, then review and confirm the selected paths. The add-on enumerates those folders, groups accessible video files by size, and reads the whole file only for equal-size candidates. Open a group to view verified paths and the SHA-256, choose **Possible matches** to review filename-only clues, or open the overview to see any warnings.

## Preview limits

- Quick Scan uses rows returned by Kodi for indexed movies. It is not a complete inventory of hidden alternate editions or extras. Full Scan reads only selected folders and recognizes common video file extensions.
- Full Scan reports complete, partial, or cancelled results. An empty network directory may be reported as unavailable because the filesystem API cannot always distinguish the two. Local symbolic links are skipped. The scan is bounded to 100,000 queued entries and 40 levels of subfolders.
- Hashes establish the bytes read, not storage consumption, file ownership, or whether titles are safe to remove. No automatic scanning or background service is installed. Report export is optional and only writes a new text file after you approve it.
- Local folders and the Omega UI are the first qualification targets. SMB behavior is covered by an adapter test; real SMB/NFS shares, Windows and Shield are not yet qualified.

See [real-library test scenarios](docs/real-library-cases.md) for cross-folder copies, older transfers, distinct artwork, and known limits.

## Export a redacted test report

Choose **Export redacted test report** from the scan results for a summary, or open a group and choose **Export redacted report for this match**. Read the preview, confirm saving, then choose a writable local folder, USB drive, or mounted filesystem path. The add-on creates a new .txt file and never replaces an existing file. Direct Kodi SMB/NFS export paths are not supported; save locally and copy the file with Kodi's File Manager if needed.

The text contains scan counts, known warning categories, source types, and optionally the selected group's match reason and count. A NAS mounted by the OS may be reported as Local. It does not contain media filenames, titles, paths, hostnames, account details, IDs, hashes, or raw logs. Nothing is uploaded. Share the file manually if it helps, and add anonymized examples to the issue if needed.
