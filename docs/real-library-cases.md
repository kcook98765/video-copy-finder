# Real-library test scenarios

The first release remains read-only. No delete, move, rename, resize, quarantine, or Kodi library edits.

1. **Copies across genre folders.** One title is stored in Action and Classics, possibly under different names or extensions. Scan Selected Folders should find it across sibling folders or selected roots, even if one copy is absent from the library. It must ignore posters as evidence and retain both source paths in the report.
2. **Old transfer and newer encode in one folder.** AVI and MKV do not have to contain the same bytes to represent the same program. Use the same movie ID when available, or label matching title/year as a hint. List resolution, duration and codecs where Kodi has them; report sizes when available. Never conclude the newer, larger, or higher-resolution copy is inherently better. Unindexed re-encodes and recordings without reliable metadata are not currently detected as the same content; investigate a separately labeled comparison method later.
3. **Same folder, different artwork.** A poster or filename difference should not hide a match; a poster match should not create one. Cover old extensions, title variants, intentional alternate cuts and missing metadata in the test set.
4. **Storage context.** For confirmed identical files, consider showing the total bytes represented and a clearly qualified estimate, never assuming that alias paths, hard links, compression or NAS deduplication represent reclaimable space. An optional per-folder artwork inventory (count, total size, largest items) is a separate read-only idea, not a V1 requirement. Resize and deletion are outside scope.

Prioritize real local-library coverage and a review-friendly report; continue SMB/NFS compatibility testing separately.
