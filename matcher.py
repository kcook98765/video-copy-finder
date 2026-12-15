from collections import defaultdict


def _normalize_title(title):
    return " ".join(title.casefold().split())


def _valid_id(uid, provider):
    if not isinstance(uid, dict):
        return None
    value = uid.get(provider)
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not value:
        return None
    return value


def _get_positive_year(movie):
    year = movie.get("year")
    if not isinstance(year, int) or isinstance(year, bool) or year <= 0:
        return None
    return year


def classify(movies):
    """
    Classify movies into three groups based on identity signals.

    Returns:
        dict with keys 'same_path', 'same_title_id', 'title_year_hint'
        Each value is a sorted list of tuples containing sorted movie IDs (2+ each)
    """
    result = {
        "same_path": [],
        "same_title_id": [],
        "title_year_hint": [],
    }

    path_to_ids = defaultdict(set)
    typed_id_to_ids = defaultdict(set)
    title_year_to_ids = defaultdict(set)
    movie_to_meta = {}

    for movie in movies:
        movie_id = movie.get("id")
        if not isinstance(movie_id, int) or isinstance(movie_id, bool):
            continue

        path = movie.get("path")
        if isinstance(path, str) and path:
            path_to_ids[path].add(movie_id)

        imdb_id = _valid_id(movie.get("uniqueid"), "imdb")
        tmdb_id = _valid_id(movie.get("uniqueid"), "tmdb")

        title = movie.get("title")
        year = _get_positive_year(movie)

        if imdb_id:
            typed_id_to_ids[("imdb", imdb_id)].add(movie_id)
        if tmdb_id:
            typed_id_to_ids[("tmdb", tmdb_id)].add(movie_id)

        if isinstance(title, str) and title.strip() and year:
            normalized = _normalize_title(title)
            title_year_to_ids[(normalized, year)].add(movie_id)

        movie_to_meta[movie_id] = {
            "path": path if isinstance(path, str) and path else None,
            "imdb": imdb_id,
            "tmdb": tmdb_id,
            "filename_title": movie.get("filename_title", ""),
        }

    same_path_groups = set()
    for path, ids in path_to_ids.items():
        if len(ids) >= 2:
            group_key = tuple(sorted(ids))
            same_path_groups.add(group_key)
            result["same_path"].append(group_key)

    same_title_id_seen = set()
    for (provider, id_value), ids in sorted(typed_id_to_ids.items()):
        if len(ids) < 2:
            continue

        id_set = set(ids)
        group_key = tuple(sorted(id_set))
        if group_key in same_title_id_seen:
            continue

        if group_key in same_path_groups:
            continue

        distinct_paths = set()
        distinct_imdb = set()
        distinct_tmdb = set()

        for mid in id_set:
            meta = movie_to_meta[mid]
            if meta["path"] is not None:
                distinct_paths.add(meta["path"])
            imdb = meta.get("imdb")
            tmdb = meta.get("tmdb")

            if imdb:
                distinct_imdb.add(imdb)
            if tmdb:
                distinct_tmdb.add(tmdb)

        if len(distinct_paths) == 1 and all(movie_to_meta[mid]["path"] for mid in id_set):
            continue

        if len(distinct_imdb) > 1 or len(distinct_tmdb) > 1:
            continue

        result["same_title_id"].append(group_key)
        same_title_id_seen.add(group_key)

    weak_groups = []
    for ids in title_year_to_ids.values():
        by_filename = defaultdict(set)
        for mid in ids:
            by_filename[movie_to_meta[mid]["filename_title"]].add(mid)
        # A missing filename can join an otherwise unambiguous metadata group.
        # It cannot bridge distinct filename qualifiers.
        known_names = sum(bool(name) for name in by_filename)
        weak_groups.extend(by_filename.values() if known_names > 1 else (ids,))

    for ids in weak_groups:
        if len(ids) < 2:
            continue

        id_set = set(ids)
        group_key = tuple(sorted(id_set))

        if group_key in same_title_id_seen:
            continue

        distinct_paths = set()
        distinct_imdb = set()
        distinct_tmdb = set()

        for mid in id_set:
            meta = movie_to_meta[mid]
            if meta["path"] is not None:
                distinct_paths.add(meta["path"])
            imdb = meta.get("imdb")
            tmdb = meta.get("tmdb")

            if imdb:
                distinct_imdb.add(imdb)
            if tmdb:
                distinct_tmdb.add(tmdb)

        if len(distinct_paths) == 1 and all(movie_to_meta[mid]["path"] for mid in id_set):
            continue

        if len(distinct_imdb) > 1 or len(distinct_tmdb) > 1:
            continue

        result["title_year_hint"].append(group_key)

    result["same_path"].sort()
    result["same_title_id"].sort()
    result["title_year_hint"].sort()

    return result
