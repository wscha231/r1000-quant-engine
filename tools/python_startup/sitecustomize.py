"""Keep Parquet reads from aborting Python at exit.

`tools/run_pr_validation.py` puts this folder on PYTHONPATH, so every Python
process a test starts loads it. Nothing else uses it.

`pandas.read_parquet` gives Arrow a Python file object. An Arrow thread can be
the last to let go of it while the interpreter is already shutting down; asking
for the GIL then ends the thread inside a C++ destructor, and the process aborts
("terminate called without an active exception") after its work succeeded. When
Arrow opens the file itself, its threads own no Python object.
"""
import importlib.abc
import importlib.util
import sys


def native_source(path):
    """The same source as a file Arrow owns, or None when unsure."""
    import io
    import os

    import pyarrow

    if type(path) is io.BytesIO:
        # A buffer over Python bytes still owns a Python object, so copy them.
        copy = pyarrow.BufferOutputStream()
        copy.write(path.getvalue())
        return pyarrow.BufferReader(copy.getvalue())
    if isinstance(path, (str, os.PathLike)) and os.path.isfile(path):
        return pyarrow.OSFile(os.fspath(path), "rb")
    return None


def patch(module):
    """Change only how pandas opens a source; its reader stays the same function."""
    opened = module._get_path_or_handle

    def open_native(path, fs, storage_options=None, mode="rb", is_dir=False):
        source = None
        if mode == "rb" and fs is None and not storage_options and not is_dir:
            source = native_source(path)
        if source is None:
            return opened(path, fs, storage_options=storage_options, mode=mode, is_dir=is_dir)
        return source, None, None

    module._get_path_or_handle = open_native


class PandasParquetHook(importlib.abc.MetaPathFinder):
    """Patch pandas when it is imported; processes without pandas pay nothing."""

    def find_spec(self, name, path=None, target=None):
        if name != "pandas.io.parquet":
            return None
        sys.meta_path.remove(self)
        spec = importlib.util.find_spec(name)
        run = spec.loader.exec_module

        def exec_module(module):
            run(module)
            patch(module)

        spec.loader.exec_module = exec_module
        return spec


sys.meta_path.insert(0, PandasParquetHook())
