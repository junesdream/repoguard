"""Load CONTRIBUTING.md and AGENTS.md of a pull request and split them into rules."""

import re

from langchain_text_splitters import MarkdownHeaderTextSplitter
from pydantic import BaseModel

from repoguard.errors import InputError
from repoguard.github.client import GitHubClient, GitHubError, PullRequest

RULE_FILES = ["CONTRIBUTING.md", "AGENTS.md"]
RULE_HEADING = re.compile(r"(?P<id>[A-Z]+-[0-9]+): (?P<title>.+)")
# Splitting at # and ## too keeps introductions out of the rules.
HEADERS = [("#", "h1"), ("##", "h2"), ("###", "h3")]


class Rule(BaseModel):
    id: str
    title: str
    # Heading without ### plus the body. Quoted rules are checked against this.
    text: str
    file: str


class RuleSet(BaseModel):
    rules: list[Rule]
    missing_files: list[str]


def split_rules(markdown: str, file: str) -> list[Rule]:
    """Return one rule per "### <ID>: <Title>" section. Everything else is ignored."""
    # return_each_line: otherwise, neighbors with the same heading are merged into one
    # chunk, which would hide a duplicated rule. The headings stay, to mark where one starts.
    splitter = MarkdownHeaderTextSplitter(HEADERS, return_each_line=True, strip_headers=False)
    rules: list[Rule] = []
    for block in splitter.split_text(markdown):
        match = RULE_HEADING.fullmatch(block.metadata.get("h3", ""))
        if match is None:
            continue
        if block.page_content.startswith("### "):
            text = block.page_content.removeprefix("### ")
            rules.append(Rule(id=match["id"], title=match["title"], text=text, file=file))
        else:  # a further paragraph of the same rule
            rules[-1].text += "\n" + block.page_content
    return rules


def load_rules(client: GitHubClient, pull_request: PullRequest) -> RuleSet:
    rules: list[Rule] = []
    missing_files: list[str] = []
    for file in RULE_FILES:
        try:
            # Never head_sha: a pull request could change the rules it is reviewed against.
            markdown = client.fetch_file(
                pull_request.owner, pull_request.repo, file, pull_request.base_sha
            )
        except GitHubError as error:
            if error.status_code != 404:
                raise
            missing_files.append(file)
            continue
        rules.extend(split_rules(markdown, file))
    _check_unique_ids(rules)
    return RuleSet(rules=rules, missing_files=missing_files)


def _check_unique_ids(rules: list[Rule]) -> None:
    files: dict[str, str] = {}
    for rule in rules:
        if rule.id in files:
            raise InputError(
                f"Duplicate rule ID {rule.id} in {files[rule.id]} and {rule.file}. "
                "Every rule needs its own ID."
            )
        files[rule.id] = rule.file
