from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
from statistics import median
from typing import Sequence

from draft_displacement.lookup import HydrostaticPoint


MAX_PDF_PAGES = 50
_OCR_SCALE = 2.5
_NUMBER_TOKEN = re.compile(r"(?<![A-Za-z0-9])[-+]?\d[\d,]*(?:\.\d+)?")
_THOUSANDS_NUMBER = re.compile(r"^[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?$")
_MSVC_DLL_HANDLES = []


@dataclass(frozen=True, slots=True)
class OCRToken:
    text: str
    confidence: float
    box: tuple[tuple[float, float], ...]

    @property
    def center_x(self) -> float:
        return sum(point[0] for point in self.box) / len(self.box)

    @property
    def center_y(self) -> float:
        return sum(point[1] for point in self.box) / len(self.box)

    @property
    def height(self) -> float:
        return max(point[1] for point in self.box) - min(
            point[1] for point in self.box
        )


@dataclass(frozen=True, slots=True)
class PDFPageText:
    page_number: int
    text: str
    used_ocr: bool
    tokens: tuple[OCRToken, ...] = ()

    def as_records(self) -> list[dict[str, str | int]]:
        if self.tokens:
            return [
                {
                    "페이지": self.page_number,
                    "인식 텍스트": token.text,
                    "OCR 신뢰도": f"{token.confidence:.1%}",
                }
                for token in self.tokens
            ]
        return [
            {"페이지": self.page_number, "인식 텍스트": line, "OCR 신뢰도": "원문 텍스트"}
            for line in self.text.splitlines()
            if line.strip()
        ]


@dataclass(frozen=True, slots=True)
class UploadedPDF:
    filename: str
    pages: tuple[PDFPageText, ...]
    hydrostatic_points: tuple[HydrostaticPoint, ...] | None

    @property
    def ocr_used(self) -> bool:
        return any(page.used_ocr for page in self.pages)

    def as_records(self) -> list[dict[str, str | int]]:
        return [record for page in self.pages for record in page.as_records()]


def read_uploaded_pdf(
    filename: str,
    content: bytes,
    *,
    force_ocr: bool = False,
) -> UploadedPDF:
    try:
        import pypdfium2 as pdfium

        document = pdfium.PdfDocument(content)
    except Exception as error:
        raise ValueError("유효한 PDF 파일이 아닙니다.") from error

    try:
        page_count = len(document)
        if page_count == 0:
            raise ValueError("PDF 파일에 페이지가 없습니다.")
        if page_count > MAX_PDF_PAGES:
            raise ValueError(f"한 번에 처리할 수 있는 PDF는 {MAX_PDF_PAGES}페이지까지입니다.")

        pages: list[PDFPageText] = []
        for index, page in enumerate(document, start=1):
            native_text = page.get_textpage().get_text_range()
            needs_ocr = force_ocr or _text_needs_ocr(native_text)
            if needs_ocr:
                try:
                    image = _render_page_for_ocr(page)
                    tokens = _run_ocr(image)
                except Exception as error:
                    raise ValueError(
                        "PDF OCR 처리에 실패했습니다. 인터넷 연결을 확인하고 앱을 다시 실행해 주세요. "
                        f"상세 정보: {error}"
                    ) from error
                text = _tokens_to_text(tokens)
                pages.append(PDFPageText(index, text, True, tokens))
            else:
                pages.append(PDFPageText(index, native_text, False))
    finally:
        document.close()

    table_candidates = [
        _points_from_ocr_tokens(page.tokens) if page.used_ocr else _points_from_native_text(page.text)
        for page in pages
    ]
    usable_tables = [points for points in table_candidates if points]
    points = max(usable_tables, key=len) if usable_tables else None
    return UploadedPDF(filename, tuple(pages), points)


def _text_needs_ocr(text: str) -> bool:
    normalized = text.strip()
    number_count = len(_NUMBER_TOKEN.findall(normalized))
    if number_count >= 2 and _contains_table_headers(normalized):
        return False
    return len(normalized) < 40 or number_count < 2


def _render_page_for_ocr(page):
    import numpy as np

    bitmap = page.render(scale=_OCR_SCALE)
    rgb_image = np.asarray(bitmap.to_pil().convert("RGB"))
    return rgb_image[:, :, ::-1].copy()


def _run_ocr(image) -> tuple[OCRToken, ...]:
    if os.name == "nt":
        scripts_directory = Path(sys.prefix) / "Scripts"
        if scripts_directory.is_dir() and not _MSVC_DLL_HANDLES:
            _MSVC_DLL_HANDLES.append(os.add_dll_directory(str(scripts_directory)))

    from rapidocr import EngineType, ModelType, OCRVersion, RapidOCR

    result = _get_ocr_engine(RapidOCR, EngineType, ModelType, OCRVersion)(image)
    if result is None or result.boxes is None or not result.txts:
        return ()

    tokens: list[OCRToken] = []
    for box, text, confidence in zip(result.boxes, result.txts, result.scores):
        try:
            points = tuple((float(point[0]), float(point[1])) for point in box)
            score = float(confidence)
        except (TypeError, ValueError, IndexError):
            continue
        if text and points:
            tokens.append(OCRToken(str(text), score, points))
    return tuple(tokens)


@lru_cache(maxsize=1)
def _get_ocr_engine(rapid_ocr, engine_type, model_type, ocr_version):
    params = {
        "Det.engine_type": engine_type.ONNXRUNTIME,
        "Det.model_type": model_type.MOBILE,
        "Det.ocr_version": ocr_version.PPOCRV5,
        "Rec.engine_type": engine_type.ONNXRUNTIME,
        "Rec.model_type": model_type.MOBILE,
        "Rec.ocr_version": ocr_version.PPOCRV5,
        "Rec.lang_type": "korean",
    }
    return rapid_ocr(params=params)


