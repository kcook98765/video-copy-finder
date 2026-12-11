# Read-only scope

## Scan modes

- **Scan Kodi Movie Library:** page through indexed movies with Kodi JSON-RPC. Show multiple entries for one path, different paths for the same typed IMDb or TMDb ID, and lower-confidence title/year hints. Do not edit the Kodi database or library. Protect editions, versions, and extras; incomplete metadata must be labeled.
- **Full file scan:** only inspect user-selected local or network roots. Include recognizable video files not present in the indexed library. Enumerate through Kodi VFS, group by size first, then stream a full SHA-256 only for viable byte-match candidates. Fast matches and hashes must be different findings. Detect changes during verification; report cancellations, inaccessible files, partial scans, and unsupported sources distinctly. Do not infer that an unreachable path is missing.
- Preserve case unless the filesystem identity can be established safely. Treat aliases and hard links conservatively; do not equate two visible paths with recoverable disk space. Never hash streams, plugin URLs, or archives as ordinary files.

## Report

- Lead with confirmed byte matches, then clearly separated metadata candidates and shared-path library entries.
- Show why a group matched, copy count, file/source path, size, resolution, duration, watched state and version information where known. Display unavailable values as unknown. Never surface source usernames or passwords in reports or logs.
- Provide a remote-friendly results list, group details, filters, and scan progress with Cancel. The redacted text export excludes paths and other identifying data. The private JSON export includes filenames and credential-redacted paths. Both create new local report files only on request. Include scan coverage and skipped-source reasons so a partial scan cannot appear complete.

## Manual previews and folder health

- Preview one explicitly highlighted candidate from a match group or shortlist. The user can choose one retained-copy reference from the same group. Distinguish scan-time byte verification, Kodi provider ID, title/year and filename evidence from multiple rows referencing one path. Keep confirmation permanently disabled.
- Inspect the containing folder only on request. List up to 256 immediate entries. Detect unstable snapshots, unsafe entries and unavailable paths, and show partial or truncated coverage with a stopping message. Local traversal opens each directory component without following symlinks and fails closed where those primitives are unavailable. SMB/NFS checks use Kodi VFS metadata, treat empty responses as unverified and mark listings partial when visibility of hidden entries cannot be verified.
- Run Folder health only from its own folder chooser, with progress and Cancel. Limit the scan to a 4,096-entry work budget and 16 levels below the chosen folder. Rank the largest artwork files and folders by observed logical sizes. Optional filename-based orphan hints are limited to complete, readable local folder scans, with a separate uncertain bucket for shared or generic names and ambiguous context. Check filenames and metadata only. NFO contents, embedded data and remote URLs are outside the scan scope.
- Pair source roots with existing holding folders for the current session. Select the longest component-safe matching root and carry the source-relative path into the preview. Stop on known overlap with a media location, destination conflicts or unverified state. Use scan roots, configured roots and visible Kodi video sources to check overlap. Storage aliases and locked or unlisted Kodi sources can limit this check.
- Keep folder inventories, the shortlist and holding paths out of exports. The only file writes in the add-on are explicitly requested duplicate-scan reports. Folder creation, moving, renaming, deleting and changing or cleaning the Kodi database are outside scope. Moving misplaced items into another active library is deferred.

## Qualification gates

Use synthetic fixtures for exact and possible matches, shared-path rows, a folder with sidecars and extras, a file changing during hashing, bounded inventory, symlinks, cancellation, and an empty listing versus a disconnected share. Use disposable Omega and Piers profiles with synthetic local media first. Follow with disposable SMB/NFS where available. Record native, real filesystem and mocked coverage separately. Keep real media, credentials and private paths out of reports shared with testers.
