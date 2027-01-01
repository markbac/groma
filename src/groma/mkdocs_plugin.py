"""The ``groma`` plugin for MkDocs: a documentation site that shows its requirements (#454).

    plugins:
      - groma:
          repo: ..                          # the folder that holds .groma, from the folder of mkdocs.yml
          page: reference/requirements.md

MkDocs is an optional extra, ``groma-reqs[mkdocs]``; only MkDocs itself loads this module.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from mkdocs.config import config_options as option
from mkdocs.config.base import Config
from mkdocs.exceptions import PluginError
from mkdocs.plugins import BasePlugin
from mkdocs.structure.files import File

from groma import layout
from groma.confdir import config_dir
from groma.site_pages import FIELDS, PageError, Pages
from groma.store import Store


class GromaConfig(Config):
    repo = option.Type(str, default=".")
    page = option.Type(str, default="requirements.md")
    title = option.Type(str, default="Requirements")
    product = option.Optional(option.Type(str))
    variant = option.Optional(option.Type(str))
    split = option.Type(bool, default=False)          # a page for each top-level item
    fields = option.Type(list, default=list(FIELDS))
    test_table = option.Type(bool, default=True)


class GromaPlugin(BasePlugin[GromaConfig]):
    supports_multiple_instances = True                # one for each product

    def on_config(self, config: Any) -> Any:
        self.repo = (Path(config.config_file_path or "mkdocs.yml").resolve().parent / self.config.repo).resolve()
        if "attr_list" not in config.markdown_extensions:
            config.markdown_extensions.append("attr_list")      # gives each item its anchor
        return config

    def _pages(self) -> dict[str, str]:
        if not config_dir(self.repo).is_dir():
            raise PageError("there is no .groma folder there. Set 'repo' to the folder that holds it, from the folder of mkdocs.yml")
        store = Store(self.repo)
        try:
            store.load()
        except Exception as exc:
            raise PageError(f"its settings cannot be read: {exc}") from exc
        if store.load_problems:
            raise PageError("these files cannot be read:\n  " + "\n  ".join(store.load_problems))
        c = self.config
        return Pages(store, c.page, product=c.product, variant=c.variant, title=c.title, split=c.split,
                     fields=c.fields, test_table=c.test_table).render()

    def on_files(self, files: Any, *, config: Any) -> Any:
        try:
            pages = self._pages()
        except PageError as exc:
            raise PluginError(f"groma: cannot show the requirements in {self.repo}: {exc}") from exc
        for path, text in pages.items():
            if files.get_file_from_path(path):
                raise PluginError(f"groma: the site already has a page {path}. Set 'page' to another name, or remove that file")
            files.append(File.generated(config, path, content=text))
        return files

    def on_serve(self, server: Any, *, config: Any, builder: Any) -> Any:
        for name in (layout.REQUIREMENTS_DIR, layout.LEGACY_MODULES_DIR, "products"):
            if (self.repo / name).is_dir():
                server.watch(str(self.repo / name))
        for name in ("config.yaml", "hierarchy.yaml"):
            if (config_dir(self.repo) / name).is_file():
                server.watch(str(config_dir(self.repo) / name))
        return server
