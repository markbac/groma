"""reqtool is now Groma: this package only maps old imports onto the new one (see groma/legacy.py).

``import reqtool.cli`` gives the very same module object as ``import groma.cli``. Remove in a later release.
"""
import importlib
import importlib.abc
import importlib.util
import sys
import warnings

import groma as _groma

warnings.warn("The 'reqtool' package is now 'groma': change 'reqtool' to 'groma' in imports",
              DeprecationWarning, stacklevel=2)


class _Alias(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith("reqtool."):
            return importlib.util.spec_from_loader(fullname, self)
        return None

    def create_module(self, spec):
        return importlib.import_module("groma" + spec.name[len("reqtool"):])

    def exec_module(self, module):
        pass


if not any(isinstance(f, _Alias) for f in sys.meta_path):
    sys.meta_path.insert(0, _Alias())
sys.modules[__name__] = _groma
