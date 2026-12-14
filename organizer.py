"""File classification, safe moves and reporting for File Organizer."""
from __future__ import annotations

import argparse
import json
import os
import stat
import sys
import uuid
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Callable

PROJECT = Path(__file__).resolve().parent
REPORTS = PROJECT / "reports"

# Add an extension (without the dot) to customize a category.
CATEGORIES = {
    "Images": "jpg jpeg png gif bmp webp svg heic heif avif tiff tif raw dng ico jfif",
    "Documents": "pdf doc docx docm txt rtf md odt pages epub tex log",
    "Spreadsheets": "xls xlsx xlsm csv tsv ods numbers",
    "Presentations": "ppt pptx pptm odp key",
    "Videos": "mp4 mov mkv avi wmv m4v webm flv mpg mpeg 3gp",
    "Audio": "mp3 wav flac m4a aac ogg opus wma aiff",
    "Archives": "zip 7z rar gz tar bz2 xz tgz tar.gz tar.bz2 tar.xz zst",
    "Installers": "exe msi msix apk dmg pkg deb rpm appx",
    "Code": "py pyw js jsx ts tsx html htm css java c h cpp cs rs go php sql rb ipynb json xml yaml yml sh ps1 bat cmd",
    "Design": "fig psd ai eps sketch xd blend",
    "Fonts": "ttf otf woff woff2",
}
TYPES = {ext: group for group, exts in CATEGORIES.items() for ext in exts.split()}
IGNORE = {".part", ".partial", ".tmp", ".temp", ".crdownload", ".download",
          ".opdownload", ".filepart", ".lnk", ".url", ".ini~"}
ATTR_SKIP = stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM
REPARSE = stat.FILE_ATTRIBUTE_REPARSE_POINT
Signature = tuple[int, int, int, int]


@dataclass(frozen=True)
class Entry:
    source: Path
    status: str
    target: Path | None = None
    signature: Signature | None = None
    detail: str = ""

    @property
    def renamed(self):
        return self.target is not None and self.target.name != self.source.name


@dataclass
class Result:
    rows: list[Entry]
    report: Path | None = None
    error: str = ""


def signature(info: os.stat_result) -> Signature:
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def attributes(info):
    return getattr(info, "st_file_attributes", 0)


def extension(name):
    lower = name.lower()
    for suffix in (".tar.gz", ".tar.bz2", ".tar.xz"):
        if lower.endswith(suffix):
            return name[-len(suffix):]
    return Path(name).suffix


def check_root(root: Path):
    if root == Path(root.anchor):
        raise ValueError("Choose a folder inside the drive instead of the drive root.")
    if root == PROJECT or PROJECT in root.parents:
        raise ValueError("Choose a folder outside the File Organizer project.")
    if not root.is_dir():
        raise ValueError(f"Folder missing or inaccessible: {root}")
    if os.name == "nt":
        for key in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData"):
            if os.environ.get(key) and root.is_relative_to(Path(os.environ[key]).resolve()):
                raise ValueError("Choose a personal folder outside Windows and program folders.")


def check_category(folder: Path, create=False):
    if create:
        folder.mkdir(exist_ok=True)
    try:
        info = folder.lstat()
    except FileNotFoundError:
        if create:
            raise
        return
    if not stat.S_ISDIR(info.st_mode) or attributes(info) & REPARSE:
        raise ValueError(f"{folder.name} is blocked by a file or linked folder.")


def unique_name(folder: Path, name: str, reserved: set[Path]):
    suffix = extension(name)
    stem = name[:-len(suffix)] if suffix else name
    candidate = folder / name
    number = 1
    while True:
        if candidate not in reserved:
            try:
                candidate.lstat()
            except FileNotFoundError:
                return candidate
        tail = f" ({number}){suffix}"
        while stem and len((stem + tail).encode("utf-16-le")) > 510:
            stem = stem[:-1]
        if not stem:
            raise ValueError("Filename too long to add a number.")
        candidate = folder / (stem + tail)
        number += 1


def preview(folder: Path) -> list[Entry]:
    root = folder.resolve(strict=True)
    check_root(root)
    rows = []
    reserved = set()
    for source in sorted(root.iterdir(), key=lambda p: p.name.casefold()):
        try:
            info = source.lstat()
            if stat.S_ISDIR(info.st_mode):
                continue
            if not stat.S_ISREG(info.st_mode) or attributes(info) & REPARSE:
                rows.append(Entry(source, "Skipped", detail="Link or special file"))
                continue
            name = source.name
            if (name.startswith((".", "~", "$")) or attributes(info) & ATTR_SKIP
                    or name.lower() in {"desktop.ini", "thumbs.db"}
                    or source.suffix.lower() in IGNORE):
                rows.append(Entry(source, "Skipped", detail="Hidden, temporary, shortcut or system file"))
                continue
            category = root / TYPES.get(extension(name)[1:].lower(), "Others")
            check_category(category)
            target = unique_name(category, name, reserved)
            reserved.add(target)
            rows.append(Entry(source, "Ready", target, signature(info)))
        except (OSError, ValueError) as exc:
            rows.append(Entry(source, "Error", detail=str(exc)))
    return rows


