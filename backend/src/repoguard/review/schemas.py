"""What the review reports. The descriptions are part of the schema that the LLM sees."""

from typing import Literal

from pydantic import BaseModel, Field

from repoguard.rules.loader import Rule


class Finding(BaseModel):
    file: str
    line: int = Field(description="Number of an added line in the new file")
    category: Literal["security", "team_rule"]
    severity: Literal["low", "medium", "high"]
    reason: str
    code_quote: str = Field(description="Exactly one line of code, without number and marker")
    source: str = Field(description='OWASP ID such as "A05", or rule ID such as "CONTRIB-01"')
    rule_quote: str | None = Field(
        default=None, description="For team_rule: a verbatim quote from the rule"
    )


class ReviewResult(BaseModel):
    """Report the findings of the review. Call this once, when the review is done."""

    # No default: an answer without the list is broken, not a review without findings.
    findings: list[Finding]


class ReviewOutput(BaseModel):
    findings: list[Finding]
    # Every rule the model has seen. Quotes are checked against these.
    retrieved_rules: list[Rule]
