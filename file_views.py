"""Display-only file data derived from the current scan."""
from dataclasses import dataclass
import ntpath
from urllib.parse import unquote

from folder_inspection import InspectionError, folder_path
from paths import display_path, is_in_extras, plain


def shorten(text, limit):
    if len(text) <= limit:
        return text
    left = (limit - 1) // 2
    return text[:left] + "…" + text[-(limit - left - 1):]


@dataclass(frozen=True)
class FileView:
    name: str
    path: str
    parent: str
    fields: tuple
    comparable: bool
    in_extras: bool = False

    def pane(self, tr):
        fields = [(32217, shorten(self.parent, 94)), *self.fields]
        return "\n\n".join(f"{tr(label)}\n{value}" for label, value in fields)

    def column(self, side, tr):
        fields = [(32217, shorten(self.parent, 48)), *self.fields]
        heading = f"{side}  ·  {tr(32276)}" if self.in_extras else side
        return [heading, shorten(self.name, 44), *(f"{tr(label)}  ·  {value}" for label, value in fields)]

    def full(self, tr):
        lines = [self.name]
        if self.in_extras:
            lines.append(tr(32276))
        lines.append(self.path or tr(32008))
        lines.extend(f"{tr(label)}  ·  {value}" for label, value in self.fields)
        return "\n".join(lines)


def make_file_view(path, raw, fallback, fields, unknown):
    safe = display_path(path)
    if safe in ("[unavailable path]", "[non-file Kodi path]"):
        safe = ""
    parent, name = ntpath.split(safe)
    if "://" in safe:
        parent, name = unquote(parent), unquote(name)
    try:
        parsed = folder_path(raw)
        comparable = bool(parsed.parts) and (not parsed.remote or len(parsed.parts) > 1)
    except InspectionError:
        comparable = False
    # Keep repeated spaces in the full path while preventing Kodi markup injection.
    full = safe.replace("[", "［").replace("]", "］")
    return FileView(plain(name or fallback) or unknown, full, plain(parent) or unknown, fields,
                    comparable, comparable and is_in_extras(raw))
