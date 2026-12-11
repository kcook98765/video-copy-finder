# 0.1.0 preview qualification

Candidate ZIP SHA-256: `d78694fcea818459865d6767acb13c1b514ef9268b02940abac822d5e121ee07`.

- 22 automated tests passed, including 10,000 synthetic metadata rows, local exact-copy detection, same-size nonduplicates, changed files, cancellation, path redaction, and a mocked SMB adapter.
- Disposable native Kodi 21.3 Omega: exact ZIP extracted into a fresh profile; add-on launched and Scan Kodi Movie Library returned the correct empty-library result. Scan Selected Folders selected the synthetic folder through Kodi's UI, hashed three equal-size video fixtures, and showed one matching pair. The equal-size nonmatch was excluded. All fixture names, modification times and hashes were unchanged.
- Test gaps: fresh installation through the Kodi Install from ZIP dialog, populated native library scan in native Kodi, actual SMB/NFS, Windows and Shield. No production media was accessed.

# 0.1.1 preview qualification

Candidate ZIP SHA-256: `4f8587e258abb3c6133f7e6f9bc8af9d8b28ee2b094b2de99537a462173ba801`.

- 32 automated tests passed. Filename cases cover old/new transfers, inconsistent years, missing years, sequels, episodes, known versus unknown technical tags, exact-only duplicate suppression, and alternate cuts.
- Disposable native Omega 21.3 launched the exact ZIP extracted to a fresh test profile. The empty-library Scan Kodi Movie Library completed. Scan Selected Folders found one exact-byte pair, excluded an unrelated file of the same size, and showed an AVI/MKV pair separately as a filename-only possibility. All five synthetic files retained their hashes and modification times.
- Not yet verified: Kodi's actual **Install from zip file** dialog, populated native library scan, live SMB/NFS, Windows, and Shield. No production media was accessed.

# 0.1.2 preview qualification

- 38 automated tests passed. Export tests cover credential/path/title/hash exclusion, selected versus summary content, exclusive creation, existing symlinks, and unsupported destinations.
- MS-A2 disposable Kodi 21.3: cancelling the Scan Kodi Movie Library summary export wrote nothing. Saving a selected filename hint produced one report whose text matched the redacted preview; media hashes and timestamps were unchanged.
- Claw disposable Kodi 21.3: with a fresh profile and no preinstalled add-on, **Install from zip file** accepted GitHub's actual main archive. Kodi installed it under the canonical add-on ID, reported version 0.1.2, and all 10 installed runtime files matched the archive. This verifies the manual main ZIP installation path.
- Claw disposable Kodi 21.3 also indexed five fictional movies from local NFO files. The add-on reported one shared movie-ID group and one title/year hint in Scan Kodi Movie Library, then one verified byte-copy group and one filename-only hint in Scan Selected Folders. The redacted preview showed anonymous file labels and no paths or titles. Media and NFO hashes/timestamps and the Kodi movie rows were unchanged after the scans. The README and add-on assets use native captures from this run.
- Live NAS scan and other device qualification are still pending. Export destinations must be local, USB, or mounted filesystems; direct Kodi SMB/NFS paths are not export targets.

## 0.1.7 navigation candidate

- 61 automated tests passed. The exact private ZIP passed in disposable Kodi 21.3 Omega using synthetic data.
- The scan chooser remembers the last mode. The folder setup highlights **Start read-only scan** immediately after adding a folder. The synthetic scan included only the two selected folders, with a sibling folder excluded.
- The library overview selected the first nonempty category. From the list, Right and OK opened the filter; a 353-group fixture narrowed to one group. The group and overview shortcut opened **Review shortlist** and the next shortcut opened **Preview an action**.
- Both simulation previews remained disabled for confirmation. Both export types still worked, and no synthetic media changed. Windows/Kodi 22 and live SMB/NFS were not retested.

