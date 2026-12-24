#!/usr/bin/env python3
"""Processes the PR validation runner starts must read Parquet and still exit cleanly."""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
STARTUP = str(ROOT / "tools" / "python_startup")


def runner():
    spec = importlib.util.spec_from_file_location("parquet_exit_runner", ROOT / "tools/run_pr_validation.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def child(code: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-c", code, *args], env=runner().CHILD_ENV,
                          capture_output=True, text=True, timeout=120, check=False)


class ParquetExit(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.frame = pd.DataFrame({"a": range(5), "b": list("abcde")})
        self.file = self.folder / "small.parquet"
        self.frame.to_parquet(self.file)

    def test_runner_keeps_an_existing_path(self):
        with patch.dict(os.environ, {"PYTHONPATH": "elsewhere"}):
            self.assertEqual(runner().CHILD_ENV["PYTHONPATH"], os.pathsep.join([STARTUP, "elsewhere"]))
        with patch.dict(os.environ):
            os.environ.pop("PYTHONPATH", None)
            self.assertEqual(runner().CHILD_ENV["PYTHONPATH"], STARTUP)

    def test_many_processes_exit_cleanly(self):
        # Without the fix about one process in seven aborts (pyarrow 23.0.1, Linux).
        by_file = "import sys, pandas as pd\nfor _ in range(3): pd.read_parquet(sys.argv[1])"
        in_memory = ("import io, sys, pandas as pd\nraw = open(sys.argv[1], 'rb').read()\n"
                     "for _ in range(3): pd.read_parquet(io.BytesIO(raw))")
        for name, code in (("file", by_file), ("memory", in_memory)):
            with self.subTest(name), ThreadPoolExecutor(4) as pool:
                done = list(pool.map(lambda _: child(code, str(self.file)), range(40)))
                self.assertEqual([(d.returncode, d.stderr[-300:]) for d in done if d.returncode], [])

    def test_results_match_the_plain_reader(self):
        nested = self.folder / "year=2020" / "part.parquet"
        nested.parent.mkdir()
        self.frame.to_parquet(nested)
        (self.folder / "damaged.parquet").write_bytes(b"PAR1junkPAR1")
        done = child("""
import io, sys
from pathlib import Path
import pandas as pd
folder = Path(sys.argv[1])
frame = pd.DataFrame({"a": range(5), "b": list("abcde")})
small, nested = folder / "small.parquet", folder / "year=2020" / "part.parquet"
same = pd.testing.assert_frame_equal
same(pd.read_parquet(small), frame)
same(pd.read_parquet(str(nested)), frame)  # no "year" column from the folder name
same(pd.read_parquet(io.BytesIO(small.read_bytes())), frame)
same(pd.read_parquet(small, columns=["b"]), frame[["b"]])
same(pd.read_parquet(small, filters=[("a", ">", 2)]), frame[frame.a > 2].reset_index(drop=True))
for name, error in (("missing.parquet", FileNotFoundError), ("damaged.parquet", ValueError)):
    try:
        pd.read_parquet(folder / name)
    except error:
        continue
    raise SystemExit(name + " was read")
import pandas.io.parquet as reader
assert reader._get_path_or_handle.__name__ == "open_native"
# Production code recognises pandas' own reader by its code object.
assert reader.PyArrowImpl.read.__code__.co_filename == reader.__file__
""", str(self.folder))
        self.assertEqual((done.returncode, done.stderr), (0, ""))

    def test_processes_without_pandas_stay_light(self):
        done = child("import json, sys\nprint([m for m in ('pandas', 'pyarrow', 'numpy') if m in sys.modules])")
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "[]"))


if __name__ == "__main__":
    unittest.main()
