"""Extract trusted archives, or create one archive from local paths."""

import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile

import patoolib
from patoolib.util import PatoolError


def parse_args(args):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("paths", nargs="*", help="archives to extract, or inputs for --create")
    parser.add_argument("--create", metavar="ARCHIVE", help="create an archive from the given paths")
    parser.add_argument("--file", action="append", nargs="+", metavar="ARCHIVE",
                        help="additional archives to extract")
    parser.add_argument("--outdir", type=Path, help="extract here (default: beside each archive)")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--verbose", "-v", action="store_true", help="also list extracted files")
    output.add_argument("--json", action="store_true", help="write results as a JSON array")
    opts = parser.parse_intermixed_args(args)
    if opts.create is not None and (opts.file or opts.outdir is not None):
        parser.error("--create takes positional inputs only, without --file or --outdir")
    for group in opts.file or ():
        opts.paths.extend(group)
    if not opts.paths:
        parser.error("provide at least one input path")
    return opts


def publish(source, output):
    """Check the whole tree for collisions before copying regular files."""
    entries = sorted(source.rglob("*"))
    for entry in entries:
        target = output / entry.relative_to(source)
        if entry.is_symlink() or not (entry.is_dir() or entry.is_file()):
            raise ValueError(f"unsupported archive entry: {entry.relative_to(source)}")
        if target.is_symlink() or (target.exists() and not (entry.is_dir() and target.is_dir())):
            raise FileExistsError(f"will not replace {target}")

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


def extract(name, outdir):
    archive = Path(name)
    if not archive.is_file():
        raise FileNotFoundError("archive is missing or is not a regular file")
    output = (outdir or archive.parent).absolute()
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output, prefix=".depack-") as temp:
        patoolib.extract_archive(str(archive.absolute()), outdir=temp,
                                 verbosity=-2, interactive=False)
        files = publish(Path(temp), output)
    return {"directory": str(output), "files": files}


def create(name, paths):
    target = Path(name)
    if target.exists() or target.is_symlink():
        raise FileExistsError("archive already exists")
    for path in paths:
        if not Path(path).exists():
            raise FileNotFoundError(f"missing input: {path}")
    patoolib.create_archive(name, paths, verbosity=-2, interactive=False)
    return {"files": paths}


def main(arg=None):
    opts = parse_args(arg)
    creating = opts.create is not None
    results = []
    for name in [opts.create] if creating else opts.paths:
        try:
            details = create(name, opts.paths) if creating else extract(name, opts.outdir)
            result = {"archive": name, "ok": True, **details}
        except (PatoolError, OSError, ValueError, shutil.Error) as error:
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
