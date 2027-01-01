"""Task packet validation and deterministic issue selection."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from .issues import Issue


REQUIRED_SECTION_ALIASES = {
    "User outcome": ("user outcome",),
    "Requirement/ADR traceability": ("traceability", "requirement and adr ids"),
    "Acceptance criteria": ("acceptance criteria",),
    "Ordered task plan": ("ordered task plan",),
    "Test and validation plan": ("test and validation plan", "verification plan"),
    "Dependencies and decisions": ("dependencies", "dependencies and decisions"),
    "Allowed files and scope": ("allowed files and scope",),
}
_HEADING = re.compile(r"(?m)^#{1,6}\s+(.+?)\s*$")
_COMMAND = re.compile(r"(?m)(?:`(?:python|python3|make|bash|pytest|npm|node)\b[^`]*`)")
_BULLET = re.compile(r"(?m)^\s*[-*]\s+\S")


@dataclass(frozen=True)
class Eligibility:
    issue_number: int
    eligible: bool
    reasons: tuple[str, ...]


def _section_bodies(markdown: str) -> dict[str, str]:
    matches = list(_HEADING.finditer(markdown))
    sections: dict[str, str] = {}
    for index, match in enumerate(matches):
        heading = match.group(1).strip().casefold()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(markdown)
        sections[heading] = markdown[match.end() : end].strip()
    return sections


def validate_packet(issue: Issue) -> tuple[str, ...]:
    """Return all packet gaps that should block a task from dispatch."""

    sections = _section_bodies(issue.body)
    reasons: list[str] = []
    for required, aliases in REQUIRED_SECTION_ALIASES.items():
        if not any(sections.get(alias) for alias in aliases):
            reasons.append(f"missing or empty section: {required}")

    acceptance = sections.get("acceptance criteria", "")
    criteria_count = len(_BULLET.findall(acceptance))
    test_plan = sections.get("test and validation plan", sections.get("verification plan", ""))
    evidence = sections.get("acceptance evidence map", "") + "\n" + test_plan
    table_lines = [line.strip() for line in evidence.splitlines() if line.strip().startswith("|")]
    evidence_rows = 0
    for line in table_lines:
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if not cells or cells[0].casefold() in {"criterion", "acceptance criterion"}:
            continue
        if all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells):
            continue
        if any(cells):
            evidence_rows += 1
    evidence_rows += len(
        re.findall(r"(?im)^\s*(?:AC[- ]?\d+|criterion\s+\d+)\s*[:|].*(?:evidence|test|check)", evidence)
    )
    if criteria_count == 0:
        reasons.append("acceptance criteria section has no bullet criteria")
    elif evidence_rows < criteria_count:
        reasons.append(
            f"acceptance evidence map has {evidence_rows} rows for {criteria_count} criteria"
        )

    if test_plan and not _COMMAND.search(test_plan):
        reasons.append("test and validation plan must include at least one exact command")

    if issue.number in issue.dependencies:
        reasons.append("issue cannot depend on itself")
    return tuple(reasons)


def assess_issue(issue: Issue, by_number: dict[int, Issue]) -> Eligibility:
    reasons: list[str] = []
    if issue.state != "open":
        reasons.append("issue is not open")
    if "agent-ready" not in issue.labels:
        reasons.append("issue is not labeled agent-ready")
    if "agent-blocked" in issue.labels:
        reasons.append("issue is labeled agent-blocked")

    reasons.extend(validate_packet(issue))

    for dependency_number in issue.dependencies:
        dependency = by_number.get(dependency_number)
        if dependency is None:
            reasons.append(f"dependency #{dependency_number} could not be loaded")
        elif dependency.state != "closed":
            reasons.append(f"dependency #{dependency_number} is still open")
        elif dependency.state_reason != "completed":
            reasons.append(f"dependency #{dependency_number} is closed without completed state")
        elif not dependency.has_merged_pr:
            reasons.append(f"dependency #{dependency_number} is closed without a merged pull request")

    return Eligibility(issue.number, not reasons, tuple(reasons))


def find_dependency_cycles(issues: Iterable[Issue]) -> tuple[tuple[int, ...], ...]:
    """Return dependency cycles so no cyclic task graph can be dispatched."""

    graph = {issue.number: issue.dependencies for issue in issues}
    cycles: set[tuple[int, ...]] = set()
    visited: set[int] = set()
    active: list[int] = []
    active_positions: dict[int, int] = {}

    def visit(number: int) -> None:
        if number in visited:
            return
        if number in active_positions:
            cycle = active[active_positions[number] :] + [number]
            cycles.add(tuple(cycle))
            return

        active_positions[number] = len(active)
        active.append(number)
        for dependency in graph.get(number, ()):
            if dependency in graph:
                visit(dependency)
        active.pop()
        active_positions.pop(number, None)
        visited.add(number)

    for number in sorted(graph):
        visit(number)
    return tuple(sorted(cycles))


def select_eligible_issues(issues: Iterable[Issue]) -> tuple[list[Issue], dict[int, tuple[str, ...]]]:
    """Return eligible issues in stable order and blockers for ready candidates."""

    records = sorted(issues, key=lambda issue: issue.number)
    by_number = {issue.number: issue for issue in records}
    cycles = find_dependency_cycles(records)
    cycle_by_issue: dict[int, tuple[int, ...]] = {}
    for cycle in cycles:
        for number in cycle:
            cycle_by_issue[number] = cycle

    eligible: list[Issue] = []
    blocked: dict[int, tuple[str, ...]] = {}
    for issue in records:
        if "agent-ready" not in issue.labels or issue.state != "open":
            continue
        assessment = assess_issue(issue, by_number)
        reasons = list(assessment.reasons)
        cycle = cycle_by_issue.get(issue.number)
        if cycle:
            reasons.append("dependency cycle detected: " + " -> ".join(f"#{n}" for n in cycle))
        if reasons:
            blocked[issue.number] = tuple(reasons)
        else:
            eligible.append(issue)
    return eligible, blocked

