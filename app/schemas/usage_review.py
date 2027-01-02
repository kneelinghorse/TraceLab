"""The usage review: what agents did, week by week (S69-READS). Read side only."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field


class ClientCalls(BaseModel):
    client: str | None = Field(description="What the caller named itself as, or null when it sent no name.")
    calls: int
    by_kind: dict[str, int] = Field(description="The kinds this client called, most-called kinds not ordered.")


class OtherClients(BaseModel):
    names: int = Field(description="How many more client names there were than by_client holds.")
    calls: int = Field(description="The calls made under those names.")


class CallGroup(BaseModel):
    calls: int
    succeeded: int = Field(description="Calls answered with a status below 400.")
    by_kind: dict[str, int] = Field(description="The kinds that were called. A kind nobody called is left out.")
    by_client: list[ClientCalls] = Field(
        description="The ten busiest clients, busiest first. A name is whatever the caller sent.",
    )
    other_clients: OtherClients


class TableRow(BaseModel):
    row: str
    label: str
    calls: int
    kinds: dict[str, int] = Field(description="The row's kinds that were called.")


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
    evidence_sessions: int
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
    fully_counted: bool = Field(
        description=(
            "False when calls were not counted for the whole week: counting began later, or its oldest rows "
            "have been removed. Such a week's numbers are of the part that was counted, and are not to be "
            "read as a whole week's."
        ),
    )
    agents: CallGroup = Field(description="Counted calls that are neither the service account's nor a benchmark's.")
    service_account: CallGroup = Field(description="The DeepSearch worker's calls.")
    benchmark: CallGroup = Field(description="Calls that were sent with X-TraceLab-Purpose: benchmark.")
    rows: list[TableRow] = Field(description="The agents' calls, laid out as the plan's table of one week of calls.")
    mission_waits: MissionWaits
    tokens: list[TokensOfKind] = Field(description="From the usage records of the week, by kind.")
    research_starts: ResearchStarts = Field(description="Those made once calls were being counted.")
    recall_before_research: RecallBeforeResearch
    ledger_recall_per_research_start: LedgerRecallPerResearchStart


class UsageReviewResponse(BaseModel):
    generated_at: datetime
    counted_since: datetime | None = Field(
        description="The time of the oldest counted call still held. Rows are removed after kept_days.",
    )
    kept_days: int
    query_text_stored: bool
    weeks: list[UsageWeek] = Field(description="Oldest first. A week that has not begun is left out.")