def move_exclusive(source: Path, target: Path):
    if os.name == "nt":
        # Windows rename fails if another process created target after the check.
        source.rename(target)
    else:
        # POSIX rename can overwrite. Use an exclusive hard link on the same volume.
        os.link(source, target, follow_symlinks=False)
        try:
            source.unlink()
        except OSError as exc:
            raise OSError(f"Both paths may exist. Could not remove source: {exc}") from exc


def move_entry(item: Entry) -> Entry:
    if item.status != "Ready":
        return item
    try:
        source = item.source
        category = item.target.parent
        if category != source.parent / TYPES.get(extension(source.name)[1:].lower(), "Others"):
            raise ValueError("Invalid destination. Refresh the preview.")
        info = source.lstat()
        if (not stat.S_ISREG(info.st_mode) or attributes(info) & (REPARSE | ATTR_SKIP)
                or signature(info) != item.signature):
            return replace(item, status="Skipped", detail="File changed since preview")
        check_category(category, create=True)
        for _ in range(10):
            target = unique_name(category, source.name, set())
            try:
                move_exclusive(source, target)
                return replace(item, target=target, status="Moved")
            except FileExistsError:
                continue
        raise OSError("Repeated name conflicts. Try again later.")
    except (ValueError, OSError) as exc:
        return replace(item, status="Error", detail=str(exc))


def summary(rows):
    counts = {status: 0 for status in ("Ready", "Moved", "Skipped", "Error")}
    for row in rows:
        counts[row.status] += 1
    renamed = sum(r.renamed and r.status in ("Ready", "Moved") for r in rows)
    return (f"{counts['Ready']} ready, {counts['Moved']} moved, {renamed} numbered, "
            f"{counts['Skipped']} skipped, {counts['Error']} errors")


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def run(folder: Path, plan: list[Entry] | None = None, *, dry_run=False,
        mode="Manual", reports=REPORTS, progress: Callable | None = None) -> Result:
    """Open the audit log before any move. Stop on a log failure."""
    result = Result([])
    try:
        reports.mkdir(parents=True, exist_ok=True)
        filename = datetime.now().strftime("%Y-%m-%d_%H-%M-%S_") + uuid.uuid4().hex[:8] + ".txt"
        path = reports / filename
        with path.open("x", encoding="utf-8", errors="backslashreplace", buffering=1) as log:
            result.report = path
            print(f"File Organizer | {'Preview' if dry_run else mode} | {now()}", file=log)
            print(f"Folder: {folder}\n", file=log)
            try:
                root = folder.resolve(strict=True)
                check_root(root)
                if plan is None:
                    plan = preview(root)
                for index, item in enumerate(plan, 1):
                    if item.source.parent != root:
                        raise ValueError("The source folder changed. Refresh the preview.")
                    if not dry_run and item.status == "Ready":
                        print(f"{now()}  START  {item.source}", file=log)
                    row = item if dry_run else move_entry(item)
                    result.rows.append(row)
                    record = {"status": row.status, "source": str(row.source),
                              "destination": str(row.target) if row.target else None,
                              "numbered": row.renamed, "detail": row.detail}
                    print(now(), json.dumps(record, ensure_ascii=False), file=log)
                    if progress and (index % 25 == 0 or index == len(plan)):
                        progress(index, len(plan))
            except (OSError, ValueError, RuntimeError) as exc:
                result.error = str(exc)
                print(f"{now()}  ERROR  {exc}", file=log)
            print(f"\n{now()}  Finished | {summary(result.rows)}", file=log)
    except (OSError, ValueError) as exc:
        result.error = f"Report unavailable. Processing stopped. {exc}"
    return result


def main():
    parser = argparse.ArgumentParser(description="Sort one folder by file type.")
    parser.add_argument("folder", type=Path, help="Source folder")
    parser.add_argument("--apply", action="store_true", help="Move files. Default is preview only.")
    args = parser.parse_args()
    result = run(args.folder, dry_run=not args.apply, mode="Command line")
    if not args.apply:
        print("Preview only. Pass --apply to move files.")
    print(summary(result.rows))
    if result.report:
        print("Report:", result.report)
    if result.error:
        print(result.error, file=sys.stderr)
    return int(bool(result.error) or any(r.status == "Error" for r in result.rows))


if __name__ == "__main__":
    sys.exit(main())
