"""Names from before the rename: Groma was called reqtool until 0.7.0.

Everything here still works for now, so existing repositories, scripts, CI jobs, webhooks and signed-in
browsers carry on after the upgrade. Remove these in a later release (and say so in the CHANGELOG).

| Old name                              | New name                         | Where the old one is still accepted |
|---------------------------------------|----------------------------------|-------------------------------------|
| ``import reqtool`` / ``reqtool.*``    | ``groma`` / ``groma.*``          | ``src/reqtool/__init__.py`` (alias, DeprecationWarning) |
| ``reqtool`` command                   | ``groma`` (``req`` is unchanged) | ``[project.scripts]`` in pyproject.toml |
| ``reqtool`` on PyPI                   | ``groma-reqs``                   | (no alias: install the new name) |
| ``REQTOOL_*`` settings                | ``GROMA_*``                      | ``groma/__init__.py`` copies each one across |
| ``.reqtool/`` folder in a repository  | ``.groma/``                      | ``confdir.config_dir`` uses it while there is no ``.groma`` |
| ``~/.reqtool/tools``                  | ``~/.groma/tools``               | ``confdir.legacy_home`` |
| ``reqtool_session`` / ``reqtool_refresh`` cookies | ``groma_session`` / ``groma_refresh`` | ``security.py``, ``routers/auth.py`` |
| ``X-Reqtool-CSRF`` header             | ``X-Groma-CSRF``                 | ``security.py``, ``routers/auth.py`` |
| ``X-Reqtool-Event`` / ``-Signature`` on outgoing webhooks | ``X-Groma-Event`` / ``-Signature`` | ``routers/deps.py`` sends both |
| ``reqtool:*`` keys in the browser's storage | ``groma:*``                | ``ui/src/legacyStorage.js`` copies them once |

Kept on purpose, with no plan to change: the Git merge driver (``merge.reqtool.driver``, ``merge=reqtool`` in
``.gitattributes``) and the ``branch.<name>.reqtool-base`` setting for change sets. Both live in users' own
repositories, and renaming them would break existing clones for no gain.
"""
