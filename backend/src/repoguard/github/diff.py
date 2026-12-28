"""Split a unified diff into files and hunks with line numbers of the new file."""

from typing import Literal

from pydantic import BaseModel
from unidiff import PatchSet
from unidiff.patch import Hunk as PatchHunk


class DiffLine(BaseModel):
    kind: Literal["added", "removed", "context"]
    # Line number in the new file, so review comments can use side=RIGHT.
    new_line_no: int | None
    text: str


class Hunk(BaseModel):
    lines: list[DiffLine]


class ChangedFile(BaseModel):
    path: str
    hunks: list[Hunk]

    @property
    def new_lines(self) -> dict[int, str]:
        """Added and context lines by line number."""
        return {
            line.new_line_no: line.text
            for hunk in self.hunks
            for line in hunk.lines
            if line.new_line_no is not None
        }

    @property
    def added_line_numbers(self) -> set[int]:
        return {
            line.new_line_no for hunk in self.hunks for line in hunk.lines if line.kind == "added"
        }


class ParsedDiff(BaseModel):
    files: list[ChangedFile]
    # Listed so that nobody mistakes an unchecked file for a clean one.
    skipped_files: list[str]


def parse_diff(diff: str) -> ParsedDiff:
    """Keep changed Python files. Deleted, binary and other files are only listed."""
    files: list[ChangedFile] = []
    skipped_files: list[str] = []
    for patched_file in PatchSet(diff):
        path = _decode_path(patched_file.path)
        if patched_file.is_removed_file or patched_file.is_binary_file or not path.endswith(".py"):
            skipped_files.append(path)
        else:
            hunks = [_parse_hunk(hunk) for hunk in patched_file]
            files.append(ChangedFile(path=path, hunks=hunks))
    return ParsedDiff(files=files, skipped_files=skipped_files)


def _decode_path(path: str) -> str:
    """Undo git's quoting of unusual file names, such as "sch\\303\\266n.py" for schön.py."""
    if not (path.startswith('"') and path.endswith('"')):
        return path
    # The escapes stand for single bytes, which together form UTF-8.
    escaped = path[1:-1].encode()
    return escaped.decode("unicode_escape").encode("latin-1").decode(errors="replace")


def _parse_hunk(hunk: PatchHunk) -> Hunk:
    lines: list[DiffLine] = []
    for line in hunk:
        if line.is_added:
            kind = "added"
        elif line.is_removed:
            kind = "removed"
        elif line.is_context:
            kind = "context"
        else:  # the "\ No newline at end of file" marker is not a line of code
            continue
        text = line.value.rstrip("\r\n")
        lines.append(DiffLine(kind=kind, new_line_no=line.target_line_no, text=text))
    return Hunk(lines=lines)
