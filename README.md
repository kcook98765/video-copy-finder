# Video Copy Finder

A read-only Kodi Program add-on for reviewing possible duplicate videos on local disks and NAS shares. The first target is Kodi 21 Omega, starting with movies.

This preview only scans and reports. It does not delete, rename, move, or modify media files, folders, or Kodi library entries. No cloud service or AI is required to run it.

See the [first-release scope](docs/read-only-scope.md) and [development issues](https://github.com/kcook98765/video-copy-finder/issues). For a test ZIP and current limits, see the [tester guide](docs/testing.md).

## Watch the 0.1.7 walkthrough

[![Play the Video Copy Finder 0.1.7 walkthrough on YouTube](docs/screenshots/scan-choices-017.png)](https://youtu.be/MZbU5WX9avg)

[Watch on YouTube (1:17, captioned)](https://youtu.be/MZbU5WX9avg). The demo uses a fictional library on Kodi 21.3. It shows the two scan modes, filtering and comparing matches, and rehearsing a move with **Confirm** disabled.

- [0:16 — Filter the library results](https://youtu.be/MZbU5WX9avg?t=16)
- [0:33 — Review the shortlist and preview a move](https://youtu.be/MZbU5WX9avg?t=33)
- [0:47 — Choose which folders to scan](https://youtu.be/MZbU5WX9avg?t=47)

## How the report matches videos

Scan Kodi Movie Library reports metadata-based candidates. Scan Selected Folders checks actual file bytes for exact copies and shows a separate filename-only report for possible matches.

| Result | How it is found | What it means |
| --- | --- | --- |
| **Same library path** | Two Kodi library rows reference the exact same path. | This can be a duplicate library entry, but is not evidence of two stored files. Different-looking paths may still point to the same underlying file. Display paths hide URL credentials; matching still uses the underlying path value. |
| **Same movie ID** | Entries on different paths share a typed IMDb or TMDb ID and have no conflicting known IDs in the group. | Kodi identifies them as the same title; they may be different encodes, languages, cuts, or editions. |
| **Title and year hint** | Entries on different paths share a title after case and whitespace normalization and the same known year, without conflicting known IDs. | A lead to review, not proof. Similar titles, missing years, and conflicting IDs are not enough to confirm a match. |
| **Verified identical bytes** | In the folder scan, files with matching sizes have all their bytes read and produce the same SHA-256 hash. | The files match byte for byte. This does not imply their folders, external subtitles, or artwork match, or that removing one path would free space. |
| **Possible filename match** | Scan Selected Folders compares normalized filenames, ignoring the extension and a limited set of trailing format and transfer tags. A trailing year can strengthen a hint. Conflicting years, common episode and disc-part patterns, and generic names are screened out. | This is a filename hint, not a content comparison. A missing year weakens it. Different names or an unrecognized trailing tag can still hide a true duplicate. |

**Scan Kodi Movie Library** looks at all movies indexed in the active Kodi profile across all sources, regardless of what you were browsing. It does not read file contents. **Scan Selected Folders** inspects local or NAS folders you select, including video files Kodi hasn't indexed. It only hashes viable candidates. Inaccessible sources, files that change during verification, and cancelled scans are reported separately. An incomplete scan is not evidence that a source has no duplicates.

No scan changes your media, folders, or Kodi library. Delete, rename, and move are out of scope for this release.

## Install on Kodi 21 Omega

### Preferred: kcook-lab-repo

1. Follow the [kcook-lab-repo setup instructions](https://kcook98765.github.io/kcook-lab-repo/) to add the repository in Kodi.
2. Once Video Copy Finder is listed, choose **Add-ons → Install from repository → kcook-lab-repo → Program add-ons → Video Copy Finder → Install**. Installing from the repository lets Kodi offer catalog updates.
3. Open **Add-ons → Program add-ons → Video Copy Finder**. Start with **Scan Kodi Movie Library** for indexed movies or **Scan Selected Folders** for one or two folders you know well.

If Video Copy Finder isn't listed yet, use the standalone GitHub ZIP below.

### Alternative: install the ZIP from GitHub

1. [Download the ZIP from main](https://github.com/kcook98765/video-copy-finder/archive/refs/heads/main.zip), or choose **Code → Download ZIP**. Leave the ZIP intact.
2. In Kodi, choose **Add-ons → Install from zip file** and select the saved ZIP. If Kodi asks to enable **Unknown sources**, do so only if you trust the download.
3. Open **Add-ons → Program add-ons → Video Copy Finder**.

The main ZIP installs the current development branch, not a subscription to updates. For a fixed version, use the named install ZIP under [GitHub Releases](https://github.com/kcook98765/video-copy-finder/releases) when available.

## Select folders and review results

To scan selected folders, start with **Add folder to this scan**, then choose Kodi video sources or drives and network locations. Open the desired subfolder and choose **Scan this folder**. Repeat as needed, or select a listed folder to remove it from this scan without changing files on disk. **Start read-only scan** checks only the listed folders and their subfolders. It is preselected after you add a folder; press Up if you want to add another first. To compare copies filed under different genres, add both genre folders.

Results use a dark palette. Highlight a match to preview paths; press **OK** to browse the individual entries, or choose **View full comparison** for one plain-text view. In the library scan, groups are sorted by title. Press **Right**, then **OK**, on a group list to open **Filter by title, year or resolution** to narrow the category without rescanning. Resolution filters use known dimensions and keep all entries in matching groups. In the folder scan, filter by filename or path. Filtering does not change the exports from the scan or the categories' match definitions. Shared movie IDs identify the same title, not identical file bytes. Compare the resolution, codec, runtime, and watched status that Kodi has indexed for each copy; missing values show as Unknown. Scan Kodi Movie Library does not open files for size or quality checks. Scan Selected Folders shows file sizes, but does not inspect video streams or choose a preferred copy.

**Single-item cleanup preview.** Highlight a file or Kodi row inside a match group or in **Review shortlist**, then choose **Preview selected entry**. Choose a retained-copy reference from the same group or continue without one. The preview identifies the scan evidence as verified bytes, a provider ID, a title/year or filename hint, or multiple Kodi rows pointing to one path. **Inspect containing folder** checks up to 256 immediate entries for subtitles, NFO files, artwork, extras, other videos and subdirectories. A failed, changed or truncated check stops the preview and labels any observations as incomplete. **Confirm (disabled in preview)** stays disabled.

**Review-only shortlist.** Press **OK** on an entry to mark or unmark it. Marks survive paging, filtering and group changes for the current scan. In results, use **Right** to reach the actions, **Up/Down** to select an action, and **Left** to return to the list. From the group, choose **Review shortlist** or move to **Preview selected entry**. From a nonempty shortlist, **Right** goes to **Preview selected entry**. **Back** returns to the previous level without rescanning. The shortlist and previews stay in the add-on.

**Folder health.** Launch this separately from the add-on menu and choose a folder. The cancellable scan ranks artwork files and folders by logical size and reports partial coverage. On a complete local scan, you can request possible orphan sidecars and a separate uncertain list based on names. Generic or shared art and subtitles, unindexed media and unknown files limit what those hints can establish. The scan reads metadata and filenames only. NFO contents and external URLs are outside its scope.

**Holding destinations.** From the add-on menu, choose **Configure holding folders** and pair a media source root with an existing holding folder. Mappings last for the current add-on session. In the single-item preview, choose **Preview holding destination** to check where the candidate’s source-relative path would land. The most specific matching source root wins. The preview checks known media-root overlap and reports occupied paths, absent names in observed listings, or unverified destinations. Mappings and proposed destinations stay out of both exports. Moving misplaced media into another active library is deferred.

- **Export private report with paths** saves the current scan's match groups and paths as a local JSON file. It also records available sizes, the scan status, and reported warnings. URL credentials and query strings are removed, but real filenames and NAS names may remain. Keep this file private.
- **Export redacted test report** is the previewable text summary for sharing. Neither export uploads anything or modifies your library.

## What the scans look like

These screenshots use fictional data in Kodi 21.3 Omega.

![Dark Scan Kodi Movie Library results filtered to one group, showing the paths from both sources](docs/screenshots/filtered-results-017.png)

![Version 0.1.7 move simulation reviewing one marked entry with Confirm disabled](docs/screenshots/move-simulation-017.png)

The selected-folder duplicate scan starts after you explicitly choose **Start read-only scan**.

![Review the selected folders with Start read-only scan already focused](docs/screenshots/selected-folders-017.png)

**Library scan:** The example shows shared movie-ID groups. Those results do not prove the files are identical.

![Library scan overview in dark mode with the first nonempty category selected](docs/screenshots/library-results-017.png)

**Scan Selected Folders:** Two copies of *Night at the Dunes* on different paths match byte for byte. The older AVI and newer MKV of *The Long Road* are only a filename hint. Open a match to see why it was reported.

![Full-screen results showing separate verified and possible matches, warning details, and redacted and private export buttons](docs/screenshots/folder-results-017.png)

![Verified identical bytes report with the shared SHA-256 hash and the two synthetic paths](resources/screenshots/exact-match.png)

![Possible filename match showing an AVI and an MKV, explicitly not a byte match](resources/screenshots/possible-match.png)

## Preview limits

- Scan Kodi Movie Library uses rows returned by Kodi for indexed movies. It is not a complete inventory of hidden alternate editions or extras. Scan Selected Folders reads only selected folders and recognizes common video file extensions and whole `.iso` disc-image files. It can verify two identical ISO images, but it does not mount them, index their contents, or compare an embedded title to a standalone video.
- Scan Selected Folders reports complete, partial, or cancelled results. Open **Scan overview and warnings** to see which folder was skipped. An empty network directory may be reported as unavailable because the filesystem API cannot always distinguish the two. Local symbolic links are skipped. The scan is bounded to 100,000 queued entries and 40 levels of subfolders.
- Hashes establish the bytes read, not storage consumption, file ownership, or whether titles are safe to remove. No automatic scanning or background service is installed. Report export is optional and only writes a new local report after you approve it.
- POSIX folder checks use descriptor-relative, no-follow traversal. Windows accepts ordinary absolute drive and UNC paths with checked component spelling and stable volume and file IDs from Win32 attribute-only handles. It checks attributes before and after listing and stops at junctions, reparse points, offline or opaque entries, and detected changes. Windows uses path-based checks, so a path can still change between checks. Windows holding previews show observed conflicts and keep absent destinations unverified because aliases can disguise overlap. Windows Folder health reports sizes and omits sidecar hints because file read permissions are unverified.
- Kodi VFS can filter hidden entries and returns an entire network listing in one call. The add-on bounds how many entries it processes, treats an empty SMB/NFS response as unverified and marks filtered listings partial. A share may hide entries based on permissions.
- The [qualification record](docs/preview-validation.md) separates native Kodi tests, local filesystem fixtures and mocked SMB/NFS coverage.

See [real-library test scenarios](docs/real-library-cases.md) for cross-folder copies, older transfers, distinct artwork, and known limits.

## Export a redacted test report

Choose **Export redacted test report** from the scan results for a summary, or highlight a group, press **Right** and choose **Export redacted report for this match**. Read the preview, confirm saving, then choose a writable local folder, USB drive, or mounted filesystem path. The add-on creates a new .txt file and never replaces an existing file. Direct Kodi SMB/NFS export paths are not supported; save locally and copy the file with Kodi's File Manager if needed.

The text contains scan counts, known warning categories, source types, and optionally the selected group's match reason and count. A NAS mounted by the OS may be reported as Local. It does not contain media filenames, titles, paths, hostnames, account details, IDs, hashes, or raw logs. Nothing is uploaded. Share the file manually if it helps, and add anonymized examples to the issue if needed.

![Redacted report preview with counts, the match reason, and anonymous File 1 and File 2 labels](resources/screenshots/redacted-report.png)

## License

The original add-on code is licensed under GPL-2.0-or-later. See [LICENSE.txt](LICENSE.txt) and [COPYRIGHT.txt](COPYRIGHT.txt).
