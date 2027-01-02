"""The usage review: what agents did, week by week (S69-READS). Read side only."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field


class ClientCalls(BaseModel):
    client: str | None = Field(
        description=(
            "The product names the caller's name began with, three at most. Null when it sent no name, "
            "'unrecognised' when its name did not begin with one. The caller chose this text."
        ),
    )
    calls: int


class OtherClients(BaseModel):
    names: int = Field(description="How many more client names there were than by_client holds.")
    calls: int = Field(description="The calls made under those names.")


class CallGroup(BaseModel):
    calls: int
    succeeded: int = Field(description="Calls answered with a status below 400.")
    by_kind: dict[str, int] = Field(description="The kinds that were called. A kind nobody called is left out.")
    by_client: list[ClientCalls] = Field(
        description="The ten busiest clients, busiest first; those with as many calls, by name.",
    )
    other_clients: OtherClients


class TableRow(BaseModel):
    row: str = Field(description="The name each week's rows hold this row's calls under.")
    label: str
    kinds: list[str] = Field(description="The kinds of call the row adds up.")


class MissionWaits(BaseModel):
    missions: int = Field(description="Missions an agent asked the status of.")
    status_requests: int
    tool_calls: int = Field(
        description="Tool calls those requests came from. A request that named no tool call counts as one.",
    )
    tool_calls_per_mission: float | None


class TokensOfKind(BaseModel):
    kind: str
    records: int
    total_tokens: int


class ResearchStarts(BaseModel):
    mission_submits: int
    evidence_sessions: int = Field(
        description="Sessions an agent began with a capture call that is itself in the count, dated at its arrival.",
    )
    total: int


class RecallBeforeResearch(BaseModel):
    starts: int = Field(
        description="Research starts whose hour before was counted whole. One in the first hour of counting is not.",
    )
    preceded_by_recall: int
    share: float | None = Field(description="Null when there was no such start.")


class LedgerRecallPerResearchStart(BaseModel):
    ledger_searches_with_results: int = Field(
        description="First pages only: a search read on through its pages is one search.",
    )
    research_starts: int
    per_research_start: float | None = Field(description="Null when there was no research start.")


class UsageWeek(BaseModel):
    start: date = Field(description="The week's first day, from 00:00 UTC.")
    end: date = Field(description="The day after its last day.")
    complete: bool = Field(description="False while the week is still running.")
    counted_from_start: bool = Field(
        description=(
            "Whether the oldest counted call still held is no later than the week's first moment. False "
            "means counting began inside or after this week, or its oldest rows have been removed: the "
            "week's calls and figures are then of a part of it, and not to be read as a whole week's. "
            "True does not prove that every call was counted. A call whose row could not be written is "
            "in the server's error log and in no number here."
        ),
    )
    agents: CallGroup = Field(description="Counted calls that are neither the service account's nor a benchmark's.")
    service_account: CallGroup = Field(description="The DeepSearch worker's calls.")
    benchmark: CallGroup = Field(description="Calls that were sent with X-TraceLab-Purpose: benchmark.")
    rows: dict[str, int] = Field(
        description=(
            "The agents' calls in each row of table_rows. A ledger search is in two rows, so these add up "
            "to the agents' calls and their ledger searches once more."
        ),
    )
    mission_waits: MissionWaits
    tokens: list[TokensOfKind] = Field(
        description=(
            "From the usage records of the whole week, by kind. These do not depend on the count, so they "
            "are the whole week's even when counted_from_start is false."
        ),
    )
    research_starts: ResearchStarts = Field(description="Those the count holds the call of.")
    recall_before_research: RecallBeforeResearch
    ledger_recall_per_research_start: LedgerRecallPerResearchStart


class UsageReviewResponse(BaseModel):
    generated_at: datetime
    counted_since: datetime | None = Field(
        description="The time of the oldest counted call still held. Rows are removed after kept_days.",
    )
    kept_days: int
    query_text_stored: bool
    table_rows: list[TableRow] = Field(
        description="The rows of the plan's table of one week of calls, in its order. Said once for every week.",
    )
    weeks: list[UsageWeek] = Field(description="Oldest first. A week that has not begun is left out.")
