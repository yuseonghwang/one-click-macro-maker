"""매크로 파일(.ocmacro) 저장·불러오기·내보내기·가져오기·라이브러리."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from models.macro import FORMAT_ID, SCHEMA_VERSION, Macro

from . import paths
from .validator import (
    MAX_FILE_BYTES,
    ValidationError,
    decode_and_parse,
    validate_macro_dict,
)

EXTENSION = ".ocmacro"
FILE_FILTER = "원클릭 매크로 파일 (*.ocmacro)"
ALL_FILES_FILTER = "모든 파일 (*.*)"

_INVALID_FILENAME = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


class MacroFileError(Exception):
    """사용자에게 그대로 보여 줄 한국어 오류 메시지를 담는다."""

    def __init__(self, message: str, errors: list[str] | None = None):
        self.message = message
        self.errors = list(errors or [])
        super().__init__(message)


def ensure_extension(path: str | os.PathLike) -> Path:
    """확장자가 .ocmacro 가 아니면 붙인다."""
    p = Path(path)
    if p.suffix.lower() != EXTENSION:
        p = p.with_name(p.name + EXTENSION)
    return p


def _format_errors(errors: list[str]) -> str:
    shown = errors[:8]
    text = "\n".join(f"· {e}" for e in shown)
    if len(errors) > len(shown):
        text += f"\n· … 외 {len(errors) - len(shown)}건"
    return text


def macro_to_dict(macro: Macro) -> dict[str, Any]:
    """Macro → 저장용 dict (검증 포함)."""
    data = macro.to_dict()
    data["format"] = FORMAT_ID
    data["schema_version"] = SCHEMA_VERSION
    return data


def macro_from_dict(data: dict[str, Any]) -> Macro:
    """검증된 dict → Macro. 검증 실패 시 MacroFileError."""
    errors = validate_macro_dict(data)
    if errors:
        raise MacroFileError(
            "매크로 데이터가 올바르지 않아 불러올 수 없습니다.\n" + _format_errors(errors),
            errors,
        )
    return Macro.from_dict(data)


def summarize_macro(macro: Macro) -> dict[str, Any]:
    """확인 창에 보여 줄 요약 정보."""
    counts: dict[str, int] = {}
    for a in macro.actions:
        counts[a.type] = counts.get(a.type, 0) + 1
    return {
        "name": macro.name,
        "description": macro.description,
        "action_count": len(macro.actions),
        "type_counts": counts,
        "resolution": macro.resolution,
        "playback": macro.playback.to_dict(),
    }


class MacroFileStore:
    """파일 읽기/쓰기 담당(정적 메서드 모음)."""

    @staticmethod
    def save(macro: Macro, path: str | os.PathLike) -> Path:
        """매크로를 .ocmacro 파일로 저장한다(임시 파일 작성 후 교체)."""
        target = ensure_extension(path)
        macro.touch()
        data = macro_to_dict(macro)
        errors = validate_macro_dict(data)
        if errors:
            raise MacroFileError(
                "매크로에 올바르지 않은 값이 있어 저장할 수 없습니다.\n" + _format_errors(errors),
                errors,
            )
        raw = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
        if len(raw) > MAX_FILE_BYTES:
            raise MacroFileError(
                f"매크로 파일이 너무 커서 저장할 수 없습니다(최대 {MAX_FILE_BYTES // (1024 * 1024)}MB)."
            )
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(target.name + ".tmp")
            with open(tmp, "wb") as fh:
                fh.write(raw)
            os.replace(tmp, target)
        except OSError as exc:
            raise MacroFileError(f"파일을 저장하지 못했습니다: {exc}") from exc
        return target

    @staticmethod
    def load(path: str | os.PathLike) -> Macro:
        """파일을 검증하고 Macro로 불러온다."""
        p = Path(path)
        if not p.exists():
            raise MacroFileError(f"파일을 찾을 수 없습니다.\n{p}")
        if not p.is_file():
            raise MacroFileError(f"폴더는 매크로 파일로 열 수 없습니다.\n{p}")
        try:
            size = p.stat().st_size
        except OSError as exc:
            raise MacroFileError(f"파일 정보를 읽지 못했습니다: {exc}") from exc
        if size > MAX_FILE_BYTES:
            raise MacroFileError(
                f"파일 크기가 너무 큽니다. 최대 {MAX_FILE_BYTES // (1024 * 1024)}MB까지 불러올 수 있습니다."
            )
        try:
            raw = p.read_bytes()
        except OSError as exc:
            raise MacroFileError(f"파일을 읽지 못했습니다: {exc}") from exc
        data, parse_errors = decode_and_parse(raw)
        if parse_errors or data is None:
            raise MacroFileError(
                "매크로 파일을 불러올 수 없습니다(손상되었거나 매크로 파일이 아닙니다).\n"
                + _format_errors(parse_errors),
                parse_errors,
            )
        errors = validate_macro_dict(data)
        if errors:
            raise MacroFileError(
                "매크로 파일 검증에 실패해 불러오지 않았습니다.\n" + _format_errors(errors),
                errors,
            )
        return Macro.from_dict(data)

    @staticmethod
    def export(macro: Macro, path: str | os.PathLike) -> Path:
        """다른 사람에게 주기 위한 내보내기(내용은 저장과 동일한 .ocmacro)."""
        body = macro.clone()
        body.name = macro.name
        return MacroFileStore.save(body, path)

    @staticmethod
    def import_macro(path: str | os.PathLike) -> Macro:
        """외부 매크로 가져오기(불러오기와 같지만 검증을 반드시 거친다)."""
        return MacroFileStore.load(path)

    @staticmethod
    def validate_file(path: str | os.PathLike) -> list[str]:
        """파일 검증 결과(오류 목록)를 돌려준다."""
        try:
            MacroFileStore.load(path)
        except MacroFileError as exc:
            return exc.errors or [exc.message]
        except Exception as exc:  # pragma: no cover - 방어적
            return [str(exc)]
        return []


class RecentFiles:
    """최근 사용 파일 목록(최신이 앞)."""

    def __init__(self, items: list[str] | None = None, max_items: int = 10):
        self.max_items = max(1, int(max_items))
        self._items: list[str] = []
        for p in items or []:
            if isinstance(p, str) and p:
                self.add(p)

    def add(self, path: str | os.PathLike) -> list[str]:
        try:
            resolved = str(Path(path).resolve())
        except OSError:
            resolved = str(path)
        self._items = [p for p in self._items if p != resolved]
        self._items.insert(0, resolved)
        del self._items[self.max_items:]
        return list(self._items)

    def remove(self, path: str | os.PathLike) -> None:
        resolved = str(Path(path).resolve())
        self._items = [p for p in self._items if p != resolved]

    def clear(self) -> None:
        self._items.clear()

    def items(self) -> list[str]:
        return list(self._items)

    def existing(self) -> list[str]:
        return [p for p in self._items if Path(p).exists()]


@dataclass
class LibraryEntry:
    """매크로 라이브러리 항목."""

    name: str
    description: str = ""
    source: str = "user"       # "template" | "example" | "user"
    key: str = ""              # 템플릿 키
    path: str | None = None    # 파일 항목이면 경로
    action_count: int = 0
    resolution: tuple[int, int] | None = None
    meta: dict[str, Any] = field(default_factory=dict)


def sanitize_filename(name: str, fallback: str = "매크로") -> str:
    """파일 이름으로 쓸 수 없게 바꾼다."""
    cleaned = _INVALID_FILENAME.sub("_", (name or "").strip())
    cleaned = cleaned.strip(" .")
    if not cleaned:
        cleaned = fallback
    return cleaned[:80]


class MacroLibrary:
    """사용자 라이브러리 폴더(+ 프로그램에 포함된 예제 폴더) 관리."""

    def __init__(
        self,
        user_dir: str | os.PathLike | None = None,
        bundled_dir: str | os.PathLike | None = None,
    ):
        self.user_dir = Path(user_dir) if user_dir is not None else paths.user_macros_dir()
        self.bundled_dir = (
            Path(bundled_dir) if bundled_dir is not None else paths.bundled_data_dir() / "macros"
        )

    # ------------------------------------------------------------ 조회
    def _scan(self, folder: Path, source: str) -> list[LibraryEntry]:
        entries: list[LibraryEntry] = []
        if not folder.is_dir():
            return entries
        for path in sorted(folder.glob(f"*{EXTENSION}")):
            try:
                macro = MacroFileStore.load(path)
            except MacroFileError:
                continue
            entries.append(
                LibraryEntry(
                    name=macro.name,
                    description=macro.description,
                    source=source,
                    path=str(path),
                    action_count=len(macro.actions),
                    resolution=macro.resolution,
                )
            )
        return entries

    def list_entries(self) -> list[LibraryEntry]:
        """내 라이브러리 → 기본 예제 순으로 돌려준다."""
        return self._scan(self.user_dir, "user") + self._scan(self.bundled_dir, "example")

    # ------------------------------------------------------------ 쓰기
    def _is_inside_user_dir(self, path: Path) -> bool:
        try:
            path.resolve().relative_to(self.user_dir.resolve())
            return True
        except ValueError:
            return False

    def _unique_path(self, name: str) -> Path:
        base = sanitize_filename(name)
        candidate = self.user_dir / f"{base}{EXTENSION}"
        n = 2
        while candidate.exists():
            candidate = self.user_dir / f"{base} ({n}){EXTENSION}"
            n += 1
        return candidate

    def save_copy(self, macro: Macro, name: str | None = None) -> Path:
        """매크로를 내 라이브러리에 저장한다."""
        self.user_dir.mkdir(parents=True, exist_ok=True)
        copy = macro.clone()
        if name:
            copy.name = name
        target = self._unique_path(copy.name)
        return MacroFileStore.save(copy, target)

    def delete(self, path: str | os.PathLike) -> None:
        p = Path(path)
        if not self._is_inside_user_dir(p):
            raise MacroFileError("기본 예제나 프로그램에 포함된 매크로는 삭제할 수 없습니다.")
        try:
            p.unlink()
        except OSError as exc:
            raise MacroFileError(f"파일을 삭제하지 못했습니다: {exc}") from exc

    def rename(self, path: str | os.PathLike, new_name: str) -> Path:
        p = Path(path)
        if not self._is_inside_user_dir(p):
            raise MacroFileError("기본 예제는 이름을 바꿀 수 없습니다. 내 라이브러리에 복사한 뒤 바꿔 주세요.")
        macro = MacroFileStore.load(p)
        macro.name = new_name.strip() or macro.name
        target = p.with_name(sanitize_filename(macro.name) + EXTENSION)
        if target != p and target.exists():
            raise MacroFileError("같은 이름의 매크로가 이미 있습니다.")
        MacroFileStore.save(macro, target)
        if target != p:
            try:
                p.unlink()
            except OSError:
                pass
        return target

    def duplicate(self, path: str | os.PathLike) -> Path:
        macro = MacroFileStore.load(path)
        self.user_dir.mkdir(parents=True, exist_ok=True)
        target = self._unique_path(macro.name + " (복사본)")
        copy = macro.clone()
        copy.name = target.stem
        return MacroFileStore.save(copy, target)
