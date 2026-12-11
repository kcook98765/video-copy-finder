# First-release scope

## Scan modes

- **Scan Kodi Movie Library:** page through indexed movies with Kodi JSON-RPC. Show multiple entries for one path, different paths for the same typed IMDb or TMDb ID, and lower-confidence title/year hints. Do not edit the Kodi database or library. Protect editions, versions, and extras; incomplete metadata must be labeled.
- **Full file scan:** only inspect user-selected local or network roots. Include recognizable video files not present in the indexed library. Enumerate through Kodi VFS, group by size first, then stream a full SHA-256 only for viable byte-match candidates. Fast matches and hashes must be different findings. Detect changes during verification; report cancellations, inaccessible files, partial scans, and unsupported sources distinctly. Do not infer that an unreachable path is missing.
- Preserve case unless the filesystem identity can be established safely. Treat aliases and hard links conservatively; do not equate two visible paths with recoverable disk space. Never hash streams, plugin URLs, or archives as ordinary files.

## Report

- Lead with confirmed byte matches, then clearly separated metadata candidates and shared-path library entries.
- Show why a group matched, copy count, file/source path, size, resolution, duration, watched state and version information where known. Display unavailable values as unknown. Never surface source usernames or passwords in reports or logs.
- Provide a remote-friendly results list, group details, filters, and scan progress with Cancel. Allow an export to the add-on's private profile only. Include scan coverage and skipped-source reasons so a partial scan cannot appear complete.
- No automatic runs and no file- or library-mutation features in this release. Future rename, move, quarantine, or delete work requires a separate decision and qualification after representative reports are confirmed accurate.

## Qualification gates

Use synthetic fixtures for renamed byte-identical files, equal-size different files, remakes, alternate editions, shared-path entries, a multi-file folder, missing metadata, unavailable shares, cancellation, and a file that changes during hashing. Test against a disposable Kodi Omega profile on MS-A2, first local and then SMB/NFS where available; keep Windows and Shield compatibility claims tied to actual tests. Keep real media, credentials and private paths out of GitHub and fixtures.
