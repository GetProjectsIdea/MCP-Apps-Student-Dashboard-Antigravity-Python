"""Load student marks CSV files safely.

A dataset is a CSV with the columns ``roll``, ``name`` and one column per subject.
Marks are numbers from 0 to 100; an empty cell means the student was absent.
Datasets are addressed by a short *name* (the file name without ``.csv``), never
by a path, so a model cannot ask the server to read arbitrary files.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from pathlib import Path

BUNDLED_DIR = Path(__file__).resolve().parent / "data"
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
MAX_BYTES = 2_000_000
MAX_ROWS = 5_000
MAX_SUBJECTS = 20


class DatasetError(ValueError):
    """Raised for a missing, unsafe or malformed dataset."""


@dataclass
class Student:
    roll: str
    name: str
    marks: dict[str, float | None]


@dataclass
class Dataset:
    name: str
    subjects: list[str]
    students: list[Student] = field(default_factory=list)

    def marks_for(self, subject: str) -> list[float]:
        return [s.marks[subject] for s in self.students if s.marks.get(subject) is not None]  # type: ignore[misc]


def parse_csv(text: str, name: str = "dataset") -> Dataset:
    """Parse CSV text into a :class:`Dataset`, validating every cell."""
    if len(text.encode()) > MAX_BYTES:
        raise DatasetError(f"{name}: file is larger than {MAX_BYTES} bytes")
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff")))
    try:
        header = [h.strip() for h in next(reader)]
    except StopIteration:
        raise DatasetError(f"{name}: file is empty") from None
    if len(header) < 3 or [h.lower() for h in header[:2]] != ["roll", "name"]:
        raise DatasetError(f"{name}: header must start with 'roll,name' and have at least one subject column")
    subjects = header[2:]
    if len(subjects) > MAX_SUBJECTS:
        raise DatasetError(f"{name}: too many subject columns (max {MAX_SUBJECTS})")
    if any(not s for s in subjects) or len(set(subjects)) != len(subjects):
        raise DatasetError(f"{name}: subject columns must be non-empty and unique")
    ds = Dataset(name=name, subjects=subjects)
    seen: set[str] = set()
    for line_no, row in enumerate(reader, start=2):
        if not any(c.strip() for c in row):
            continue
        if len(ds.students) >= MAX_ROWS:
            raise DatasetError(f"{name}: more than {MAX_ROWS} students")
        if len(row) != len(header):
            raise DatasetError(f"{name} line {line_no}: expected {len(header)} cells, got {len(row)}")
        roll, sname = row[0].strip(), row[1].strip()
        if not roll or not sname:
            raise DatasetError(f"{name} line {line_no}: roll and name are required")
        if roll in seen:
            raise DatasetError(f"{name} line {line_no}: duplicate roll {roll!r}")
        seen.add(roll)
        marks: dict[str, float | None] = {}
        for subject, cell in zip(subjects, row[2:]):
            cell = cell.strip()
            if cell == "" or cell.upper() in {"AB", "ABSENT"}:
                marks[subject] = None
                continue
            try:
                value = float(cell)
            except ValueError:
                raise DatasetError(f"{name} line {line_no}: {subject} mark {cell!r} is not a number") from None
            if not 0 <= value <= 100:
                raise DatasetError(f"{name} line {line_no}: {subject} mark {value} is outside 0-100")
            marks[subject] = value
        ds.students.append(Student(roll=roll, name=sname, marks=marks))
    if not ds.students:
        raise DatasetError(f"{name}: no student rows")
    return ds


class DatasetLibrary:
    """Finds datasets in the bundled folder plus an optional user folder.

    The user folder (``--data-dir``, ``CLASSDASH_DATA`` or the Antigravity
    plugin's ``PLUGIN_DATA``) wins when both contain the same name.
    """

    def __init__(self, user_dir: str | Path | None = None, include_bundled: bool = True) -> None:
        self.dirs: list[Path] = []
        if user_dir:
            self.dirs.append(Path(user_dir))
        if include_bundled:
            self.dirs.append(BUNDLED_DIR)

    def names(self) -> list[str]:
        found: dict[str, None] = {}
        for d in self.dirs:
            if d.is_dir():
                for p in sorted(d.glob("*.csv")):
                    if NAME_RE.match(p.stem):
                        found.setdefault(p.stem, None)
        return list(found)

    def path_for(self, name: str) -> Path:
        if not isinstance(name, str) or not NAME_RE.match(name):
            raise DatasetError(f"invalid dataset name {name!r}: use letters, digits, '-' or '_' (no paths)")
        for d in self.dirs:
            p = d / f"{name}.csv"
            if p.is_file():
                return p
        raise DatasetError(f"dataset {name!r} not found; available: {', '.join(self.names()) or 'none'}")

    def load(self, name: str) -> Dataset:
        path = self.path_for(name)
        if path.stat().st_size > MAX_BYTES:
            raise DatasetError(f"{name}: file is larger than {MAX_BYTES} bytes")
        return parse_csv(path.read_text(encoding="utf-8"), name=name)
