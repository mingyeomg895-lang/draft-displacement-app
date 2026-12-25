from decimal import Decimal
from pathlib import Path

import streamlit as st

from draft_displacement.excel_export import build_lookup_workbook
from draft_displacement.hull_model import (
    build_hydrostatic_equivalent_hull,
    export_hull_dxf,
)
from draft_displacement.interpretation_export import build_interpreted_workbook
from draft_displacement.lookup import lookup_displacement
from draft_displacement.pdf_upload import UploadedPDF, read_uploaded_pdf
from draft_displacement.table import load_hydrostatic_table
from draft_displacement.uploaded_file import (
    list_excel_sheets,
    read_uploaded_table,
)


PROJECT_DIR = Path(__file__).resolve().parent
DATA_PATH = PROJECT_DIR / "data" / "hydrostatic_table.csv"
WORKBOOK_PATH = PROJECT_DIR / "outputs" / "hydrostatic_lookup.xlsx"
INTERPRETED_WORKBOOK_PATH = PROJECT_DIR / "outputs" / "hydrostatic_lookup_interpreted.xlsx"
HULL_DXF_PATH = PROJECT_DIR / "outputs" / "hydrostatic_equivalent_hull.dxf"


@st.cache_data
def _load_table():
    return load_hydrostatic_table(DATA_PATH)


@st.cache_data(show_spinner=False)
def _read_pdf_upload(filename: str, content: bytes, force_ocr: bool):
    return read_uploaded_pdf(filename, content, force_ocr=force_ocr)


@st.cache_data
def _workbook_bytes():
    if not WORKBOOK_PATH.exists():
        build_lookup_workbook(_load_table(), WORKBOOK_PATH)
    return WORKBOOK_PATH.read_bytes()


@st.cache_data
def _interpreted_workbook_bytes():
    if not INTERPRETED_WORKBOOK_PATH.exists():
        build_interpreted_workbook(_load_table(), INTERPRETED_WORKBOOK_PATH)
    return INTERPRETED_WORKBOOK_PATH.read_bytes()


@st.cache_data
def _hull_dxf_bytes():
    if not HULL_DXF_PATH.exists():
        hull = build_hydrostatic_equivalent_hull(_load_table())
        export_hull_dxf(hull, HULL_DXF_PATH)
    return HULL_DXF_PATH.read_bytes()


