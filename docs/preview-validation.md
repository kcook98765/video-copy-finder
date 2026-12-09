# 0.1.0 preview qualification

Candidate ZIP SHA-256: `d78694fcea818459865d6767acb13c1b514ef9268b02940abac822d5e121ee07`.

- 22 automated tests passed, including 10,000 synthetic metadata rows, local exact-copy detection, same-size nonduplicates, changed files, cancellation, path redaction, and a mocked SMB adapter.
- Disposable native Kodi 21.3 Omega: exact ZIP extracted into a fresh profile; add-on launched and Quick Scan returned the correct empty-library result. Full Scan selected the synthetic folder through Kodi's UI, hashed three equal-size video fixtures, and showed one matching pair. The equal-size nonmatch was excluded. All fixture names, modification times and hashes were unchanged.
- Test gaps: fresh installation through the Kodi Install from ZIP dialog, populated-library Quick Scan in native Kodi, actual SMB/NFS, Windows and Shield. No production media was accessed.