- [Captioned 0.1.7 walkthrough](https://youtu.be/MZbU5WX9avg): Kodi 21.3 with eight fictional library entries, both scan modes, and the disabled simulation confirmation. The folder scan included nine synthetic files across two selected folders; media was unchanged.

## 0.1.8 read-only draft

Draft ZIP SHA-256 is `c4bb2739291e8bf958f0ba1501881eebbcecdc9c1d7168a436ee73b1d4e1099a`. The local build reproduced the identical ZIP and verified the add-on and skin XML, localization IDs, runtime dependencies and archived file contents.

- All 75 automated tests passed. Coverage includes both scan modes and both exports, selecting exactly one candidate from a group or shortlist, explicit reference selection, disabled confirmation, folder limits, artwork sizes, conservative sidecar hints, cancellation, and holding conflicts, overlap and unknown states.
- Temporary local filesystem fixtures exercised real metadata, no-follow traversal and empty directories. Mocked Kodi dialogs and SMB/NFS adapters exercised UI dispatch, credential redaction, filtered and ambiguous listings, target conflicts, and empty or disconnected network responses.
- The prior Omega result above applies to 0.1.7. For 0.1.8, the available Omega binary failed to load its runtime libraries and the local container cache was inaccessible. A Piers runtime was unavailable. Follow the disposable Omega/Piers plan in the [tester guide](testing.md) to complete native qualification. Real SMB/NFS remains unverified.

## 0.1.9 Windows inspection draft

Draft ZIP SHA-256 is `59b1a0b90d39d41f5a80ceecf5975f84e464246d36d749a606bcfa871b4285c5`. The existing 0.1.8 ZIP retains its original digest.

- All 87 tests passed from the source and extracted ZIP. XML, localization, archive contents and reproducibility checks passed.
- Twelve Windows-specific tests used mocked `lstat` and `scandir` metadata on Linux. They cover drive and UNC folders, unreadable and disconnected locations, reparse points and placeholders, zero or unstable IDs, races before recursion, bounds, spelling and case collisions, cancellation, and holding conflicts and unknown results.
- Native Windows and the 0.1.9 Kodi GUI remain unqualified. A separate Piers RC2 preflight recognized the exact 0.1.8 extraction during native startup and stopped before the GUI. Use the [Windows drive and UNC checks](testing.md#windows-drive-and-unc-checks) with a disposable Windows Kodi profile.

## 0.1.10 Windows Omega compatibility draft

Draft ZIP SHA-256 is `c5a5c3a0f416c9cc55f54dcaf500c41a47a2c99292ed5f27c85c97be8eae208e`. The coordinator's disposable Windows Omega run loaded the exact 0.1.9 extraction and reported a parser failure on Python 3.8.15. A disposable parser edit restored navigation, and the folder and holding checks then stopped on Windows identity. The reported `lstat` results gave the synthetic media directory and a video the same device and inode pair. This makes those results unsuitable for identity checks. The underlying filesystem or provider cause was unverified.

- CPython 3.8 constructs Windows `st_ino` from the older 64-bit file index. The 0.1.10 draft obtains full 128-bit file IDs and volume serials with `GetFileInformationByHandleEx(FileIdInfo)`. It opens existing metadata handles with reparse traversal disabled at the final component, reads attributes and timestamps from the same handle, and keeps the existing ancestry rechecks. Unsupported or inconsistent identity still stops the preview. [CPython 3.8.15 Windows stat conversion](https://raw.githubusercontent.com/python/cpython/v3.8.15/Python/fileutils.c) · [Microsoft file ID reference](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/ns-fileapi-by_handle_file_information)
- All 95 automated tests passed on Linux from the source and the extracted ZIP, with the extracted suite run under `python -O`. The package also passed Python 3.8 grammar, XML, localization and reproducibility checks. Win32 metadata handle tests used mocks. The 0.1.10 Windows GUI, installation and runtime remain unqualified.

## 0.1.11 Windows zero-size listing draft

Draft ZIP SHA-256 is `7eeac225e87b4a5958846ff8236473aea1005df9189e29eaed0980c658334fbb`.

- The coordinator ran the exact 0.1.10 ZIP on disposable Windows Kodi 21.3 and Python 3.8.15. Full Win32 handle identity worked. Kodi listed the synthetic `Beacon.mp4` at zero bytes while the handle reported 34 bytes with matching modification time and attributes. A disposable-only probe that accepted this discrepancy passed inventory, Folder health rankings, the unmapped holding preview and the mapped conflict preview. The fixture digest stayed unchanged.
- The 0.1.11 draft reopens the metadata handle when a regular file is listed at zero bytes, including a genuinely empty file. It uses the handle size only if both full metadata stamps match. A nonzero listing size must still agree with the handle size.
- All 98 tests passed on Linux from the source and from the exact extracted draft, with both suites also run under `python -O`. Python 3.8 grammar, XML and reproducible ZIP validation passed. Exact 0.1.11 native Windows testing remains pending.

## 0.1.12 simpler navigation draft

Draft ZIP SHA-256 is `8b77eb49294e1e221ba476958647541858f2b28bb35c34f2327e2dbcf6b5137f`. The 0.1.11 ZIP, Windows metadata modules, scan and export backends are unchanged. The earlier exact 0.1.11 passed Windows filesystem and disposable Piers RC2 GUI checks.

- All 103 tests passed from source and the exact extracted draft, both normally and under `python -O`. The two builds matched byte-for-byte. XML, localization, Python 3.8 grammar and archive checks passed.
- From a highlighted file in a match, the shortest route to its review goes from four presses to one. Nearby files go from six presses to two. Both routes omit the formerly required reference picker. Marking a file uses an explicit secondary action.
- The sandbox denied the isolated Xvfb display socket. Native GUI testing of the exact 0.1.12 ZIP is pending. The coordinator replay uses a fresh copy of the synthetic Piers fixture and the exact candidate ZIP.

## 0.1.13 focused details and comparison draft

Draft ZIP SHA-256 is `2124182740e1575fbf53421a8a6cced6332c7bf092f2e9615431fd98dd249356`. The exact 0.1.12 ZIP and its receipts are preserved.

- All 109 source and extracted-package tests passed, normally and with `python -O`. Tests cover focused-row binding, direction and Back routing, direct two-entry comparison, explicit selection in larger groups, missing metadata, full long paths, and the stacked fallback. Geometry checks at 720p confirm aligned rows within the frame. Native rendering and readability still need replay.
- The draft ZIP rebuilt byte for byte. Scan, report, review and Windows filesystem safety modules match 0.1.12. The native Piers attempt stopped before Kodi started because the sandbox blocked Xvfb's private display socket.

## 0.1.14 single-file dry-run draft

Draft ZIP SHA-256 is `b764cd1923d0b65e55d9a189a38e99370a2b6860e97697f72eca754cd04f51f3`. Two builds matched byte for byte. The 0.1.13 ZIP and its receipts are preserved.

- All 121 tests passed from source and the exact extracted ZIP, both normally and under `python -O`. Python 3.8 grammar, XML and settings labels passed. The archive’s holding and Windows inspection, panes, Compare and export modules match 0.1.13.
- A mocked Kodi add-on session exercised both simulations with a corrupt mode value and verified that no VFS writer was called. Local synthetic filesystem tests covered verified and blocked plans, cancellation, identity changes, aliases, holding conflicts, and exact escaping. Mocked Windows and NAS checks stayed unverified where identity or destination evidence was insufficient. The synthetic files and holding tree retained their digests and metadata.
- Kodi did not start in the isolated Piers attempt. The managed sandbox denied the private Xvfb socket, and managed approval rejected the isolated retry. Native menus, settings and both confirmation dialogs still need the disposable replay. The companion handoff includes simulated plain-text receipts and separates automated coverage from native checks.
