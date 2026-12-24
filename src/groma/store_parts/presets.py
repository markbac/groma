"""Saved filter presets, one file each in ``.groma/filter_presets/`` (a single ``filter_presets.yaml`` before #352)."""

from __future__ import annotations
from groma.confdir import config_dir

from typing import Any

from groma.store_parts._host import StoreHost
from groma.stores.records import RecordFolder


class PresetsMixin(StoreHost):
    def presets(self) -> RecordFolder:
        base = config_dir(self.root)
        return RecordFolder(base / "filter_presets", "id", legacy=base / "filter_presets.yaml", storage=self.storage)

    def list_filter_presets(self) -> list[dict[str, Any]]:
        return sorted(self.presets().all(), key=lambda p: (str(p.get("label") or "").casefold(), str(p["id"])))

    def save_filter_preset(self, preset: dict[str, Any]) -> dict[str, Any]:
        self.presets().put(preset)
        return preset

    def delete_filter_preset(self, preset_id: str) -> bool:
        return self.presets().delete(preset_id)
