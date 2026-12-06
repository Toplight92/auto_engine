import pytest

from app.core.data_ingestion import load_csv_records, load_json_records


def test_csv_ingestion_infers_basic_types_and_preserves_identifiers():
    records = load_csv_records(
        "name,visits,rate,active,postal_code,notes\n"
        "Lagos,12,1.5,true,00123,\n"
        "Abuja,20,2.25,false,90010,  reviewed  \n"
    )
    assert records == [
        {
            "name": "Lagos",
            "visits": 12,
            "rate": 1.5,
            "active": True,
            "postal_code": "00123",
            "notes": None,
        },
        {
            "name": "Abuja",
            "visits": 20,
            "rate": 2.25,
            "active": False,
            "postal_code": "90010",
            "notes": "reviewed",
        },
    ]


def test_csv_ingestion_supports_utf8_bom_bytes():
    records = load_csv_records("\ufeffregion,sales\nLagos,100".encode("utf-8"))
    assert records == [{"region": "Lagos", "sales": 100}]


@pytest.mark.parametrize(
    "content",
    [
        "",
        "name,,sales\nA,1,2",
        "name, name\nA,B",
        "name,sales\nA,1,extra",
    ],
)
def test_csv_ingestion_rejects_invalid_structure(content):
    with pytest.raises(ValueError):
        load_csv_records(content)


def test_csv_ingestion_enforces_row_and_byte_limits():
    with pytest.raises(ValueError, match="row limit"):
        load_csv_records("value\n1\n2\n", max_rows=1)
    with pytest.raises(ValueError, match="size limit"):
        load_csv_records("value\n12345", max_bytes=5)


def test_json_ingestion_requires_an_array_of_objects():
    assert load_json_records('[{"region":"Lagos","sales":100}]') == [
        {"region": "Lagos", "sales": 100}
    ]
    with pytest.raises(ValueError, match="array of objects"):
        load_json_records('{"region":"Lagos"}')
    with pytest.raises(ValueError, match="Every JSON dataset row"):
        load_json_records('[{"sales":1}, 2]')


def test_json_ingestion_enforces_limits_and_utf8():
    with pytest.raises(ValueError, match="row limit"):
        load_json_records('[{"x":1},{"x":2}]', max_rows=1)
    with pytest.raises(ValueError, match="UTF-8"):
        load_json_records(b"\xff")



def test_xlsx_ingestion_reads_sheet_and_preserves_identifier_formats():
    from io import BytesIO
    from openpyxl import Workbook

    from app.core.data_ingestion import load_xlsx_records

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Sales"
    sheet.append(["postal_code", "sales", "period"])
    sheet.append([123, 100, "2025-01-01"])
    sheet["A2"].number_format = "00000"
    sheet.append([90010, 150, "2025-02-01"])
    output = BytesIO()
    workbook.save(output)

    records = load_xlsx_records(output.getvalue(), sheet_name="Sales")
    assert records == [
        {"postal_code": "00123", "sales": 100, "period": "2025-01-01"},
        {"postal_code": "90010", "sales": 150, "period": "2025-02-01"},
    ]


def test_xlsx_ingestion_validates_sheet_and_limits():
    from io import BytesIO
    from openpyxl import Workbook

    from app.core.data_ingestion import load_xlsx_records

    workbook = Workbook()
    workbook.active.append(["sales"])
    workbook.active.append([100])
    output = BytesIO()
    workbook.save(output)
    content = output.getvalue()

    with pytest.raises(ValueError, match="Worksheet not found"):
        load_xlsx_records(content, sheet_name="Missing")
    with pytest.raises(ValueError, match="size limit"):
        load_xlsx_records(content, max_bytes=10)
