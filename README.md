# Depack

Extract several trusted archives at once and see which files were written.

From a checkout, run `python -m pip install .` with Python 3.8+. Some formats need an external tool supported by [patool](https://github.com/wummel/patool). See the [regression tests](tests) for the expected archive layouts. The examples describe the checkout. An older PyPI version may lack these options.

You can run `python -m de.pack --help` or create ZIPs from this checkout before
installing dependencies. Extraction and creation of other formats require patool.

## Check a batch

```sh
depack -v "lesson one.zip" second.zip
```

Each archive is extracted beside its own input file. An example with two archives in the same folder looks like this.

```text
Extracted: lesson one.zip -> /work/lessons (1 file)
  notes/intro.txt
Extracted: second.zip -> /work/lessons (2 files)
  notes/part2.txt
  練習.txt
```

`unpack` and `python -m de.pack` run the same command. `--file one.zip two.zip` is also accepted. Use a fresh destination when running a batch again.

```sh
python -m de.pack --outdir review --json --file one.zip two.zip
```

The JSON array contains one result per input archive. Each item has `archive` and `ok`, plus either `directory` and the relative list of regular `files`, or `error`. Without `--json`, errors go to stderr. In both modes the remaining archives are still attempted.

To hand off only the files that were successfully extracted, join each file
to its own result's directory. In this example the next step receives absolute
paths, even if you run it from another directory.

```sh
depack --json --separate --outdir review one.zip two.zip > results.json
```

```python
import json
from pathlib import Path

for result in json.loads(Path("results.json").read_text(encoding="utf-8")):
    if result["ok"]:
        for name in result["files"]:
            path = Path(result["directory"]) / name
            print(path, path.stat().st_size, "bytes")
```

## Keep batches with identical filenames apart

If two downloads both contain `notes.txt`, use one new folder per archive.

```sh
depack --separate --outdir review "lesson one.zip" second.zip
```

This writes `review/lesson one/notes.txt` and `review/second/notes.txt`. The JSON
`directory` field points to each new folder. Without `--outdir`, each folder sits
beside its archive. Common compound extensions such as `.tar.gz` are removed together.
An existing folder, even an empty one, fails that archive. Use a fresh `--outdir`
for another run. When two archive names would produce the same folder, rename
one of the archives or extract to different destinations.

## Exit codes and limits

| Exit | Meaning |
| --- | --- |
| 0 | Every operation succeeded |
| 1 | At least one archive failed, including missing inputs or conflicting files |
| 2 | Invalid arguments or no input |

Extraction stages each archive in the target directory before copying. Allow space for an extra unpacked copy. Existing files are never replaced. Directories can be shared. Link and special file entries left by the backend are unsupported. A disk error during copying may leave partial output. A success report reflects the backend and files written, without comparing their contents to an external manifest. Only use archives you trust.

## Create an archive

```sh
depack --create test.zip ./test_folder
```

Choose a new archive name. Creation accepts input files and directories as positional arguments. In JSON mode, `files` lists those inputs.

ZIP creation uses Python's standard library. Absolute inputs and paths containing
`..` start at the selected file or folder inside the archive. For example,
`depack --create handoff.zip /work/export/notes.txt` puts `notes.txt` at the top
level. To keep a parent directory, run from its parent and use a relative path
such as `export/notes.txt`. Subdirectories and empty folders are preserved.
Duplicate member names, links and special files are rejected. Other output
formats use patool and may store paths differently.

Run `python -m unittest discover -s tests` to try the ZIP and tarball tests in temporary directories.
