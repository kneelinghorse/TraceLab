"""Resolve report origin labels in batches under the caller's current read scope."""

from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser
from app.models.collection import Collection
from app.models.evidence_ledger import LedgerEntry, LedgerNote
from app.models.mission import Mission
from app.models.project import Project
from app.models.report import Report
from app.services.auto_report import is_server_written_copy, mission_report_text
from app.services.evidence_ledger import evidence_access_filter
from app.services.evidence_scope import evidence_href, readable_evidence, scoped_query


def report_notes(db: Session, user: AuthenticatedUser, reports: list[Report]) -> dict:
    """Resolve working-note provenance through the same child and project gates as the ledger."""
    projects = scoped_query(db, user, Project).filter(Project.deleted_at.is_(None)).with_entities(Project.id)
    notes = db.query(LedgerNote).filter(
        LedgerNote.id.in_([s.source_id for r in reports for s in r.sources if s.source_type == "ledger_note"]),
        LedgerNote.project_id.in_(projects.statement),
    )
    scope = evidence_access_filter(user, LedgerNote, db)
    if scope is not None:
        notes = notes.filter(scope)
    return {note.id: note for note in notes.all()}


def report_text(db: Session, user: AuthenticatedUser, report: Report) -> str:
    """Return a report's text as this reader gets it.

    For the copy the server wrote for a mission that is the mission's result
    text, and the result is the mission's: it is returned only to a reader who
    may read that mission. Anyone else, and every other report, gets the stored
    text. Never use the report's own read grant for the mission.
    """
    return mission_report_text(report, _own_mission(report, _linked_missions(db, user, [report]).get(report.id, [])))


def _linked_missions(db: Session, user: AuthenticatedUser, reports: list[Report]) -> dict:
    """The missions this reader may read that link to each report, in a steady order.

    More than one mission can link to the same report.
    """
    linked: dict = {}
    for mission in scoped_query(db, user, Mission).filter(
        Mission.result_report_id.in_([report.id for report in reports]),
    ).order_by(Mission.id).all():
        linked.setdefault(mission.result_report_id, []).append(mission)
    return linked


def _own_mission(report: Report, linked: list[Mission]) -> Mission | None:
    """Among the missions linked to a report, the one whose copy it is, if the reader may read it."""
    return next((mission for mission in linked if is_server_written_copy(report, mission)), None)


def report_labels(db: Session, user: AuthenticatedUser, reports: list[Report]) -> dict:
    """Never use a report's joined project or source relationship as a read grant."""
    projects = {p.id: p for p in scoped_query(db, user, Project).filter(
        Project.id.in_([r.project_id for r in reports]), Project.deleted_at.is_(None),
    ).all()}
    # A report is labelled by the mission whose copy it is; one that missions only point at, by the last of them.
    linked = _linked_missions(db, user, [r for r in reports if r.origin == "mission"])
    missions = {r.id: _own_mission(r, linked[r.id]) or linked[r.id][-1] for r in reports if r.id in linked}
    collections = {c.id: c for c in scoped_query(db, user, Collection).filter(
        Collection.id.in_([s.source_id for r in reports for s in r.sources if s.source_type == "collection"]),
    ).all()}
    entries = {e.id: e for e in readable_evidence(db, user).filter(LedgerEntry.id.in_(
        [s.source_id for r in reports if r.origin == "agent_brief" for s in r.sources if s.source_type == "ledger_entry"]
    )).all()}
    notes = report_notes(db, user, [r for r in reports if r.origin == "agent_brief"])
    labels = {}
    for report in reports:
        project = projects.get(report.project_id)
        href = None
        if report.origin == "mission":
            mission = missions.get(report.id)
            label = f"Results of mission {mission.title}" if mission else "Mission results"
            href = f"/missions/{mission.id}?tab=results" if mission else None
        elif report.origin == "librarian":
            label = f"Written by the Librarian from {project.name}" if project else "Written by the Librarian"
            href = f"/projects/{project.id}" if project else None
        elif report.origin == "agent_brief":
            label = "Evidence brief from an agent's research session"
            entry = next((entries[s.source_id] for s in report.sources
                          if s.source_type == "ledger_entry" and s.source_id in entries), None)
            href = evidence_href(entry.project_id, entry.mission_id, entry.session_key) if entry else None
            if entry is None:
                note = next((notes[s.source_id] for s in report.sources
                             if s.source_type == "ledger_note" and s.source_id in notes), None)
                href = evidence_href(note.project_id, session_key=note.session_key) if note else None
        else:
            collection = next((collections[s.source_id] for s in report.sources
                               if s.source_type == "collection" and s.source_id in collections), None)
            label = f"Written from collection {collection.name}" if collection else f"Written from {report.chunk_count} {'excerpt' if report.chunk_count == 1 else 'excerpts'}"
            href = f"/collections/{collection.id}" if collection else None
        labels[report.id] = {"origin": report.origin, "origin_label": label, "origin_href": href,
                             "project_name": project.name if project else None}
    return labels
