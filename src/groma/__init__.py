"""Groma -- Git-backed requirements, work, decisions and principles, traced from need to pull request.

Groma was called reqtool until 0.7.0. Settings named REQTOOL_* still work for now: each is copied to its
GROMA_* name at import unless that is set too. See legacy.py for every old name that is still accepted.
"""
import os as _os

for _k in [k for k in _os.environ if k.startswith("REQTOOL_")]:
    _os.environ.setdefault("GROMA_" + _k[len("REQTOOL_"):], _os.environ[_k])

__version__ = "0.10.0"
