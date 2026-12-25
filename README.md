# 흘수별 배수량 조회 웹 앱

과제 5를 위한 Python/Streamlit 웹 앱입니다. 제공된 `hydrostatic-table-sample.pdf`에서 DRAFT(m)와 DISP(t) 61개 행을 추출해 사용합니다. 원본 PDF는 기밀 고지가 포함되어 있어 프로젝트에 복사하지 않았습니다.

## 기능

- 흘수(m) 입력 후 배수량(t) 조회
- 표에 있는 흘수는 원문 값을 반환
- 표 사이 값은 인접한 두 행 사이에서 선형 보간하고 0.1 t 단위로 표시
- 정수력표 범위 `3.000–9.000 m` 밖은 외삽하지 않고 오류로 안내
- CSV, 구형 Excel `.xls`, Excel `.xlsx`/`.xlsm`에서 원본 숫자 표현을 유지해 미리보기
- 한글 열 제목 `흘수`/`배수량` 또는 영문 `DRAFT`/`DISP` 인식
- PDF의 내장 텍스트 추출 및 스캔 페이지 로컬 OCR
- PDF에서 DRAFT/DISP 열을 찾으면 인식값 검토 후 해당 표로 조회 가능
- Excel 시트 선택, 기본 조회 Excel 양식 및 각 수치 해설본 다운로드
- DRAFT/DISP 곡선에 맞춘 단순 개념 선체의 3D DXF 다운로드

정수력표는 과제 설명의 **Trim = 0** 조건을 사용합니다. 별도의 Excel 양식 파일은 첨부되지 않아, 과제 요구사항에 맞춘 입력 시트와 데이터 시트를 새로 구성했습니다.
업로드는 `.pdf`, `.xls`, `.xlsx`, `.xlsm`, `.csv` 형식을 지원합니다. 스캔 PDF는 로컬 OCR 모델을 사용하며, 첫 OCR 시 인터넷을 통해 모델을 내려받습니다. PDF는 최대 50페이지까지 처리합니다. OCR 인식값은 원본과 대조한 뒤 조회에 사용하세요. HWP/HWPX, XLSB 형식은 현재 지원하지 않습니다.

DXF 선체는 LPP 92 m·형폭 21.8 m 제원과 흘수별 배수량 곡선을 이용한 단순 개념 모델입니다. 0.1 m 표 행에서 계산 배수량을 맞추지만, 선체 선형을 복원한 제작용 모델은 아니며 HCAD 고유 `.DAB` 형식도 아닙니다. HCAD에서 DXF 가져오기는 별도 확인이 필요합니다.

## 실행

Windows에서는 `Run_App.bat`을 더블클릭하면 로컬 웹 앱이 실행되고 브라우저에서 열립니다. 의존성이 없으면 가상환경을 만들고 설치를 시도합니다. Downloads에 만든 `흘수별_배수량_조회_앱_실행.bat`도 같은 실행기입니다.

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -e ".[dev]"
.venv/Scripts/streamlit.exe run app.py
```

브라우저에서 Streamlit이 출력하는 로컬 주소를 엽니다.

## 테스트 및 Excel 생성

```bash
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe generate_excel.py
.venv/Scripts/python.exe generate_cad.py
```

생성 파일:

- `outputs/hydrostatic_lookup.xlsx` — 입력 양식 및 원본 데이터
- `outputs/hydrostatic_lookup_interpreted.xlsx` — 초보자 해설, 61개 행별 증가량 해석, 선박 제원 해설 포함
- `outputs/hydrostatic_equivalent_hull.dxf` — DXF 3DFACE 기반 개념 선체 모델

## 파일 구성

- `app.py` — 웹 앱
- `draft_displacement/lookup.py` — 정확 조회, 선형 보간, 범위 검사
- `draft_displacement/table.py` — CSV 로드 및 데이터 검증
- `draft_displacement/excel_export.py` — 기본 Excel 조회 양식 생성
- `draft_displacement/interpretation_export.py` — 초보자용 행별 수치 해설본 생성
- `draft_displacement/hull_model.py` — 정수력표 기반 개념 선체 및 DXF 생성
- `draft_displacement/uploaded_file.py` — CSV/Excel 원본 값 미리보기, 한글·영문 열 이름 탐지, 정수력표 읽기
- `draft_displacement/pdf_upload.py` — PDF 텍스트 추출, 스캔 OCR, DRAFT/DISP 행 인식
- `generate_cad.py` — DXF 모델 생성 명령
- `data/hydrostatic_table.csv` — DRAFT/DISP 원문 데이터
- `outputs/` — 생성된 Excel 파일
