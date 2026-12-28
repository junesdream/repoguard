"""The parsed line numbers must match the labels of the eval cases."""

import json
from pathlib import Path

import pytest

from repoguard.github.diff import parse_diff

CASES = Path(__file__).parents[1] / "evals" / "cases"
DIFFS = sorted(CASES.glob("*.diff"))


def test_all_cases_are_found() -> None:
    assert len(DIFFS) == 12


@pytest.mark.parametrize("diff", DIFFS, ids=lambda diff: diff.stem)
def test_findings_are_on_added_lines(diff: Path) -> None:
    files = {file.path: file for file in parse_diff(diff.read_text()).files}
    expected = json.loads(diff.with_suffix(".expected.json").read_text())

    for finding in expected["findings"]:
        file = files[finding["file"]]
        lines = range(finding["line_start"], finding["line_end"] + 1)
        assert set(lines) <= file.added_line_numbers
        assert file.new_lines[finding["line_start"]].strip() == finding["code_quote"]


def test_removed_lines_have_no_new_number() -> None:
    diff = """\
diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -4,3 +4,3 @@
 first
-old
+new
 last
"""

    [file] = parse_diff(diff).files

    assert [(line.kind, line.new_line_no, line.text) for line in file.hunks[0].lines] == [
        ("context", 4, "first"),
        ("removed", None, "old"),
        ("added", 5, "new"),
        ("context", 6, "last"),
    ]
    assert file.new_lines == {4: "first", 5: "new", 6: "last"}
    assert file.added_line_numbers == {5}


def test_missing_newline_marker_is_not_a_line() -> None:
    diff = """\
diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -1 +1,2 @@
-a = 1
\\ No newline at end of file
+a = 1
+b = 2
\\ No newline at end of file
"""

    [file] = parse_diff(diff).files

    assert [line.kind for line in file.hunks[0].lines] == ["removed", "added", "added"]
    assert file.new_lines == {1: "a = 1", 2: "b = 2"}


def test_renamed_file_uses_the_new_path() -> None:
    diff = """\
diff --git a/old.py b/new.py
similarity index 80%
rename from old.py
rename to new.py
--- a/old.py
+++ b/new.py
@@ -1 +1 @@
-a = 1
+a = 2
"""

    [file] = parse_diff(diff).files

    assert file.path == "new.py"
    assert file.new_lines == {1: "a = 2"}


def test_unchecked_files_are_listed_as_skipped() -> None:
    diff = """\
diff --git a/gone.py b/gone.py
deleted file mode 100644
--- a/gone.py
+++ /dev/null
@@ -1 +0,0 @@
-a = 1
diff --git a/blob.py b/blob.py
index bdc955b..8835708 100644
Binary files a/blob.py and b/blob.py differ
diff --git a/README.md b/README.md
--- a/README.md
+++ b/README.md
@@ -1 +1 @@
-old
+new
"""

    parsed = parse_diff(diff)

    assert parsed.files == []
    assert parsed.skipped_files == ["gone.py", "blob.py", "README.md"]


def test_quoted_non_ascii_path_is_decoded() -> None:
    diff = r"""diff --git "a/sch\303\266n.py" "b/sch\303\266n.py"
--- "a/sch\303\266n.py"
+++ "b/sch\303\266n.py"
@@ -1 +1 @@
-x = 1
+x = 2
"""

    [file] = parse_diff(diff).files

    assert file.path == "schön.py"
