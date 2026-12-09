# Video Copy Finder

A planned read-only Kodi Program add-on for reviewing possible duplicate videos on local disks and NAS shares. The first target is Kodi 21 Omega, starting with movies.

Version 1 will only scan and report. It will not delete, rename, move, or modify media files, folders, or Kodi library entries. No cloud service or AI is required to run it.

See the [first-release scope](docs/read-only-scope.md) and [development issues](https://github.com/kcook98765/video-copy-finder/issues). No installable add-on is available yet.

## How the report will match videos

These are the planned report labels. This draft describes the first release; it does not imply that a scan mode is available yet.

| Result | How it is found | What it means |
| --- | --- | --- |
| **Same library path** | Two Kodi library rows reference the exact same path. | This can be a duplicate library entry, but is not evidence of two stored files. Different-looking paths may still point to the same underlying file. |
| **Same movie ID** | Entries on different paths share a typed IMDb or TMDb ID and have no conflicting known IDs in the group. | Kodi identifies them as the same title; they may be different encodes, languages, cuts, or editions. |
| **Title and year hint** | Entries on different paths share a title after case and whitespace normalization and the same known year, without conflicting known IDs. | A lead to review, not proof. Similar titles, missing years, and conflicting IDs are not enough to confirm a match. |
| **Verified identical bytes** | In Full Scan, files with matching sizes have all their bytes read and produce the same SHA-256 hash. | The files match byte for byte. This does not imply their folders, external subtitles, or artwork match, or that removing one path would free space. |

**Quick Scan** looks at movies indexed by Kodi. **Full Scan** is meant to inspect local or NAS folders you select, including video files Kodi hasn't indexed. It only hashes viable candidates. Inaccessible sources, files that change during verification, and cancelled scans are reported separately. An incomplete scan is not evidence that a source has no duplicates.

No scan changes your media, folders, or Kodi library. Delete, rename, and move are out of scope for this release.
