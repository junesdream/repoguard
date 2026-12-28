"""Store one chunk per rule in Chroma and find the rules for a changed file."""

import tokenize
from io import StringIO
from pathlib import Path

import chromadb
from chromadb.config import Settings

from repoguard.github.diff import ChangedFile
from repoguard.rules.loader import Rule

# The embedding model cuts off long texts.
MAX_QUERY_LINES = 20


class RuleIndex:
    """Rules of one repository at one commit, embedded locally with Chroma's default model."""

    def __init__(self, path: Path, owner: str, repo: str, sha: str, rules: list[Rule]) -> None:
        self._rules = {rule.id: rule for rule in rules}
        client = chromadb.PersistentClient(path=path, settings=Settings(anonymized_telemetry=False))
        self._collection = client.get_or_create_collection(
            f"{owner}.{repo}.{sha}", configuration={"hnsw": {"space": "cosine"}}
        )
        if rules:  # Chroma rejects an empty upsert
            self._collection.upsert(
                ids=[rule.id for rule in rules], documents=[rule.text for rule in rules]
            )

    def search(self, query: str, k: int = 3) -> list[Rule]:
        """Return the k rules closest to the query, best first."""
        if not self._rules:
            return []
        # ids: ignore entries that an earlier run stored and that are no longer rules.
        result = self._collection.query(query_texts=[query], n_results=k, ids=list(self._rules))
        return [self._rules[rule_id] for rule_id in result["ids"][0]]

    def rules_for_file(self, file: ChangedFile) -> list[Rule]:
        found = {rule.id: rule for query in build_queries(file) for rule in self.search(query)}
        return list(found.values())


def build_queries(file: ChangedFile) -> list[str]:
    """Return the added code in pieces per hunk, and every added comment on its own."""
    queries: list[str] = []
    for hunk in file.hunks:
        added = [line.text for line in hunk.lines if line.kind == "added"]
        for start in range(0, len(added), MAX_QUERY_LINES):
            code = "\n".join(added[start : start + MAX_QUERY_LINES])
            if code.strip():
                queries.append(code)
        # A short comment such as "# nosec" gets lost next to the code around it.
        queries.extend(comment for line in added for comment in _comments(line))
    return queries


def _comments(line: str) -> list[str]:
    comments: list[str] = []
    try:
        for token in tokenize.generate_tokens(StringIO(line.strip()).readline):
            if token.type == tokenize.COMMENT:
                comments.append(token.string)
    except (tokenize.TokenError, SyntaxError):
        # A single line is often incomplete Python. Comments read before the error are
        # kept, as in "run(  # nosec", and the rest of the line is skipped.
        pass
    return comments
