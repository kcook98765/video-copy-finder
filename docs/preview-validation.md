# 0.1.0 preview qualification

Candidate ZIP SHA-256: `d78694fcea818459865d6767acb13c1b514ef9268b02940abac822d5e121ee07`.

- 22 automated tests passed, including 10,000 synthetic metadata rows, local exact-copy detection, same-size nonduplicates, changed files, cancellation, path redaction, and a mocked SMB adapter.
- Disposable native Kodi 21.3 Omega: exact ZIP extracted into a fresh profile; add-on launched and Quick Scan returned the correct empty-library result. Full Scan selected the synthetic folder through Kodi's UI, hashed three equal-size video fixtures, and showed one matching pair. The equal-size nonmatch was excluded. All fixture names, modification times and hashes were unchanged.
- Test gaps: fresh installation through the Kodi Install from ZIP dialog, populated-library Quick Scan in native Kodi, actual SMB/NFS, Windows and Shield. No production media was accessed.

# 0.1.1 preview qualification

Candidate ZIP SHA-256: `4f8587e258abb3c6133f7e6f9bc8af9d8b28ee2b094b2de99537a462173ba801`.

- 32 automated tests passed. Filename cases cover old/new transfers, inconsistent years, missing years, sequels, episodes, known versus unknown technical tags, exact-only duplicate suppression, and alternate cuts.
- Disposable native Omega 21.3 launched the exact ZIP extracted to a fresh test profile. The empty-library Quick Scan completed. Full Scan found one exact-byte pair, excluded an unrelated file of the same size, and showed an AVI/MKV pair separately as a filename-only possibility. All five synthetic files retained their hashes and modification times.
- Not yet verified: Kodi's actual **Install from zip file** dialog, populated native Quick Scan, live SMB/NFS, Windows, and Shield. No production media was accessed.

# 0.1.2 preview qualification

- 38 automated tests passed. Export tests cover credential/path/title/hash exclusion, selected versus summary content, exclusive creation, existing symlinks, and unsupported destinations.
- MS-A2 disposable Kodi 21.3: cancelling the Quick Scan summary export wrote nothing. Saving a selected filename hint produced one report whose text matched the redacted preview; media hashes and timestamps were unchanged.
- Claw disposable Kodi 21.3: with a fresh profile and no preinstalled add-on, **Install from zip file** accepted GitHub's actual main archive. Kodi installed it under the canonical add-on ID, reported version 0.1.2, and all 10 installed runtime files matched the archive. This verifies the manual main ZIP installation path.
- Claw disposable Kodi 21.3 also indexed five fictional movies from local NFO files. The add-on reported one shared movie-ID group and one title/year hint in Quick Scan, then one verified byte-copy group and one filename-only hint in Full Scan. The redacted preview showed anonymous file labels and no paths or titles. Media and NFO hashes/timestamps and the Kodi movie rows were unchanged after the scans. The README and add-on assets use native captures from this run.
- Live NAS scan and other device qualification are still pending. Export destinations must be local, USB, or mounted filesystems; direct Kodi SMB/NFS paths are not export targets.
