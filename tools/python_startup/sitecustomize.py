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


def native_source(path, kwargs):
    """The same source in a form Arrow owns, or unchanged when unsure."""
    import io
    import os

    if any(kwargs.get(key) is not None for key in ("filesystem", "storage_options")):
        return path, kwargs
    if type(path) is io.BytesIO:
        import pyarrow

        # A buffer over Python bytes still owns a Python object, so copy them.
        copy = pyarrow.BufferOutputStream()
        copy.write(path.getvalue())
        return pyarrow.BufferReader(copy.getvalue()), kwargs
    if isinstance(path, (str, os.PathLike)) and os.path.isfile(path):
        import pyarrow.fs

        # Without a file object Arrow would read key=value folder names as columns.
        local = pyarrow.fs.LocalFileSystem()
        return os.fspath(path), {"partitioning": None, **kwargs, "filesystem": local}
    return path, kwargs


def patch(module):
    read = module.PyArrowImpl.read

    def native_read(self, path, columns=None, **kwargs):
        path, kwargs = native_source(path, kwargs)
        return read(self, path, columns=columns, **kwargs)

    module.PyArrowImpl.read = native_read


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
