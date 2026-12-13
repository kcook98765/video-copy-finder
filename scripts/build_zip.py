"""Build a deterministic install ZIP from the explicit runtime manifest."""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
FILES = ("LICENSE.txt", "COPYRIGHT.txt", "addon.xml", "default.py", "matcher.py", "quick_scan.py", "full_scan.py",
         "kodi_io.py", "paths.py", "filename_hints.py", "report_export.py",
         "folder_picker.py", "folder_inspection.py", "windows_inspection.py", "windows_metadata.py",
         "review_ui.py", "results_ui.py", "file_views.py", "dry_run.py", "resources/settings.xml",
         "resources/skins/Default/1080i/VideoCopyFinderResults.xml",
         "health_artwork.py", "health_window.py", "resources/skins/Default/1080i/VideoCopyFinderHealth.xml",
         "resources/skins/Default/media/vcf-solid.png", "resources/language/resource.language.en_gb/strings.po")


def main():
    addon = ET.parse(ROOT / "addon.xml").getroot()
    addon_id = addon.attrib["id"]
    if addon_id != "script.videocopyfinder":
        raise ValueError("Unexpected add-on ID")
    screenshots = tuple(node.text for node in
                        addon.findall("./extension[@point='xbmc.addon.metadata']/assets/screenshot"))
    if len(set(screenshots)) != len(screenshots) or any(
        not rel or not rel.startswith("resources/screenshots/") or
        Path(rel).parts != ("resources", "screenshots", Path(rel).name) or
        Path(rel).suffix.lower() not in {".jpg", ".png"}
        for rel in screenshots
    ):
        raise ValueError("Invalid screenshot paths in addon.xml")
    out = Path(sys.argv[1]) if len(sys.argv) == 2 else Path(f'{addon_id}-{addon.attrib["version"]}.zip')
    with ZipFile(out, "x") as bundle:
        for rel in sorted(FILES + screenshots):
            src = ROOT / rel
            if not src.is_file() or src.is_symlink():
                raise ValueError(f"Missing or unsafe runtime entry: {rel}")
            z = ZipInfo(f"{addon_id}/{rel}", date_time=(1980, 1, 1, 0, 0, 0))
            z.external_attr = 0o100644 << 16
            bundle.writestr(z, src.read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=9)
    print(out)


if __name__ == "__main__":
    main()