def _tokens_to_text(tokens: Sequence[OCRToken]) -> str:
    return "\n".join(
        "  ".join(token.text for token in sorted(line, key=lambda item: item.center_x))
        for line in _group_tokens_into_lines(tokens)
    )


def _group_tokens_into_lines(
    tokens: Sequence[OCRToken],
) -> list[list[OCRToken]]:
    if not tokens:
        return []
    typical_height = median(max(token.height, 1.0) for token in tokens)
    line_tolerance = max(4.0, typical_height * 0.72)
    sorted_tokens = sorted(tokens, key=lambda token: (token.center_y, token.center_x))
    lines: list[list[OCRToken]] = []
    for token in sorted_tokens:
        if not lines:
            lines.append([token])
            continue
        line = lines[-1]
        line_center = median(item.center_y for item in line)
        if abs(token.center_y - line_center) <= line_tolerance:
            line.append(token)
        else:
            lines.append([token])
    return lines


def _points_from_ocr_tokens(
    tokens: Sequence[OCRToken],
) -> tuple[HydrostaticPoint, ...] | None:
    lines = _group_tokens_into_lines(tokens)
    header_line_index = None
    draft_header = None
    displacement_header = None
    typical_height = median(max(token.height, 1.0) for token in tokens) if tokens else 1.0

    for index, line in enumerate(lines):
        draft_header = next((token for token in line if _is_draft_header(token.text)), None)
        displacement_header = next(
            (token for token in line if _is_displacement_header(token.text)), None
        )
        if draft_header is not None and displacement_header is not None:
            header_line_index = index
            break
    if header_line_index is None or draft_header is None or displacement_header is None:
        return None

    draft_x = draft_header.center_x
    displacement_x = displacement_header.center_x
    column_tolerance = max(
        typical_height * 1.8,
        min(abs(displacement_x - draft_x) * 0.25, typical_height * 3.0),
    )
    points: list[HydrostaticPoint] = []
    for line in lines[header_line_index + 1 :]:
        line_y = median(token.center_y for token in line)
        if line_y <= draft_header.center_y + typical_height:
            continue
        numeric_tokens = [token for token in line if _is_numeric_token(token.text)]
        draft_token = _closest_column_token(numeric_tokens, draft_x, column_tolerance)
        displacement_token = _closest_column_token(
            numeric_tokens, displacement_x, column_tolerance
        )
        if draft_token is None or displacement_token is None:
            continue
        try:
            draft = _decimal_from_ocr(draft_token.text, is_draft=True)
            displacement = _decimal_from_ocr(displacement_token.text, is_draft=False)
        except InvalidOperation:
            continue
        if draft <= 0 or displacement <= 0:
            continue
        points.append(HydrostaticPoint(draft, displacement))
    return _validate_points(points)


def _closest_column_token(
    tokens: Sequence[OCRToken], target_x: float, tolerance: float
) -> OCRToken | None:
    candidates = [
        token for token in tokens if abs(token.center_x - target_x) <= tolerance
    ]
    return min(candidates, key=lambda token: abs(token.center_x - target_x), default=None)


def _points_from_native_text(text: str) -> tuple[HydrostaticPoint, ...] | None:
    lines = text.splitlines()
    header_seen = False
    points: list[HydrostaticPoint] = []
    for line in lines:
        if _contains_table_headers(line):
            header_seen = True
            continue
        if not header_seen:
            continue
        values = _NUMBER_TOKEN.findall(line)
        if len(values) < 2:
            continue
        draft_text = values[0]
        displacement_text = values[2] if len(values) >= 3 else values[1]
        try:
            points.append(
                HydrostaticPoint(
                    _decimal_from_ocr(draft_text, is_draft=True),
                    _decimal_from_ocr(displacement_text, is_draft=False),
                )
            )
        except InvalidOperation:
            continue
    return _validate_points(points)


def _contains_table_headers(text: str) -> bool:
    normalized = _normalize_header(text)
    has_draft = "draft" in normalized or "draught" in normalized or "흘수" in normalized
    has_displacement = (
        "disp" in normalized or "displacement" in normalized or "배수량" in normalized
    )
    return has_draft and has_displacement


def _is_draft_header(text: str) -> bool:
    normalized = _normalize_header(text)
    return normalized.startswith("흘수") or SequenceMatcher(
        None, normalized, "draft"
    ).ratio() >= 0.72 or "draught" in normalized


def _is_displacement_header(text: str) -> bool:
    normalized = _normalize_header(text)
    return normalized.startswith("배수량") or "disp" in normalized or "displacement" in normalized


def _normalize_header(text: str) -> str:
    return re.sub(r"[^a-z가-힣]", "", text.lower())


def _is_numeric_token(text: str) -> bool:
    return _NUMBER_TOKEN.fullmatch(text.strip()) is not None


def _decimal_from_ocr(value: str, *, is_draft: bool) -> Decimal:
    text = value.strip().replace(" ", "")
    if is_draft and re.fullmatch(r"\d{1,2},\d{3}", text):
        text = text.replace(",", ".")
    elif _THOUSANDS_NUMBER.fullmatch(text):
        text = text.replace(",", "")
    number = Decimal(text)
    if not number.is_finite():
        raise InvalidOperation
    return number


def _validate_points(
    points: Sequence[HydrostaticPoint],
) -> tuple[HydrostaticPoint, ...] | None:
    if len(points) < 2:
        return None
    if any(left.draft >= right.draft for left, right in zip(points, points[1:])):
        return None
    if any(
        left.displacement >= right.displacement
        for left, right in zip(points, points[1:])
    ):
        return None
    return tuple(points)
