"""Convert paginated, read-only Kodi movie metadata to matcher records."""
from hashlib import sha256

from file_views import artwork_refs, file_path
from filename_hints import library_filename_title
from paths import display_path, is_in_extras, scan_path_identity
from report_export import source_type

FIELDS = ("file", "title", "year", "uniqueid", "playcount", "runtime", "streamdetails", "art", "thumbnail")
DETAILS = ("title", "year", "uniqueid", "playcount", "runtime", "streamdetails")


def read_movies(rpc, cancelled=lambda: False, page_size=250, *, review_paths=None, review_art=None):
    if not isinstance(page_size, int) or not 1 <= page_size <= 1000:
        raise ValueError("invalid page size")
    offset = 0
    total = None
    movies = []
    seen = set()
    while True:
        if cancelled():
            raise InterruptedError
        r = rpc("VideoLibrary.GetMovies", {"properties": list(FIELDS),
                                            "limits": {"start": offset, "end": offset+page_size}})
        if cancelled():
            raise InterruptedError
        limits = r.get("limits")
        rows = r.get("movies", [])
        if not isinstance(limits, dict) or not isinstance(rows, list):
            raise RuntimeError("missing movie results")
        start, end, count = (limits.get(k) for k in ("start", "end", "total"))
        if (any(type(x) is not int for x in (start,end,count))
                or start != offset or not start <= end <= count
                or len(rows) != end-start or (end == offset and offset < count)
                or (total is not None and count != total)):
            raise RuntimeError("library changed or returned inconsistent pages")
        total = count
        for row in rows:
            if not isinstance(row, dict):
                raise RuntimeError("invalid movie row")
            movie_id = row.get("movieid")
            if type(movie_id) is not int or movie_id in seen:
                raise RuntimeError("duplicate or invalid library ID")
            seen.add(movie_id)
            path = row.get("file")
            if review_paths is not None and isinstance(path, str) and path:
                review_paths[movie_id] = path
            if review_art is not None:
                refs = artwork_refs(row)
                if refs:
                    review_art[movie_id] = refs
            # The exact internal key and redacted display path are deliberately separate.
            safe_name = display_path(path)
            identity = scan_path_identity(path)
            parsed = file_path(identity)
            key = sha256(identity.encode("utf-8", "surrogatepass")).hexdigest() if parsed else ""
            core = {k: row[k] for k in DETAILS if k in row}
            core.update(id=movie_id,path=key,display_path=safe_name,source_type=source_type(identity))
            if parsed:
                name = library_filename_title(parsed.parts[-1], row.get("year"))
                if name:
                    core["filename_title"] = (name, is_in_extras(path))
            core.setdefault("title","")
            movies.append(core)
        if end == count:
            return movies
        offset = end

def artwork_for_path(rpc, raw):
    """Look up artwork for a selected filesystem row by its exact indexed path."""
    parsed = file_path(raw)
    if parsed is None:
        return ()
    limit = 50
    result = rpc("VideoLibrary.GetMovies", {
        "properties": ["file", "art", "thumbnail"],
        "filter": {"field": "filename", "operator": "is", "value": parsed.raw_parts[-1]},
        "limits": {"start": 0, "end": limit},
    })
    rows, limits = result.get("movies", []), result.get("limits")
    if (not isinstance(rows, list) or not isinstance(limits, dict)
            or len(rows) > limit or limits.get("total") != len(rows)):
        return ()
    matches = [row for row in rows if isinstance(row, dict) and row.get("file") == raw]
    refs = {artwork_refs(row) for row in matches}
    return refs.pop() if len(refs) == 1 else ()
