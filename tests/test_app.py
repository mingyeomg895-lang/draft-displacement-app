from pathlib import Path

from streamlit.testing.v1 import AppTest


APP = Path(__file__).parents[1] / "app.py"


def test_web_app_shows_exact_table_result_and_excel_download():
    app = AppTest.from_file(str(APP)).run(timeout=30)

    assert not app.exception
    assert app.title[0].value == "과제 5. 흘수별 배수량 조회"
    assert app.number_input[0].label == "흘수 (DRAFT, m)"
    assert any("Trim = 0" in item.value for item in app.caption)
    assert any("3.000–9.000 m" in item.value for item in app.info)
    assert app.metric[0].value == "10,583.5 t"
    assert any("Excel 양식 다운로드" in button.label for button in app.download_button)
    assert any("초보자 해석본 다운로드" in button.label for button in app.download_button)
    assert any("개념 선체 DXF 다운로드" in button.label for button in app.download_button)


def test_web_app_updates_result_for_intermediate_draft():
    app = AppTest.from_file(str(APP)).run(timeout=30)
    app.number_input[0].set_value(6.55).run(timeout=30)

    assert not app.exception
    assert app.metric[0].value == "10,675.8 t"
    assert any("선형 보간" in item.value for item in app.caption)


def test_uploaded_korean_xls_uses_korean_columns_for_lookup():
    app = AppTest.from_file(str(APP)).run(timeout=30)
    path = Path(__file__).parent / "fixtures" / "korean_hydrostatic.xls"
    uploaded = (path.name, path.read_bytes(), "application/vnd.ms-excel")

    app.file_uploader[0].set_value(uploaded).run(timeout=30)

    assert not app.exception
    assert app.metric[0].value == "4,306.4 t"
    previews = "\n".join(str(frame.value) for frame in app.dataframe)
    assert "흘수 (m)" in previews
    assert "3.000" in previews


def test_uploaded_csv_values_are_previewed_without_numeric_rounding():
    app = AppTest.from_file(str(APP)).run(timeout=30)
    uploaded = (
        "custom-table.csv",
        b"DRAFT (m),DISP (t)\n3.000,4306.4\n3.100,4474.0\n",
        "text/csv",
    )

    app.file_uploader[0].set_value(uploaded).run(timeout=30)

    assert not app.exception
    previews = "\n".join(str(frame.value) for frame in app.dataframe)
    assert "3.000" in previews
    assert "4306.4" in previews
