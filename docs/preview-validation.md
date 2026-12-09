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
