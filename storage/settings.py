"""사용자 설정 저장/불러오기 (JSON)."""
from __future__ import annotations

import json
import os
from pathlib import Path

from models.config import AppSettings

from . import paths


class SettingsStore:
    """settings.json 을 읽고 쓰는 저장소."""

    def __init__(self, path: str | os.PathLike | None = None):
        self.path = Path(path) if path is not None else paths.settings_path()

    def load(self) -> AppSettings:
        """설정을 불러온다. 파일이 없거나 깨졌으면 기본값을 돌려준다."""
        data = None
        try:
            if self.path.exists() and self.path.stat().st_size <= 1024 * 1024:
                with open(self.path, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
        except Exception:
            data = None
        if not isinstance(data, dict):
            # 프로그램에 포함된 기본 설정(data/settings.json)을 바탕으로 시작
            data = paths.default_settings_dict() or None
        return AppSettings.from_dict(data)

    def save(self, settings: AppSettings) -> None:
        """설정을 저장한다(임시 파일에 쓴 뒤 교체)."""
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(self.path.suffix + ".tmp")
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(settings.to_dict(), fh, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
        except OSError:
            # 저장 실패는 앱 동작을 막지 않는다(사용자에게는 호출부에서 안내)
            raise
