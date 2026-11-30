import pytest

from classdash_mcp.datasets import DatasetError, DatasetLibrary, parse_csv
from classdash_mcp.stats import class_overview, grade_for, histogram, overview_text, subject_stats, subject_text
from conftest import SMALL_CSV


@pytest.fixture
def small():
    return parse_csv(SMALL_CSV, "small")


@pytest.mark.parametrize("mark, grade", [(100, "O"), (90, "O"), (89.9, "A+"), (80, "A+"), (70, "A"), (60, "B+"), (50, "B"), (40, "C"), (39.5, "F"), (0, "F")])
def test_grade_bands(mark, grade):
    assert grade_for(mark) == grade


def test_grade_respects_custom_pass_mark():
    assert grade_for(45, pass_mark=50) == "F"
    assert grade_for(35, pass_mark=30) == "C"


def test_histogram_bins_cover_0_to_100():
    bins = histogram([0, 9, 9.5, 10, 55, 99.5, 100])
    assert len(bins) == 10 and bins[0]["label"] == "0-9" and bins[-1]["label"] == "90-100"
    assert sum(b["count"] for b in bins) == 7
    assert bins[0]["count"] == 3 and bins[9]["count"] == 2


def test_subject_stats_known_values(small):
    st = subject_stats(small, "Maths")
    assert st["mean"] == 57.5 and st["median"] == 50.0 and st["min"] == 35 and st["max"] == 95
    assert st["passed"] == 3 and st["pass_rate"] == 75.0
    assert st["grades"]["O"] == 1 and st["grades"]["F"] == 1 and st["grades"]["C"] == 1
    assert [t["name"] for t in st["toppers"]][:2] == ["Asha", "Chitra"]
    assert st["at_risk"] == [{"roll": "R2", "name": "Bala", "mark": 35.0}]


def test_absent_students_are_not_counted(small):
    st = subject_stats(small, "Physics")
    assert st["appeared"] == 3 and st["absent"] == 1
    assert st["at_risk"][0]["name"] == "Dev" and st["pass_rate"] == pytest.approx(66.7)


def test_pass_mark_changes_results(small):
    assert subject_stats(small, "Maths", pass_mark=60)["passed"] == 2
    assert subject_stats(small, "Maths", pass_mark=30)["passed"] == 4


@pytest.mark.parametrize("bad", [-1, 101, "abc", None])
def test_invalid_pass_mark(small, bad):
    with pytest.raises(DatasetError, match="pass_mark"):
        subject_stats(small, "Maths", pass_mark=bad)


def test_unknown_subject(small):
    with pytest.raises(DatasetError, match="unknown subject 'Chemistry'"):
        subject_stats(small, "Chemistry")


def test_class_overview(small):
    ov = class_overview(small)
    assert ov["students"] == 4 and ov["subjects"] == ["Maths", "Physics"]
    assert ov["toppers"][0]["name"] == "Asha"
    backlog_names = {t["name"] for t in ov["with_backlogs"]}
    assert backlog_names == {"Bala", "Dev"}
    assert ov["all_clear"] == 2 and ov["all_clear_rate"] == 50.0
    assert ov["hardest_subject"] == "Physics"


def test_text_outputs_are_readable(small):
    ov = class_overview(small)
    text = overview_text(ov)
    assert "Class dashboard: small (4 students, pass mark 40)" in text
    assert "Maths: 57.5 / 50.0 / 75.0%" in text
    st_text = subject_text(subject_stats(small, "Physics"))
    assert "Below pass mark: Dev (39)" in st_text and "1 absent" in st_text


def test_bundled_sample_is_consistent():
    ds = DatasetLibrary().load("cse-sem5-sample")
    ov = class_overview(ds)
    for p in ov["per_subject"]:
        st = subject_stats(ds, p["subject"])
        assert sum(st["grades"].values()) == st["appeared"]
        assert sum(b["count"] for b in st["histogram"]) == st["appeared"]
        assert st["appeared"] + st["absent"] == len(ds.students)
