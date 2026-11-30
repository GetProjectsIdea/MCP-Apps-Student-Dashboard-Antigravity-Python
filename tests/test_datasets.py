import pytest

from classdash_mcp.datasets import BUNDLED_DIR, DatasetError, DatasetLibrary, parse_csv
from conftest import SMALL_CSV


def test_parse_small_csv():
    ds = parse_csv(SMALL_CSV, "small")
    assert ds.subjects == ["Maths", "Physics"]
    assert [s.roll for s in ds.students] == ["R1", "R2", "R3", "R4"]
    assert ds.students[1].marks["Physics"] is None  # "AB" means absent
    assert ds.marks_for("Physics") == [40.0, 72.0, 39.0]


def test_blank_cell_and_bom_and_blank_lines():
    ds = parse_csv("\ufeffroll,name,DBMS\nA1,X,\n\nA2,Y,50\n", "b")
    assert ds.students[0].marks["DBMS"] is None and len(ds.students) == 2


@pytest.mark.parametrize(
    "text, msg",
    [
        ("", "empty"),
        ("id,name,Maths\n1,A,50\n", "header must start"),
        ("roll,name\n1,A\n", "header must start"),
        ("roll,name,Maths,Maths\n1,A,1,2\n", "unique"),
        ("roll,name,Maths\n1,A,fifty\n", "not a number"),
        ("roll,name,Maths\n1,A,101\n", "outside 0-100"),
        ("roll,name,Maths\n1,A,-1\n", "outside 0-100"),
        ("roll,name,Maths\n1,A,50\n1,B,60\n", "duplicate roll"),
        ("roll,name,Maths\n1,A\n", "expected 3 cells"),
        ("roll,name,Maths\n,A,50\n", "roll and name are required"),
        ("roll,name,Maths\n", "no student rows"),
    ],
)
def test_invalid_csv_is_rejected(text, msg):
    with pytest.raises(DatasetError, match=msg):
        parse_csv(text, "bad")


def test_too_many_subjects():
    header = "roll,name," + ",".join(f"S{i}" for i in range(21))
    with pytest.raises(DatasetError, match="too many subject"):
        parse_csv(header + "\n", "wide")


def test_bundled_datasets_load():
    lib = DatasetLibrary()
    assert {"cse-sem5-sample", "mca-sem2-sample"} <= set(lib.names())
    cse = lib.load("cse-sem5-sample")
    assert len(cse.students) == 48 and len(cse.subjects) == 5
    assert BUNDLED_DIR.is_dir()


@pytest.mark.parametrize("name", ["../secrets", "a/b", "/etc/passwd", "", "..", "x.csv/../y", "name with space", "-x"])
def test_names_cannot_be_paths(name):
    with pytest.raises(DatasetError, match="invalid dataset name"):
        DatasetLibrary().path_for(name)


def test_missing_dataset_lists_available():
    with pytest.raises(DatasetError, match="not found; available: .*cse-sem5-sample"):
        DatasetLibrary().load("nope")


def test_user_dir_overrides_bundled(tmp_path):
    (tmp_path / "cse-sem5-sample.csv").write_text(SMALL_CSV)
    (tmp_path / "my-class.csv").write_text(SMALL_CSV)
    (tmp_path / "bad name.csv").write_text(SMALL_CSV)
    lib = DatasetLibrary(tmp_path)
    assert lib.names()[:2] == ["cse-sem5-sample", "my-class"]
    assert "bad name" not in lib.names()
    assert len(lib.load("cse-sem5-sample").students) == 4


def test_user_dir_only(tmp_path):
    lib = DatasetLibrary(tmp_path, include_bundled=False)
    assert lib.names() == []
    with pytest.raises(DatasetError, match="available: none"):
        lib.load("cse-sem5-sample")