def main() -> None:
    st.set_page_config(page_title="흘수별 배수량 조회", page_icon="⚓", layout="centered")
    table = _load_table()
    table_source = "built_in"
    uploaded_preview = None
    uploaded_file_name = None

    st.title("과제 5. 흘수별 배수량 조회")
    st.caption("기본 정수력표는 Trim = 0입니다. PDF·한글 Excel·CSV 업로드도 지원합니다.")

    with st.sidebar:
        st.header("조회 조건")
        st.write("기본 조건: Trim = 0")
        st.write("기본 표 범위: 3.000–9.000 m")
        st.caption("정확한 행은 원문값, 중간 흘수는 선형 보간값을 사용합니다.")

        st.header("파일 추가 및 수치 추출")
        st.caption("지원: PDF(텍스트/스캔 OCR), XLS/XLSX/XLSM(한글 열 이름), CSV")
        st.caption("HWP/HWPX, XLSB 파일은 아직 지원하지 않습니다.")
        st.caption("PDF OCR은 이 PC에서 처리하며, 첫 사용 시 OCR 모델 다운로드가 필요합니다.")
        st.caption("공개 링크 업로드 제한: 파일당 최대 20MB")
        uploaded_file = st.file_uploader(
            "PDF 또는 Excel/CSV 파일",
            type=["pdf", "xls", "xlsx", "xlsm", "csv"],
            key="numeric_file_upload",
            max_upload_size=20,
        )
        if uploaded_file is not None:
            content = uploaded_file.getvalue()
            extension = Path(uploaded_file.name).suffix.lower()
            try:
                if extension == ".pdf":
                    force_ocr = st.checkbox(
                        "텍스트 PDF도 전체 OCR 실행",
                        value=False,
                        help="표가 이미지로 삽입된 PDF에서 사용하세요.",
                        key=f"force_pdf_ocr_{uploaded_file.name}",
                    )
                    with st.spinner("PDF 텍스트와 수치를 분석 중입니다. 첫 OCR은 모델을 다운로드합니다."):
                        uploaded_preview = _read_pdf_upload(
                            uploaded_file.name,
                            content,
                            force_ocr,
                        )
                    uploaded_file_name = uploaded_file.name
                    if uploaded_preview.hydrostatic_points:
                        st.success(
                            f"PDF에서 DRAFT/DISP {len(uploaded_preview.hydrostatic_points)}개 행을 찾았습니다."
                        )
                        if uploaded_preview.ocr_used:
                            st.warning("OCR 인식에는 오차가 있을 수 있으니 원본 PDF와 수치를 대조하세요.")
                        if st.checkbox(
                            "PDF에서 인식한 DRAFT/DISP로 조회",
                            value=not uploaded_preview.ocr_used,
                            key=f"use_pdf_table_{uploaded_file.name}",
                        ):
                            table = uploaded_preview.hydrostatic_points
                            table_source = uploaded_file.name
                    else:
                        st.info("텍스트는 추출했지만 DRAFT/DISP 표를 자동으로 찾지 못했습니다.")
                elif extension in {".xls", ".xlsx", ".xlsm"}:
                    sheet_name = None
                    sheet_names = list_excel_sheets(content, uploaded_file.name)
                    if len(sheet_names) > 1:
                        default_sheet = (
                            "Hydrostatic Data"
                            if "Hydrostatic Data" in sheet_names
                            else sheet_names[0]
                        )
                        sheet_name = st.selectbox(
                            "Excel 시트 선택",
                            sheet_names,
                            index=sheet_names.index(default_sheet),
                            key=f"upload_sheet_{uploaded_file.name}",
                        )
                    elif sheet_names:
                        sheet_name = sheet_names[0]
                    uploaded_preview = read_uploaded_table(
                        uploaded_file.name,
                        content,
                        sheet_name=sheet_name,
                    )
                    uploaded_file_name = uploaded_file.name
                    try:
                        uploaded_points = uploaded_preview.hydrostatic_points()
                    except ValueError as error:
                        st.warning(f"파일은 미리보기하지만 조회표로 쓸 수 없습니다: {error}")
                    else:
                        if uploaded_points is None:
                            st.info("DRAFT/DISP 또는 흘수/배수량 열을 찾지 못해 기본 정수력표로 조회합니다.")
                        elif st.checkbox(
                            "업로드 파일의 DRAFT/DISP로 조회",
                            value=True,
                            key=f"use_uploaded_table_{uploaded_file.name}",
                        ):
                            table = uploaded_points
                            table_source = uploaded_file.name
                else:
                    uploaded_preview = read_uploaded_table(
                        uploaded_file.name,
                        content,
                    )
                    uploaded_file_name = uploaded_file.name
                    try:
                        uploaded_points = uploaded_preview.hydrostatic_points()
                    except ValueError as error:
                        st.warning(f"파일은 미리보기하지만 조회표로 쓸 수 없습니다: {error}")
                    else:
                        if uploaded_points is not None and st.checkbox(
                            "업로드 파일의 DRAFT/DISP로 조회",
                            value=True,
                            key=f"use_uploaded_table_{uploaded_file.name}",
                        ):
                            table = uploaded_points
                            table_source = uploaded_file.name
            except (UnicodeDecodeError, ValueError, OSError) as error:
                st.error(f"파일을 읽을 수 없습니다: {error}")

    st.info(
        f"유효 흘수 범위: {table[0].draft:.3f}–{table[-1].draft:.3f} m. "
        + ("표 범위 밖 값은 외삽하지 않습니다." if table_source == "built_in" else f"조회 소스: {table_source} · 범위 밖 외삽 안 함.")
    )

    st.subheader("1. 흘수 입력")
    draft = st.number_input(
        "흘수 (DRAFT, m)",
        value=float(table[0].draft) if table_source != "built_in" else 6.5,
        step=0.01,
        format="%.3f",
        help="정수력표 행 사이의 값은 선형 보간합니다.",
        key=f"draft_input_{table_source}",
    )

    st.subheader("2. 배수량 결과")
    try:
        result = lookup_displacement(Decimal(str(draft)), table)
    except ValueError as error:
        st.error(str(error))
    else:
        st.metric("배수량 (DISP)", f"{result.displacement:,.1f} t")
        if result.method == "table":
            st.caption("표에 있는 흘수와 일치하는 값입니다.")
        else:
            ratio = (result.draft - result.lower.draft) / (
                result.upper.draft - result.lower.draft
            )
            st.caption(
                "선형 보간: "
                f"{result.lower.draft:.3f} m ({result.lower.displacement:,.1f} t) ~ "
                f"{result.upper.draft:.3f} m ({result.upper.displacement:,.1f} t), "
                f"구간 비율 {ratio * 100:.1f}%"
            )
            st.caption("계산식: DISP = 낮은 행 DISP + 구간 비율 × (높은 행 DISP − 낮은 행 DISP)")

    if uploaded_preview is not None:
        if isinstance(uploaded_preview, UploadedPDF):
            with st.expander(f"PDF 추출 결과 · {uploaded_file_name}", expanded=True):
                if uploaded_preview.ocr_used:
                    st.warning("스캔 페이지는 OCR 결과입니다. 숫자 오인식 여부를 원본 PDF와 확인하세요.")
                for page in uploaded_preview.pages:
                    page_label = "OCR" if page.used_ocr else "텍스트"
                    with st.expander(f"{page.page_number}페이지 · {page_label}"):
                        st.code(page.text or "추출된 텍스트가 없습니다.")
                        if page.tokens:
                            st.dataframe(page.as_records(), hide_index=True, width="stretch")
                if uploaded_preview.hydrostatic_points:
                    st.caption("DRAFT/DISP로 인식된 행입니다. OCR 결과는 원문과 대조 후 사용하세요.")
                    st.dataframe(
                        [
                            {
                                "DRAFT (m)": str(point.draft),
                                "DISP (t)": str(point.displacement),
                            }
                            for point in uploaded_preview.hydrostatic_points
                        ],
                        hide_index=True,
                        width="stretch",
                    )
        else:
            with st.expander(f"업로드 파일 원본값 보기 · {uploaded_file_name}", expanded=True):
                st.caption("CSV 원문 문자열 또는 Excel 셀 표시 숫자를 유지합니다.")
                st.dataframe(uploaded_preview.as_records(), hide_index=True, width="stretch")

    with st.expander("정수력표 원본 데이터 보기"):
        st.dataframe(
            {
                "DRAFT (m)": [str(point.draft) for point in table],
                "DISP (t)": [str(point.displacement) for point in table],
            },
            hide_index=True,
            width="stretch",
        )

    with st.expander("추가 자료 다운로드"):
        st.download_button(
            label="Excel 양식 다운로드",
            data=_workbook_bytes(),
            file_name="hydrostatic_lookup.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        st.download_button(
            label="초보자 해석본 다운로드",
            data=_interpreted_workbook_bytes(),
            file_name="hydrostatic_lookup_interpreted.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        st.caption(
            "개념 DXF는 정수력표에 맞춘 단순 선체이며, 제작·복원성 승인용 선형이나 HCAD .DAB 파일이 아닙니다."
        )
        st.download_button(
            label="개념 선체 DXF 다운로드",
            data=_hull_dxf_bytes(),
            file_name="hydrostatic_equivalent_hull.dxf",
            mime="application/dxf",
        )

    st.caption("자료: hydrostatic-table-sample.pdf · DRAFT(m), DISP(t)")


if __name__ == "__main__":
    main()
