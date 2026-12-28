"""Check the findings of the LLM against the diff and the retrieved rules. No LLM is involved."""

from repoguard.github.diff import ChangedFile
from repoguard.review.schemas import Finding, OwaspId, ReviewOutput, VerifiedFinding
from repoguard.rules.loader import Rule

# A shorter quote, such as "the", would be found in almost any rule.
MIN_RULE_QUOTE_CHARS = 15


def verify(output: ReviewOutput, files: list[ChangedFile]) -> list[VerifiedFinding]:
    """Return every finding once, in the same order, with all problems found."""
    changed = {file.path: file for file in files}
    rules = {rule.id: rule for rule in output.retrieved_rules}
    return [
        VerifiedFinding(
            finding=finding,
            problems=_location_problems(finding, changed.get(finding.file))
            + _source_problems(finding, rules),
        )
        for finding in output.findings
    ]


def _location_problems(finding: Finding, file: ChangedFile | None) -> list[str]:
    problems: list[str] = []
    quote = _normalize(finding.code_quote)
    if not quote:
        problems.append("The code quote is empty.")
    if file is None:
        problems.append("The file is not one of the changed files.")
        return problems
    if finding.line not in file.added_line_numbers:
        problems.append("The line is not an added line of this file.")
    text = file.new_lines.get(finding.line)
    # Exact comparison: a fuzzy one would accept "shell=False" for "shell=True".
    if quote and text is not None and quote != _normalize(text):
        problems.append("The code quote does not match the line.")
    return problems


def _source_problems(finding: Finding, rules: dict[str, Rule]) -> list[str]:
    problems: list[str] = []
    if finding.category == "security":
        if finding.source not in OwaspId:
            problems.append("The source is not an OWASP ID from A01 to A10.")
        if finding.rule_quote is not None:
            problems.append("A security finding must not have a rule quote.")
        return problems
    rule = rules.get(finding.source)
    if rule is None:
        problems.append("The source is not the ID of a retrieved rule.")
    if finding.rule_quote is None:
        problems.append("The rule quote is missing.")
        return problems
    quote = _normalize(finding.rule_quote)
    if len(quote) < MIN_RULE_QUOTE_CHARS:
        problems.append(f"The rule quote is shorter than {MIN_RULE_QUOTE_CHARS} characters.")
    if rule is not None and quote not in _normalize(rule.text):
        problems.append("The rule quote is not in the text of this rule.")
    return problems


def _normalize(text: str) -> str:
    return " ".join(text.split())
