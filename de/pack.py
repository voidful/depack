"""Extract trusted archives, or create one archive from local paths."""

import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import shutil
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile


@contextmanager
def archive_backend():
    """Keep help, argument validation and ZIP creation usable from a checkout."""
    try:
        import patoolib
        from patoolib.util import PatoolError
    except ImportError as error:
        raise ValueError(
            "This operation requires patool. Install it in this Python environment "
            'with python -m pip install "patool>=2.0" and retry.'
        ) from error
    try:
        yield patoolib
    except PatoolError as error:
        raise ValueError(str(error)) from error


def parse_args(args):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("paths", nargs="*", help="archives to extract, or inputs for --create")
    parser.add_argument("--create", metavar="ARCHIVE", help="create an archive from the given paths")
    parser.add_argument("--file", action="append", nargs="+", metavar="ARCHIVE",
                        help="additional archives to extract")
    parser.add_argument("--outdir", type=Path, help="extract here (default: beside each archive)")
    parser.add_argument("--separate", action="store_true",
                        help="extract each archive into a new folder named after it")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--verbose", "-v", action="store_true", help="also list extracted files")
    output.add_argument("--json", action="store_true", help="write results as a JSON array")
    opts = parser.parse_intermixed_args(args)
    if opts.create is not None and (opts.file or opts.outdir is not None or opts.separate):
        parser.error("--create takes positional inputs only, without --file, --outdir or --separate")
    for group in opts.file or ():
        opts.paths.extend(group)
    if not opts.paths:
        parser.error("provide at least one input path")
    return opts


def publish(source, output, new_directory=False):
    """Check the whole tree for collisions before copying regular files."""
    entries = sorted(source.rglob("*"))
    for entry in entries:
        target = output / entry.relative_to(source)
        if entry.is_symlink() or not (entry.is_dir() or entry.is_file()):
            raise ValueError(f"unsupported archive entry: {entry.relative_to(source)}")
        if target.is_symlink() or (target.exists() and not (entry.is_dir() and target.is_dir())):
            raise FileExistsError(f"will not replace {target}")

    if new_directory:
        output.mkdir()
    files = []
    for entry in entries:
        relative = entry.relative_to(source)
        target = output / relative
        if entry.is_dir():
            target.mkdir(exist_ok=True)
        else:
            with entry.open("rb") as src, target.open("xb") as dest:
                shutil.copyfileobj(src, dest)
            shutil.copystat(entry, target)
            files.append(relative.as_posix())
    return files


def folder_name(archive):
    stem = archive.stem
    if stem.lower().endswith(".tar") and archive.suffix.lower() in {
        ".gz", ".bz2", ".xz", ".lz", ".lzma", ".zst"
    }:
        stem = stem[:-4]
    if stem in {"", ".", "..", archive.name}:
        return archive.name + "-files"
    return stem


def extract(name, outdir, separate=False):
    archive = Path(name)
    if not archive.is_file():
        raise FileNotFoundError("archive is missing or is not a regular file")
    parent = (outdir or archive.parent).absolute()
    output = parent / folder_name(archive) if separate else parent
    if separate and (output.exists() or output.is_symlink()):
        raise FileExistsError(f"{output} already exists. Choose a fresh --outdir.")
    with archive_backend() as backend:
        parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=parent, prefix=".depack-") as temp:
            backend.extract_archive(str(archive.absolute()), outdir=temp,
                                    verbosity=-2, interactive=False)
            files = publish(Path(temp), output, new_directory=separate)
    return {"directory": str(output), "files": files}


def zip_entries(source, member):
    if source.is_symlink():
        raise ValueError(f"cannot add a symbolic link to a ZIP: {source}")
    if source.is_dir():
        if member.parts:
            yield source, member
        for child in sorted(source.iterdir()):
            yield from zip_entries(child, member / child.name)
    elif source.is_file():
        yield source, member
    else:
        raise ValueError(f"unsupported input: {source}")


def create_zip(target, paths):
    """Plan the archive before opening it, including when packing its own directory."""
    entries = {}
    directories = set()
    for path in paths:
        source = Path(path)
        if source.is_absolute() or ".." in source.parts:
            member = Path(source.resolve().name)
            if not member.parts:
                raise ValueError("choose an input below the filesystem root")
        else:
            member = source
        for item, relative in zip_entries(source, member):
            if relative in entries or (relative in directories and not item.is_dir()):
                raise ValueError(f"duplicate ZIP path: {relative}. Rename one input first.")
            for parent in relative.parents:
                if parent in entries and not entries[parent].is_dir():
                    raise ValueError(f"ZIP path already used by a file: {parent}")
                directories.add(parent)
            entries[relative] = item
    stream = target.open("xb")
    try:
        with stream, ZipFile(stream, "w", compression=ZIP_DEFLATED, strict_timestamps=False) as archive:
            for relative, item in entries.items():
                archive.write(item, relative.as_posix())
    except BaseException:
        target.unlink()
        raise


def create(name, paths):
    target = Path(name)
    if target.exists() or target.is_symlink():
        raise FileExistsError("archive already exists")
    for path in paths:
        if not Path(path).exists():
            raise FileNotFoundError(f"missing input: {path}")
    if target.suffix.lower() == ".zip":
        create_zip(target, paths)
    else:
        with archive_backend() as backend:
            backend.create_archive(name, paths, verbosity=-2, interactive=False)
    return {"files": paths}


def main(arg=None):
    opts = parse_args(arg)
    creating = opts.create is not None
    results = []
    for name in [opts.create] if creating else opts.paths:
        try:
            details = create(name, opts.paths) if creating else extract(name, opts.outdir, opts.separate)
            result = {"archive": name, "ok": True, **details}
        except (OSError, ValueError, shutil.Error) as error:
            result = {"archive": name, "ok": False, "error": str(error)}
        results.append(result)
        if opts.json:
            continue
        if not result["ok"]:
            print(f"Failed: {name}: {result['error']}", file=sys.stderr)
        elif creating:
            print(f"Created: {name}")
        else:
            count = len(result["files"])
            unit = "file" if count == 1 else "files"
            print(f"Extracted: {name} -> {result['directory']} ({count} {unit})")
            if opts.verbose:
                for path in result["files"]:
                    print(f"  {path}")
    if opts.json:
        print(json.dumps(results, ensure_ascii=False))
    return int(any(not result["ok"] for result in results))


if __name__ == "__main__":
    sys.exit(main())
