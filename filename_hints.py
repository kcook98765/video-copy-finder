"""Conservative filename hints, never a content or file-identity claim."""
from collections import defaultdict
import re
import unicodedata
from urllib.parse import unquote

_YEAR = re.compile(r"(?:18|19|20)\d{2}\Z")
_EPISODE = re.compile(r"(?:\bs\d{1,3}[ ._-]*e\d{1,4}\b|\b\d{1,3}x\d{1,4}\b)", re.I)
_WORD = re.compile(r"[^\W_]+", re.UNICODE)
_TECH = {"360p", "480p", "576p", "720p", "1080p", "1080i", "2160p", "4k", "uhd",
         "hdr", "hdr10", "dv", "x264", "x265", "h264", "h265", "hevc", "av1", "xvid",
         "divx", "aac", "ac3", "vhs", "vhsrip", "dvdrip", "dvd", "bluray", "brrip",
         "webrip", "webdl", "remux", "rip", "hdtv", "digitized", "transfer",
         "restored", "remastered"}
_PHRASES = (("director","s","cut"), ("directors","cut"), ("theatrical","cut"),
            ("extended","edition"), ("extended","cut"), ("blu","ray"), ("web","dl"))
_GENERIC = {"movie","video","untitled","clip","file","sample","trailer","feature","title",
            "disc","disk","part","cd","vts","tape","recording","test","copy"}
_MULTIPART = re.compile(r"\b(?:part|cd|disc|disk)\d{1,2}\b|\b(?:part|cd|disc|disk)[ ._-]+\d{1,2}\b", re.I)


def _technical_tail(words):
    left=list(words)
    while left:
        if left[-1] in _TECH:
            left.pop()
        elif any(tuple(left[-len(p):])==p for p in _PHRASES):
            p=next(p for p in _PHRASES if tuple(left[-len(p):])==p)
            del left[-len(p):]
        else:
            break
    return left


def _signature(path):
    leaf=unquote(path.replace("\\","/").rsplit("/",1)[-1]).rsplit(".",1)[0]
    if (not leaf or _EPISODE.search(leaf) or _MULTIPART.search(leaf)
            or "/" in leaf or "\\" in leaf):
        return None
    text=unicodedata.normalize("NFKC",leaf).casefold()
    words=_technical_tail(_WORD.findall(text))
    year=None
    if len(words)>1 and _YEAR.fullmatch(words[-1]):
        year=int(words.pop())
    # A year in the middle can be part of a title, not metadata. Keep it.
    useful=[w for w in words if len(w)>=3 and not w.isdigit() and w not in _GENERIC]
    if not useful or (year is None and len(useful)<2):
        return None
    return (" ".join(words),year)


def library_filename_title(leaf, year):
    """Keep qualifiers in the weak Kodi title/year route, including episode numbers."""
    stem, extension = leaf.rsplit(".", 1) if "." in leaf else ("", "")
    if not stem or not extension:
        return ""
    text = unicodedata.normalize("NFKC", stem)
    text = re.sub(r"(?<=[a-z0-9])(?=[A-Z][a-z])", " ", text)
    words = _technical_tail(_WORD.findall(text.casefold()))
    if len(words) > 1 and _YEAR.fullmatch(words[-1]) and int(words[-1]) == year:
        words = _technical_tail(words[:-1])
    return " ".join(words)


def find_hints(entries, verified_groups):
    """Accept redacted paths and sizes. Exact groups alone are not repeated."""
    grouped=defaultdict(dict)
    exact_index={path:i for i,g in enumerate(verified_groups) for path in g["paths"]}
    for path,size in entries:
        sig=_signature(path)
        if sig:
            title,year=sig
            grouped[title][path]=(year,size)
    out=[]
    def emit(title, year, rows):
        if len(rows)<2:
            return
        paths=sorted(rows, key=str.casefold)
        marks={exact_index.get(p) for p in paths}
        if len(marks)==1 and None not in marks:
            return
        out.append({"title":title, "year":year, "files":[(p,rows[p][1]) for p in paths]})
    for title, rows in sorted(grouped.items()):
        years={v[0] for v in rows.values() if v[0] is not None}
        if len(years)>1:
            for year in sorted(years):
                emit(title,year,{p:v for p,v in rows.items() if v[0]==year})
        else:
            all_years={v[0] for v in rows.values()}
            emit(title,next(iter(years)) if years and None not in all_years else None,rows)
    return out
