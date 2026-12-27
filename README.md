# Depack

Extract several trusted archives at once and see which files were written.

From a checkout, run `python -m pip install .` with Python 3.8+. Some formats need an external tool supported by [patool](https://github.com/wummel/patool). The examples describe the checkout. An older PyPI version may lack these options.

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

Run `python -m unittest discover -s tests` to try the ZIP tests in temporary directories.
