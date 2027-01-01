"""The dependency watch must turn red for the right advisories, and only those.

Why these matter: the watch exists so that a library with a known, fixable
advisory cannot sit in the lock files unnoticed. Every wrong answer defeats it.
A fixable advisory that passes is a silent hole; an exception that never expires
is the same hole with a note on it; a report the tool could not finish, read as
clean, is the worst of the three.
"""

from __future__ import annotations

import http.client
import json
import subprocess
import sys
import urllib.error
from datetime import date
from pathlib import Path

import pytest

from scripts import dependency_watch as watch

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "dependency_watch.py"
TODAY = date(2027, 1, 1)
SCOPES = {"python", "npm:frontend"}


def _pip_report(*dependencies: dict) -> dict:
    return {"dependencies": list(dependencies), "fixes": []}


def _pip_dep(name: str, version: str, *vulns: dict) -> dict:
    return {"name": name, "version": version, "vulns": list(vulns)}


def _pip_vuln(advisory: str, *, fix: list[str], aliases: list[str] | None = None) -> dict:
    return {"id": advisory, "fix_versions": fix, "aliases": aliases or [], "description": "text"}


def _osv(
    advisory: str, package: str, events: list[dict], *, ecosystem: str = "PyPI", aliases=(), ends: str | None = None
) -> dict:
    """An advisory record. ends is the upper bound the database stores beside the range and does not apply."""
    entry: dict = {
        "package": {"name": package, "ecosystem": ecosystem},
        "ranges": [{"type": "ECOSYSTEM", "events": events}],
    }
    if ends is not None:
        entry["database_specific"] = {"last_known_affected_version_range": ends}
    return {"id": advisory, "aliases": list(aliases), "affected": [entry]}


def _lookups(
    latest: str | None = "9.9.9",
    by_version: dict[str, list[dict]] | None = None,
    *,
    unreachable=False,
    published: list[str] | None = None,
):
    """Canned answers: the newest release, the advisory records that apply to each version,

    and every version the registry has published. A version that is not listed has
    no advisories. unreachable stands for an advisory database that gives no answer
    at all; published=None for a registry that will not list its versions.
    """

    def affecting(_ecosystem, _package, version):
        return None if unreachable else list((by_version or {}).get(version, []))

    return (
        (lambda _ecosystem, _package: latest),
        affecting,
        (lambda _ecosystem, _package: None if published is None else frozenset(published)),
    )


def _exception(**overrides) -> dict:
    entry = {
        "id": "PYSEC-2027-1",
        "package": "examplelib",
        "scope": "python",
        "reason": "The fixed release breaks uploads; waiting for 2.0.1.",
        "added": "2026-12-20",
        "recheck_by": "2027-01-15",
    }
    entry.update(overrides)
    return entry


def _judge(findings, problems, exceptions, *, lookups, scope, today):
    findings, notes = watch.resolve_fixes(findings, *lookups)
    entries, exception_problems = watch.load_exceptions(
        {"exceptions": exceptions or []}, known_scopes=SCOPES, today=today
    )
    verdict = watch.judge(findings, entries, scope=scope, today=today)
    verdict.failures[:0] = problems + exception_problems
    verdict.notes.extend(notes)
    return verdict


def _judge_pip(report: dict, exceptions: list[dict] | None = None, *, today: date = TODAY, lookups=None):
    findings, problems = watch.read_pip_report(report)
    return _judge(findings, problems, exceptions, lookups=lookups or _lookups(), scope="python", today=today)


FIXABLE = _pip_report(_pip_dep("examplelib", "1.0.0", _pip_vuln("PYSEC-2027-1", fix=["1.0.1"])))
OPEN_RECORD = _osv("PYSEC-2027-2", "examplelib", [{"introduced": "0"}])
ENDED_RECORD = _osv("PYSEC-2027-2", "examplelib", [{"introduced": "0"}, {"last_affected": "1.0.0"}])
UNFIXED_BY_TOOL = _pip_report(_pip_dep("examplelib", "1.0.0", _pip_vuln("PYSEC-2027-2", fix=[])))
# The installed release is the newest one, and the advisory names no fixed version anywhere.
STILL_AFFECTED = _lookups("1.0.0", {"1.0.0": [OPEN_RECORD]})


# --- Python: what pip-audit reports -------------------------------------------------


def test_fixable_advisory_turns_the_watch_red_and_names_the_fix():
    verdict = _judge_pip(FIXABLE)

    assert not verdict.ok
    assert len(verdict.failures) == 1
    assert "examplelib" in verdict.failures[0]
    assert "PYSEC-2027-1" in verdict.failures[0]
    assert "1.0.1" in verdict.failures[0]


def test_advisory_with_no_fix_is_listed_but_does_not_fail_while_the_newest_release_is_affected():
    verdict = _judge_pip(UNFIXED_BY_TOOL, lookups=STILL_AFFECTED)

    assert verdict.ok
    assert verdict.failures == []
    assert len(verdict.without_fix) == 1
    assert "PYSEC-2027-2" in verdict.without_fix[0]
    assert "1.0.0" in verdict.without_fix[0]


def test_advisory_the_tool_calls_unfixable_fails_when_the_newest_release_is_not_affected():
    """A record that ends at a "last affected" version names no fix at all.

    A newer release the advisory no longer lists is a published fix all the same,
    so the watch must not read the tool's empty fix list as "nothing to do".
    """
    verdict = _judge_pip(UNFIXED_BY_TOOL, lookups=_lookups("1.1.0", {"1.0.0": [ENDED_RECORD]}))

    assert not verdict.ok
    assert "PYSEC-2027-2" in verdict.failures[0]
    assert "1.1.0" in verdict.failures[0]
    assert verdict.without_fix == []


def test_fix_the_tool_dropped_when_it_folded_two_records_together_is_found_again():
    """pip-audit keeps one record of a folded pair and, with it, only that record's fix list.

    Here the surviving record has no fix and still applies to the newest release;
    the folded-away one was fixed. The installed version is behind that fix, so
    the watch has to turn red and name the record that a newer release clears.
    """
    report = _pip_report(
        _pip_dep("examplelib", "1.0.0", _pip_vuln("PYSEC-2027-9", fix=[], aliases=["PYSEC-2027-2"]))
    )
    unfixed = _osv("PYSEC-2027-9", "examplelib", [{"introduced": "0"}])
    fixed = _osv("PYSEC-2027-2", "examplelib", [{"introduced": "0"}, {"fixed": "1.0.1"}])

    verdict = _judge_pip(report, lookups=_lookups("1.1.0", {"1.0.0": [unfixed, fixed], "1.1.0": [unfixed]}))

    assert not verdict.ok
    assert "not listed as affected under PYSEC-2027-2" in verdict.failures[0]


def test_sibling_advisory_fixed_before_the_installed_version_does_not_turn_an_unfixed_one_red():
    """The same folded pair, seen from a release that already has the sibling's fix."""
    report = _pip_report(
        _pip_dep("examplelib", "1.1.0", _pip_vuln("PYSEC-2027-9", fix=[], aliases=["PYSEC-2027-2"]))
    )
    unfixed = _osv("PYSEC-2027-9", "examplelib", [{"introduced": "0"}])

    verdict = _judge_pip(report, lookups=_lookups("1.1.0", {"1.1.0": [unfixed]}))

    assert verdict.ok
    assert len(verdict.without_fix) == 1


def test_advisory_known_to_the_database_only_under_an_alias_is_matched_by_the_tools_alias():
    """pip-audit prints a CVE number first when the database files the advisory under another id."""
    report = _pip_report(
        _pip_dep("examplelib", "1.0.0", _pip_vuln("CVE-2027-0002", fix=[], aliases=["GHSA-aaaa-bbbb-cccc"]))
    )
    record = _osv("GHSA-aaaa-bbbb-cccc", "examplelib", [{"introduced": "0"}], aliases=["CVE-2027-0002"])

    assert _judge_pip(report, lookups=_lookups("1.0.0", {"1.0.0": [record]})).ok


def test_a_different_advisory_on_the_newest_release_does_not_hide_a_fixed_one():
    """Databases sometimes list two advisories as each other's aliases.

    Matching goes by the record's own id, so an unfixed advisory that merely names
    this one as an alias cannot make a fixed advisory look unfixed.
    """
    other = _osv("PYSEC-2027-9", "examplelib", [{"introduced": "0"}], aliases=["PYSEC-2027-2"])

    verdict = _judge_pip(UNFIXED_BY_TOOL, lookups=_lookups("1.1.0", {"1.0.0": [ENDED_RECORD], "1.1.0": [other]}))

    assert not verdict.ok
    assert "1.1.0" in verdict.failures[0]


BACKPORTED = {
    "id": "PYSEC-2027-2",
    "affected": [
        {
            "package": {"name": "examplelib", "ecosystem": "PyPI"},
            "ranges": [
                {"type": "ECOSYSTEM", "events": [{"introduced": "0"}, {"fixed": "1.0.1"}]},
                {"type": "ECOSYSTEM", "events": [{"introduced": "2.0.0"}]},
            ],
        }
    ],
}


def test_fix_on_another_release_line_counts_even_when_the_newest_release_is_affected():
    verdict = _judge_pip(UNFIXED_BY_TOOL, lookups=_lookups("2.3.0", {"1.0.0": [BACKPORTED], "2.3.0": [BACKPORTED]}))

    assert not verdict.ok
    assert "fixed in 1.0.1" in verdict.failures[0]
    assert "2.3.0" in verdict.failures[0]


def test_fix_below_the_installed_version_is_no_fix_for_it():
    """The same record, seen from the release line that has no fix: going back is not an upgrade."""
    report = _pip_report(_pip_dep("examplelib", "2.1.0", _pip_vuln("PYSEC-2027-2", fix=[])))

    verdict = _judge_pip(report, lookups=_lookups("2.3.0", {"2.1.0": [BACKPORTED], "2.3.0": [BACKPORTED]}))

    assert verdict.ok
    assert len(verdict.without_fix) == 1


def test_advisory_that_stops_applying_before_the_newest_release_and_starts_again_has_a_fix():
    """Two affected stretches with clean releases between them: the first clean release is the fix."""
    report = _pip_report(_pip_dep("examplelib", "3.8.9", _pip_vuln("PYSEC-2027-2", fix=[])))
    record = _osv(
        "PYSEC-2027-2",
        "examplelib",
        [{"introduced": "3.8.4"}, {"last_affected": "3.8.9"}, {"introduced": "3.10.6"}, {"last_affected": "3.13.0"}],
    )

    verdict = _judge_pip(report, lookups=_lookups("3.13.0", {"3.8.9": [record], "3.13.0": [record]}))

    assert not verdict.ok
    assert "stops applying after 3.8.9" in verdict.failures[0]


def test_last_affected_version_spelled_differently_from_the_newest_release_is_still_the_newest():
    report = _pip_report(_pip_dep("examplelib", "13.0.0", _pip_vuln("PYSEC-2027-2", fix=[])))
    record = _osv("PYSEC-2027-2", "examplelib", [{"introduced": "0"}, {"last_affected": "13.0"}])

    assert _judge_pip(report, lookups=_lookups("13.0.0", {"13.0.0": [record]})).ok


def test_fixed_version_the_registry_never_published_is_not_a_fix():
    """Advisories sometimes name a fixed version that was never released."""
    record = _osv("GHSA-aaaa-bbbb-cccc", "deep-parser", [{"introduced": "0"}, {"fixed": "7.0.0-beta.5"}], ecosystem="npm")
    at_newest = {"6.1.6": [record]}

    unpublished = _judge_npm(_one_npm_advisory(), _lookups("6.1.6", at_newest, published=["6.1.6", "7.0.0-beta.2"]))
    released = _judge_npm(_one_npm_advisory(), _lookups("6.1.6", at_newest, published=["6.1.6", "7.0.0-beta.5"]))
    not_told = _judge_npm(_one_npm_advisory(), _lookups("6.1.6", at_newest, published=None))

    assert unpublished.ok
    assert "7.0.0-beta.5" in unpublished.without_fix[0] and "does not have" in unpublished.without_fix[0]
    assert not released.ok
    assert not not_told.ok


# --- A range the database stores but does not apply -----------------------------------


def test_advisory_the_database_lists_at_the_newest_release_is_fixable_when_its_own_range_ends_below_it():
    """The database files some advisories as "from 0 on" and keeps the real end beside the range.

    Its query then says every later release is affected. npm states the true range
    in its report, so a newest release outside that range is a published fix.
    """
    report = _npm_report(
        {
            "deep-parser": {
                "name": "deep-parser",
                "via": [_npm_advisory("deep-parser", "GHSA-aaaa-bbbb-cccc", ">=0.0.0 <1.0.0")],
                "fixAvailable": {"name": "deep-parser", "version": "5.4.1", "isSemVerMajor": True},
            }
        }
    )
    open_ended = _osv("GHSA-aaaa-bbbb-cccc", "deep-parser", [{"introduced": "0.0.0"}], ecosystem="npm")

    verdict = _judge_npm(report, _lookups("5.4.1", {"5.4.1": [open_ended]}))

    assert not verdict.ok
    assert "5.4.1" in verdict.failures[0] and "outside" in verdict.failures[0]
    assert verdict.without_fix == []


def test_bound_the_database_keeps_beside_the_range_is_applied():
    """The same advisory shape with no range from the tool: the stored bound decides."""
    bounded = _osv("PYSEC-2027-2", "examplelib", [{"introduced": "0"}], ends="< 1.0.0")
    report = _pip_report(_pip_dep("examplelib", "0.8.6", _pip_vuln("PYSEC-2027-2", fix=[])))

    beyond = _judge_pip(report, lookups=_lookups("5.4.1", {"0.8.6": [bounded], "5.4.1": [bounded]}))
    within = _judge_pip(report, lookups=_lookups("0.9.0", {"0.8.6": [bounded], "0.9.0": [bounded]}))

    assert not beyond.ok
    assert "< 1.0.0" in beyond.failures[0]
    assert within.ok
    assert len(within.without_fix) == 1


@pytest.mark.parametrize("ends", ["<= 1.0.0", "< 1.0.1"])
def test_bound_that_still_covers_the_newest_release_leaves_the_advisory_unfixed(ends):
    bounded = _osv("PYSEC-2027-2", "examplelib", [{"introduced": "0"}], ends=ends)

    assert _judge_pip(UNFIXED_BY_TOOL, lookups=_lookups("1.0.0", {"1.0.0": [bounded]})).ok


@pytest.mark.parametrize(
    ("report", "lookups"),
    [
        pytest.param(
            UNFIXED_BY_TOOL,
            _lookups("1.0.0", {"1.0.0": [_osv("PYSEC-2027-2", "examplelib", [{"introduced": "0"}], ends="about 1.x")]}),
            id="a stored bound that cannot be read",
        ),
        pytest.param(
            UNFIXED_BY_TOOL,
            _lookups("1.0.0", {"1.0.0": [_osv("PYSEC-2027-2", "examplelib", [{"introduced": "0"}], ends="< 0.5.0")]}),
            id="a stored bound below the installed version, which is the newest",
        ),
        pytest.param(
            _pip_report(_pip_dep("examplelib", "1.0.0", _pip_vuln("PYSEC-2027-2", fix=[]))),
            _lookups("2024.custom", {"1.0.0": [OPEN_RECORD], "2024.custom": [_osv("PYSEC-2027-2", "examplelib", [{"introduced": "0"}], ends="< 3.0.0")]}),
            id="a newest release whose version cannot be ordered",
        ),
    ],
)
def test_range_that_does_not_add_up_counts_as_fixable(report, lookups):
    verdict = _judge_pip(report, lookups=lookups)

    assert not verdict.ok
    assert verdict.without_fix == []
    assert any("could not be confirmed" in line for line in verdict.notes)


def test_npm_range_the_script_cannot_read_counts_as_fixable():
    report = _npm_report(
        {
            "deep-parser": {
                "name": "deep-parser",
                "via": [_npm_advisory("deep-parser", "GHSA-aaaa-bbbb-cccc", "1.x || ^2.0.0")],
                "fixAvailable": False,
            }
        }
    )

    verdict = _judge_npm(report, NPM_STILL_AFFECTED)

    assert not verdict.ok
    assert any("could not be confirmed" in line for line in verdict.notes)


def test_fix_recorded_only_as_a_source_commit_is_not_a_published_release():
    record = {
        "id": "PYSEC-2027-2",
        "affected": [
            {
                "package": {"name": "examplelib", "ecosystem": "PyPI"},
                "ranges": [
                    {"type": "GIT", "events": [{"introduced": "0"}, {"fixed": "0f3c1d2"}]},
                    {"type": "ECOSYSTEM", "events": [{"introduced": "0"}]},
                ],
            }
        ],
    }

    assert _judge_pip(UNFIXED_BY_TOOL, lookups=_lookups("1.0.0", {"1.0.0": [record]})).ok


def test_fixed_version_recorded_for_a_different_package_does_not_count():
    record = _osv("PYSEC-2027-2", "examplelib", [{"introduced": "0"}])
    record["affected"].append(
        {"package": {"name": "otherlib", "ecosystem": "PyPI"}, "ranges": [{"events": [{"fixed": "3.0.0"}]}]}
    )

    assert _judge_pip(UNFIXED_BY_TOOL, lookups=_lookups("1.0.0", {"1.0.0": [record]})).ok


@pytest.mark.parametrize(
    "lookups",
    [
        pytest.param(_lookups(None, {"1.0.0": [OPEN_RECORD]}), id="registry gives no newest release"),
        pytest.param(_lookups("1.0.0", unreachable=True), id="database gives no answer"),
        pytest.param(_lookups("1.0.0", {}), id="database does not list it for the installed version"),
        pytest.param(
            _lookups("1.0.0", {"1.0.0": [_osv("PYSEC-2027-2", "otherlib", [{"introduced": "0"}])]}),
            id="record never names the package",
        ),
    ],
)
def test_question_that_cannot_be_answered_counts_as_fixable(lookups):
    """Unknown is not "no fix": when the answer cannot be had, or does not add up, stay red."""
    verdict = _judge_pip(UNFIXED_BY_TOOL, lookups=lookups)

    assert not verdict.ok
    assert verdict.without_fix == []
    assert any("could not be confirmed" in line and "PYSEC-2027-2" in line for line in verdict.notes)


def test_finding_nobody_resolved_is_red_not_green():
    findings, _ = watch.read_pip_report(UNFIXED_BY_TOOL)

    verdict = watch.judge(findings, [], scope="python", today=TODAY)

    assert not verdict.ok


def test_lookups_are_made_once_per_package_and_only_when_the_tool_names_no_fix():
    calls: list[tuple] = []

    def latest(ecosystem, package):
        calls.append(("latest", ecosystem, package))
        return "1.0.0"

    def affecting(ecosystem, package, version):
        calls.append(("affecting", ecosystem, package, version))
        # The database spells the name its own way; names are compared the way the index does.
        return [
            _osv("PYSEC-2027-2", "example_lib", [{"introduced": "0"}]),
            _osv("PYSEC-2027-3", "Example-Lib", [{"introduced": "0"}]),
        ]

    report = _pip_report(
        _pip_dep("Example.Lib", "1.0.0", _pip_vuln("PYSEC-2027-2", fix=[]), _pip_vuln("PYSEC-2027-3", fix=[])),
        _pip_dep("fixedlib", "1.0.0", _pip_vuln("PYSEC-2027-1", fix=["1.0.1"])),
    )
    findings, _ = watch.read_pip_report(report)

    resolved, notes = watch.resolve_fixes(findings, latest, affecting)

    assert calls == [("latest", "PyPI", "example-lib"), ("affecting", "PyPI", "example-lib", "1.0.0")]
    assert [finding.has_fix for finding in resolved] == [False, False, True]
    assert notes == []


def test_installed_and_newest_versions_are_both_asked_about_when_they_differ():
    asked: list[str] = []

    def affecting(_ecosystem, _package, version):
        asked.append(version)
        return [OPEN_RECORD]

    findings, _ = watch.read_pip_report(UNFIXED_BY_TOOL)

    watch.resolve_fixes(findings, lambda _ecosystem, _package: "1.4.0", affecting)

    assert sorted(asked) == ["1.0.0", "1.4.0"]


@pytest.mark.parametrize("fix_lists", [([], ["1.0.1"]), (["1.0.1"], [])])
def test_one_advisory_reported_twice_is_counted_once_and_keeps_the_fix_either_copy_names(fix_lists):
    """pip-audit can list one advisory twice for a package, one copy without its fix."""
    first, second = fix_lists
    report = _pip_report(
        _pip_dep(
            "examplelib",
            "1.0.0",
            _pip_vuln("PYSEC-2027-1", fix=first, aliases=["CVE-2027-1"]),
            _pip_vuln("PYSEC-2027-1", fix=second, aliases=["GHSA-aaaa-bbbb-cccc"]),
        )
    )

    verdict = _judge_pip(report, lookups=STILL_AFFECTED)

    assert len(verdict.failures) == 1
    assert "1.0.1" in verdict.failures[0]
    assert "CVE-2027-1" in verdict.failures[0] and "GHSA-aaaa-bbbb-cccc" in verdict.failures[0]
    assert verdict.without_fix == []


def test_clean_report_passes():
    verdict = _judge_pip(_pip_report(_pip_dep("examplelib", "1.0.1")))

    assert verdict.ok
    assert verdict.failures == verdict.without_fix == verdict.excepted == []


def test_dependency_the_tool_could_not_audit_fails():
    """A skipped package was not checked, so the report cannot be read as clean."""
    report = _pip_report({"name": "privatelib", "skip_reason": "not found on PyPI"})

    verdict = _judge_pip(report)

    assert not verdict.ok
    assert "privatelib" in verdict.failures[0]
    assert "not found on PyPI" in verdict.failures[0]


def test_report_that_is_not_a_pip_audit_report_is_refused():
    findings, problems = watch.read_pip_report({"error": "connection reset"})

    assert findings == []
    assert problems and "pip-audit" in problems[0]


def test_report_that_lists_no_packages_at_all_is_not_a_clean_audit():
    findings, problems = watch.read_pip_report({"dependencies": [], "fixes": []})

    assert findings == []
    assert problems and "no packages" in problems[0]


def test_dependency_with_no_version_in_the_report_fails():
    """The advisory database answers a nonsense version with records, so a missing one must not be guessed."""
    report = _pip_report({"name": "examplelib", "vulns": [_pip_vuln("PYSEC-2027-2", fix=[])]})

    findings, problems = watch.read_pip_report(report)

    assert findings == []
    assert problems and "examplelib" in problems[0] and "version" in problems[0]


def test_audit_must_cover_every_pin_in_the_constraints_file():
    """What is audited has to be what is installed, or the green means nothing."""
    pins = watch.pins_from_constraints(
        "# header\nexamplelib==1.0.1\nSecond_Lib==2.0\n\nthird.lib==3.1.4\n"
    )
    report = _pip_report(_pip_dep("examplelib", "1.0.1"), _pip_dep("second-lib", "9.9"))

    problems = watch.pins_the_audit_missed(pins, report)

    assert pins == {"examplelib": "1.0.1", "second-lib": "2.0", "third-lib": "3.1.4"}
    assert len(problems) == 2
    assert any("second-lib" in line and "2.0" in line and "9.9" in line for line in problems)
    assert any("third-lib" in line for line in problems)


def test_constraints_line_that_is_not_an_exact_pin_is_refused():
    with pytest.raises(ValueError, match="floating>=1.0"):
        watch.pins_from_constraints("examplelib==1.0.1\nfloating>=1.0\n")


# --- The exceptions file --------------------------------------------------------------


def test_dated_exception_keeps_the_watch_green_and_shows_what_it_covers():
    verdict = _judge_pip(FIXABLE, [_exception()])

    assert verdict.ok
    assert len(verdict.excepted) == 1
    assert "2027-01-15" in verdict.excepted[0]
    assert "waiting for 2.0.1" in verdict.excepted[0]
    assert "fixed in 1.0.1" in verdict.excepted[0]


def test_exception_must_name_the_advisory_by_the_id_the_watch_prints():
    """Alias lists get merged across advisories, so an alias must not widen an exception."""
    report = _pip_report(
        _pip_dep(
            "examplelib",
            "1.0.0",
            _pip_vuln("PYSEC-2027-1", fix=["1.0.1"], aliases=["CVE-2027-0001"]),
            _pip_vuln("PYSEC-2027-5", fix=["1.0.2"], aliases=["CVE-2027-0001"]),
        )
    )

    by_alias = _judge_pip(report, [_exception(id="CVE-2027-0001")])
    by_id = _judge_pip(report, [_exception(id="pysec-2027-1")])

    assert len(by_alias.failures) == 2
    assert any("CVE-2027-0001 is another name for PYSEC-2027-1" in line for line in by_alias.notes)
    assert len(by_id.failures) == 1
    assert "PYSEC-2027-5" in by_id.failures[0]


def test_exception_holds_on_its_recheck_date_and_fails_the_day_after():
    assert _judge_pip(FIXABLE, [_exception()], today=date(2027, 1, 15)).ok

    lapsed = _judge_pip(FIXABLE, [_exception()], today=date(2027, 1, 16))
    assert not lapsed.ok
    assert lapsed.excepted == []
    assert any("2027-01-15" in line and "re-check" in line for line in lapsed.failures)
    assert any("fixed in 1.0.1" in line for line in lapsed.failures)


def test_lapsed_exception_fails_even_after_its_advisory_is_gone():
    """A date that has passed is a promise nobody kept; a clean audit does not excuse it."""
    verdict = _judge_pip(_pip_report(_pip_dep("examplelib", "1.0.1")), [_exception()], today=date(2027, 2, 1))

    assert not verdict.ok
    assert "PYSEC-2027-1" in verdict.failures[0]


def test_exception_for_another_package_or_scope_does_not_apply():
    assert not _judge_pip(FIXABLE, [_exception(package="otherlib")]).ok
    assert not _judge_pip(FIXABLE, [_exception(scope="npm:frontend")]).ok


def test_lapsed_exception_in_another_scope_fails_that_scope_only():
    report = _pip_report(_pip_dep("examplelib", "1.0.1"))

    verdict = _judge_pip(report, [_exception(scope="npm:frontend")], today=date(2027, 2, 1))

    assert verdict.ok


def test_unused_exception_is_mentioned_but_does_not_fail():
    verdict = _judge_pip(_pip_report(_pip_dep("examplelib", "1.0.1")), [_exception()])

    assert verdict.ok
    assert any("PYSEC-2027-1" in line and "remove" in line for line in verdict.notes)


@pytest.mark.parametrize(
    ("overrides", "needle"),
    [
        ({"reason": "  "}, "reason"),
        ({"recheck_by": "soon"}, "recheck_by"),
        ({"recheck_by": None}, "recheck_by"),
        ({"added": "01/01/2027"}, "added"),
        ({"id": ""}, "id"),
        ({"package": ""}, "package"),
        ({"scope": "npm:frontned"}, "scope"),
        ({"recheck_by": "9999-12-31"}, "90 days"),
        ({"added": "2026-12-20", "recheck_by": "2026-12-19"}, "before"),
        ({"added": "2027-01-03", "recheck_by": "2027-01-15"}, "future"),
    ],
)
def test_malformed_exception_is_refused_in_every_scope(overrides, needle):
    """An entry the watch cannot read, or one with no real deadline, must not quietly apply."""
    entries, problems = watch.load_exceptions(
        {"exceptions": [_exception(**overrides)]}, known_scopes=SCOPES, today=TODAY
    )

    assert entries == []
    assert len(problems) == 1
    assert needle in problems[0]


def test_exception_for_an_advisory_with_no_fix_is_called_unneeded():
    entry = _exception(id="PYSEC-2027-2")

    verdict = _judge_pip(UNFIXED_BY_TOOL, [entry], lookups=STILL_AFFECTED)

    assert verdict.ok
    assert verdict.excepted == []
    assert any("not needed" in line and "remove it" in line for line in verdict.notes)


def test_python_exception_matches_a_name_however_the_index_spells_it():
    report = _pip_report(_pip_dep("Example_Lib", "1.0.0", _pip_vuln("PYSEC-2027-1", fix=["1.0.1"])))

    assert _judge_pip(report, [_exception(package="example.lib")]).ok


def test_exception_may_run_ninety_days_and_may_be_dated_a_day_ahead_of_utc():
    """The longest wait allowed is accepted, and so is a date written in a time zone ahead of UTC."""
    longest = _exception(added="2027-01-01", recheck_by="2027-04-01")
    tomorrow = _exception(id="PYSEC-2027-8", added="2027-01-02", recheck_by="2027-01-20")

    entries, problems = watch.load_exceptions(
        {"exceptions": [longest, tomorrow]}, known_scopes=SCOPES, today=TODAY
    )

    assert problems == []
    assert len(entries) == 2


def test_exceptions_file_of_the_wrong_shape_is_refused():
    entries, problems = watch.load_exceptions(["not", "an", "object"], known_scopes={"python"}, today=TODAY)

    assert entries == []
    assert problems


# --- npm: what `npm audit --json` reports ---------------------------------------------


def _npm_advisory(name: str, ghsa: str, vulnerable: str, *, title: str | None = None, cwe=()) -> dict:
    return {
        "source": 1234567,
        "name": name,
        "dependency": name,
        "title": title or f"{name} does something unsafe",
        "url": f"https://github.com/advisories/{ghsa}",
        "severity": "high",
        "cwe": list(cwe),
        "range": vulnerable,
    }


def _npm_report(vulnerabilities: dict) -> dict:
    return {"auditReportVersion": 2, "vulnerabilities": vulnerabilities, "metadata": {}}


def _one_npm_advisory(*, fix_available: object = True, title: str | None = None, cwe=()) -> dict:
    return _npm_report(
        {
            "deep-parser": {
                "name": "deep-parser",
                "via": [_npm_advisory("deep-parser", "GHSA-aaaa-bbbb-cccc", "<=6.1.6", title=title, cwe=cwe)],
                "fixAvailable": fix_available,
            }
        }
    )


NPM_RECORD = _osv("GHSA-aaaa-bbbb-cccc", "deep-parser", [{"introduced": "0"}], ecosystem="npm")
NPM_STILL_AFFECTED = _lookups("6.1.6", {"6.1.6": [NPM_RECORD]})
NPM_FIXED_IN_NEWEST = _lookups("6.1.7")


def _judge_npm(report: dict, lookups, exceptions: list[dict] | None = None, *, scope="npm:frontend"):
    findings, problems = watch.read_npm_report(report)
    return _judge(findings, problems, exceptions, lookups=lookups, scope=scope, today=TODAY)


def test_npm_advisory_with_a_published_fix_fails_even_when_npm_offers_no_upgrade():
    """npm says "no fix available" when a parent package pins the bad version.

    The fixed release still exists and an override can reach it, so the watch asks
    whether the newest release is still affected, not whether npm can get there.
    """
    verdict = _judge_npm(_one_npm_advisory(fix_available=False), NPM_FIXED_IN_NEWEST)

    assert not verdict.ok
    assert "deep-parser" in verdict.failures[0]
    assert "GHSA-aaaa-bbbb-cccc" in verdict.failures[0]


def test_npm_advisory_is_listed_but_does_not_fail_while_the_newest_release_is_affected():
    verdict = _judge_npm(_one_npm_advisory(fix_available=True), NPM_STILL_AFFECTED)

    assert verdict.ok
    assert len(verdict.without_fix) == 1


def test_npm_record_that_ends_at_a_last_affected_version_is_fixed_once_a_newer_release_exists():
    """The database writes some advisories as "last affected 3.9.19" and never adds a fix."""
    verdict = _judge_npm(_one_npm_advisory(), _lookups("6.2.0"))

    assert not verdict.ok
    assert "6.2.0" in verdict.failures[0]


@pytest.mark.parametrize(
    "report",
    [
        pytest.param(_one_npm_advisory(title="Malicious Package in deep-parser"), id="by its title"),
        pytest.param(_one_npm_advisory(title="Embedded Malicious Code in deep-parser"), id="by another title"),
        pytest.param(_one_npm_advisory(title="Malware in deep-parser"), id="by a third title"),
        pytest.param(_one_npm_advisory(cwe=["CWE-506"]), id="by its weakness class"),
    ],
)
def test_malicious_package_fails_although_no_fixed_release_exists(report):
    """There is never a fixed release of malware; the fix is to remove it."""
    verdict = _judge_npm(report, NPM_STILL_AFFECTED)

    assert not verdict.ok
    assert verdict.without_fix == []
    assert "malicious package: remove it" in verdict.failures[0]


def test_package_the_database_alone_marks_as_malicious_fails():
    marked = {**NPM_RECORD, "database_specific": {"cwe_ids": ["CWE-506"]}}

    verdict = _judge_npm(_one_npm_advisory(), _lookups("6.1.6", {"6.1.6": [marked]}))

    assert not verdict.ok
    assert "malicious package" in verdict.failures[0]


def test_malware_id_from_the_python_audit_fails_too():
    report = _pip_report(_pip_dep("examplelib", "1.0.0", _pip_vuln("MAL-2027-77", fix=[])))
    record = _osv("MAL-2027-77", "examplelib", [{"introduced": "0"}])

    verdict = _judge_pip(report, lookups=_lookups("1.0.0", {"1.0.0": [record]}))

    assert not verdict.ok
    assert verdict.notes == []
    assert "malicious package" in verdict.failures[0]


def test_malicious_package_can_still_be_left_in_place_by_a_dated_exception():
    """A wrong malware flag happens; the way past it is a written, dated decision."""
    allowed = _exception(id="GHSA-aaaa-bbbb-cccc", package="deep-parser", scope="npm:frontend")

    verdict = _judge_npm(_one_npm_advisory(cwe=["CWE-506"]), NPM_STILL_AFFECTED, [allowed])

    assert verdict.ok
    assert "malicious package" in verdict.excepted[0]


def test_ordinary_advisory_that_mentions_a_malicious_input_is_not_treated_as_malware():
    report = _one_npm_advisory(title="deep-parser: a malicious selector exhausts memory")

    assert _judge_npm(report, NPM_STILL_AFFECTED).ok


def test_npm_packages_affected_only_through_another_package_are_not_counted_again():
    report = _npm_report(
        {
            "deep-parser": {
                "name": "deep-parser",
                "via": [_npm_advisory("deep-parser", "GHSA-aaaa-bbbb-cccc", "<6.1.6")],
                "fixAvailable": True,
            },
            "ui-kit": {"name": "ui-kit", "via": ["deep-parser"], "fixAvailable": True},
            "app-shell": {"name": "app-shell", "via": ["ui-kit"], "fixAvailable": True},
        }
    )

    verdict = _judge_npm(report, NPM_FIXED_IN_NEWEST)

    assert len(verdict.failures) == 1


def test_npm_exception_applies_in_its_own_lockfile_only():
    allowed = _exception(id="GHSA-aaaa-bbbb-cccc", package="deep-parser", scope="npm:frontend")

    assert _judge_npm(_one_npm_advisory(), NPM_FIXED_IN_NEWEST, [allowed]).ok
    assert not _judge_npm(_one_npm_advisory(), NPM_FIXED_IN_NEWEST, [allowed], scope="npm:.").ok


def test_npm_exception_names_one_package_exactly():
    """npm treats lodash-template and lodash.template as two packages, and one advisory can name both."""
    report = _npm_report(
        {
            "deep.parser": {
                "name": "deep.parser",
                "via": [_npm_advisory("deep.parser", "GHSA-aaaa-bbbb-cccc", "<=6.1.6")],
                "fixAvailable": True,
            }
        }
    )
    other_package = _exception(id="GHSA-aaaa-bbbb-cccc", package="deep-parser", scope="npm:frontend")
    same_package = _exception(id="GHSA-aaaa-bbbb-cccc", package="deep.parser", scope="npm:frontend")

    assert not _judge_npm(report, NPM_FIXED_IN_NEWEST, [other_package]).ok
    assert _judge_npm(report, NPM_FIXED_IN_NEWEST, [same_package]).ok


def test_npm_report_whose_own_total_disagrees_with_its_list_is_refused():
    report = {"auditReportVersion": 2, "vulnerabilities": {}, "metadata": {"vulnerabilities": {"total": 3}}}

    findings, problems = watch.read_npm_report(report)

    assert findings == []
    assert problems and "3" in problems[0]


def test_npm_error_output_is_not_read_as_a_clean_report():
    findings, problems = watch.read_npm_report({"error": {"code": "ENOTFOUND", "summary": "network"}})

    assert findings == []
    assert problems and "npm audit" in problems[0]


# --- Ordering versions, only to cross-check what the database says ------------------------

PEP_440_ORDER = [
    "1.dev0", "1.0.dev456", "1.0a1", "1.0a2.dev456", "1.0a12.dev456", "1.0a12", "1.0b1.dev456", "1.0b2",
    "1.0b2.post345.dev456", "1.0b2.post345", "1.0rc1.dev456", "1.0rc1", "1.0", "1.0.post456.dev34",
    "1.0.post456", "1.0.15", "1.1.dev1", "2.0", "1!0.5",
]  # fmt: skip
SEMVER_ORDER = [
    "0.0.1-security", "0.0.1", "1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta", "1.0.0-beta", "1.0.0-beta.2",
    "1.0.0-beta.11", "1.0.0-rc.1", "1.0.0", "1.0.1", "1.2.0", "2.0.0-0", "2.0.0", "10.0.0",
]  # fmt: skip


@pytest.mark.parametrize(("ecosystem", "ordered"), [("PyPI", PEP_440_ORDER), ("npm", SEMVER_ORDER)])
def test_versions_are_ordered_the_way_each_ecosystem_orders_them(ecosystem, ordered):
    for position, lower in enumerate(ordered):
        assert watch.compare_versions(ecosystem, lower, lower) == 0
        for higher in ordered[position + 1 :]:
            assert watch.compare_versions(ecosystem, lower, higher) == -1, (lower, higher)
            assert watch.compare_versions(ecosystem, higher, lower) == 1, (higher, lower)


@pytest.mark.parametrize(
    ("ecosystem", "left", "right"),
    [
        ("PyPI", "1.0", "1.0.0"),
        ("PyPI", "1.0.0-beta.1", "1.0.0b1"),
        ("PyPI", "V1.0RC1", "1.0rc1"),
        ("PyPI", "1.0-1", "1.0.post1"),
        ("PyPI", "1.0+local.build", "1.0"),
        ("npm", "v1.2.3", "1.2.3"),
        ("npm", "1.2.3+build.7", "1.2.3"),
    ],
)
def test_versions_spelled_two_ways_are_the_same_version(ecosystem, left, right):
    assert watch.compare_versions(ecosystem, left, right) == 0


@pytest.mark.parametrize(
    ("ecosystem", "text"),
    [("PyPI", "2024.custom"), ("PyPI", ""), ("PyPI", "?"), ("npm", "1.2"), ("npm", "latest"), ("npm", "1.2.3.4")],
)
def test_version_that_cannot_be_read_is_never_ordered(ecosystem, text):
    assert watch.compare_versions(ecosystem, text, "1.0.0") is None
    assert watch.compare_versions(ecosystem, "1.0.0", text) is None


@pytest.mark.parametrize(
    ("version", "vulnerable", "expected"),
    [
        ("6.1.6", "<=6.1.6", True),
        ("6.1.7", "<=6.1.6", False),
        ("6.1.7", "<6.1.7", False),
        ("5.4.1", ">=0.0.0 <1.0.0", False),
        ("0.8.6", ">=0.0.0 <1.0.0", True),
        ("2.0.3", ">=1.0.0 <1.2.3 || >=2.0.0 <2.0.5", True),
        ("1.5.0", ">=1.0.0 <1.2.3 || >=2.0.0 <2.0.5", False),
        ("16.0.0-rc.2", ">=16.0.0-rc.1 <16.0.1", True),
        ("0.1.1", "=0.1.1", True),
        ("0.1.2", "0.1.1", False),
        ("3.0.0", ">=0", True),
        ("3.0.0", "*", True),
        ("3.0.0", "", True),
        ("3.0.0", ">= 1.0.0, < 2.0.0", False),
        ("3.0.0", "1.x", None),
        ("3.0.0", "^2.0.0", None),
        ("3.0.0", "<=2", None),
        ("not-a-version", "<2.0.0", None),
    ],
)
def test_npm_range_is_read_the_way_npm_reads_it_or_not_at_all(version, vulnerable, expected):
    assert watch.semver_satisfies(version, vulnerable) is expected


# --- Asking the registry and the advisory database ---------------------------------------


class _Reply:
    def __init__(self, payload: object):
        self._payload = json.dumps(payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def read(self, *_args):
        return self._payload


@pytest.mark.parametrize(
    "failure",
    [
        ConnectionResetError("reset"),
        http.client.RemoteDisconnected("closed"),
        http.client.IncompleteRead(b"partial"),
        urllib.error.URLError("no route"),
        TimeoutError("slow"),
    ],
)
def test_fetch_retries_a_dropped_connection_and_then_answers(failure):
    attempts = []

    def opener(_request, timeout):
        attempts.append(timeout)
        if len(attempts) < 3:
            raise failure
        return _Reply({"ok": True})

    assert watch.fetch_json("https://example.invalid/x", opener=opener, pause=lambda _s: None) == {"ok": True}
    assert len(attempts) == 3


def test_fetch_gives_up_quietly_so_the_caller_can_fail_closed():
    def opener(_request, timeout):
        raise ConnectionResetError("reset")

    assert watch.fetch_json("https://example.invalid/x", opener=opener, pause=lambda _s: None) is None


@pytest.mark.parametrize(("status", "tries"), [(404, 1), (400, 1), (429, 3), (503, 3)])
def test_fetch_retries_a_busy_server_but_not_a_plain_refusal(status, tries):
    """A package the registry does not have will not appear on a second try; a busy server may answer."""
    attempts = []

    def opener(request, timeout):
        attempts.append(1)
        raise urllib.error.HTTPError(request.full_url, status, "refused", None, None)

    assert watch.fetch_json("https://example.invalid/x", opener=opener, pause=lambda _s: None) is None
    assert len(attempts) == tries


def test_fetch_treats_an_answer_that_is_not_json_as_no_answer():
    class _Page(_Reply):
        def read(self, *_args):
            return b"<html>gateway error</html>"

    assert watch.fetch_json("https://example.invalid/x", opener=lambda _r, timeout: _Page({}), pause=lambda _s: None) is None


def test_fetch_sends_a_question_as_json_and_names_no_project():
    seen = []

    def opener(request, timeout):
        seen.append(request)
        return _Reply({"vulns": []})

    watch.fetch_json("https://example.invalid/x", body={"version": "1.0.0"}, opener=opener, pause=lambda _s: None)

    assert json.loads(seen[0].data) == {"version": "1.0.0"}
    assert seen[0].get_header("Content-type") == "application/json"
    assert seen[0].get_header("Accept") == "application/json"
    assert "tracelab" not in seen[0].get_header("User-agent").lower()

    watch.fetch_json("https://example.invalid/x", accept="application/x-short", opener=opener, pause=lambda _s: None)

    assert seen[1].get_header("Accept") == "application/x-short"
    assert seen[1].data is None


def test_registry_and_database_are_asked_under_the_names_they_use():
    asked: list[tuple[str, object]] = []

    def fetch(url, *, body=None, **_options):
        asked.append((url, body))
        if "pypi.org" in url:
            return {"info": {"version": "2.0.0"}}
        if "registry.npmjs.org" in url:
            return {"version": "5.1.2"}
        return {"vulns": [{"id": "GHSA-aaaa-bbbb-cccc"}]}

    assert watch.registry_latest("PyPI", "Example.Lib", fetch=fetch) == "2.0.0"
    assert watch.registry_latest("npm", "@scope/deep-parser", fetch=fetch) == "5.1.2"
    assert watch.osv_affecting("PyPI", "Example.Lib", "2.0.0", fetch=fetch) == [{"id": "GHSA-aaaa-bbbb-cccc"}]

    assert asked[0][0] == "https://pypi.org/pypi/example-lib/json"
    assert asked[1][0] == "https://registry.npmjs.org/@scope%2Fdeep-parser/latest"
    assert asked[2][1] == {"package": {"name": "example-lib", "ecosystem": "PyPI"}, "version": "2.0.0"}


def test_published_versions_come_from_each_registry_in_its_own_shape():
    asked: list[tuple[str, dict]] = []

    def fetch(url, **options):
        asked.append((url, options))
        if "pypi.org" in url:
            return {
                "info": {"version": "2.0.0"},
                "releases": {
                    "1.0.0": [{"yanked": False}],
                    "1.5.0": [{"yanked": True}, {"yanked": True}],
                    "1.9.0": [],
                    "2.0.0": [{"yanked": True}, {"yanked": False}],
                },
            }
        return {"dist-tags": {"latest": "5.1.2"}, "versions": {"5.1.1": {}, "5.1.2": {}}}

    assert watch.registry_versions("PyPI", "Example.Lib", fetch=fetch) == {"1.0.0", "2.0.0"}
    assert watch.registry_versions("npm", "@scope/deep-parser", fetch=fetch) == {"5.1.1", "5.1.2"}
    assert asked[0][0] == "https://pypi.org/pypi/example-lib/json"
    assert asked[1][0] == "https://registry.npmjs.org/@scope%2Fdeep-parser"
    assert asked[1][1] == {"accept": "application/vnd.npm.install-v1+json"}
    assert watch.registry_versions("npm", "deep-parser", fetch=lambda _url, **_options: None) is None
    assert watch.registry_versions("npm", "deep-parser", fetch=lambda _url, **_options: {"error": "not found"}) is None


def test_database_answer_spread_over_pages_is_read_to_the_end():
    marker = "more"
    pages = iter(
        [
            {"vulns": [{"id": "GHSA-1"}], "next_page_token": marker},
            {"vulns": [{"id": "GHSA-2"}]},
        ]
    )
    bodies = []

    def fetch(_url, *, body=None):
        bodies.append(body)
        return next(pages)

    assert watch.osv_affecting("npm", "deep-parser", "1.0.0", fetch=fetch) == [{"id": "GHSA-1"}, {"id": "GHSA-2"}]
    assert bodies[1] == {**bodies[0], "page_token": marker}


def test_database_that_cannot_be_reached_is_unknown_not_empty():
    assert watch.osv_affecting("npm", "deep-parser", "1.0.0", fetch=lambda _url, *, body=None: None) is None
    assert watch.registry_latest("npm", "deep-parser", fetch=lambda _url, *, body=None: None) is None


# --- Installed versus pinned ------------------------------------------------------------


def test_installed_set_must_equal_the_pinned_set():
    pins = {"examplelib": "1.0.1", "second-lib": "2.0", "third-lib": "3.1.4"}
    installed = {"examplelib": "1.0.1", "second-lib": "2.1", "stray-lib": "0.1"}

    problems = watch.compare_installed(installed, pins, subset=False)

    assert len(problems) == 3
    assert any("second-lib" in line and "2.1" in line and "2.0" in line for line in problems)
    assert any("stray-lib" in line and "not pinned" in line for line in problems)
    assert any("third-lib" in line and "not installed" in line for line in problems)


def test_runtime_only_install_may_hold_fewer_packages_but_no_strays():
    pins = {"examplelib": "1.0.1", "second-lib": "2.0"}

    assert watch.compare_installed({"examplelib": "1.0.1"}, pins, subset=True) == []
    assert watch.compare_installed({"examplelib": "1.0.1", "stray-lib": "0.1"}, pins, subset=True)


# --- The command line and this repository's own files -----------------------------------


def _run(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 -- fixed interpreter and script path, no outside input
        [sys.executable, str(SCRIPT), *arguments], capture_output=True, text=True, timeout=60, cwd=REPO_ROOT
    )


def _files(tmp_path, report: dict, *, fix_data: dict | None = None) -> list[str]:
    audit = tmp_path / "audit.json"
    audit.write_text(json.dumps(report))
    exceptions = tmp_path / "exceptions.json"
    exceptions.write_text(json.dumps({"exceptions": []}))
    canned = tmp_path / "fix-data.json"
    canned.write_text(json.dumps(fix_data or {"latest": {}, "affecting": {}}))
    return [
        "--audit-json", str(audit), "--exceptions", str(exceptions), "--fix-data", str(canned), "--today", "2027-01-01",
    ]  # fmt: skip


def test_command_exits_nonzero_and_names_what_to_fix(tmp_path):
    result = _run("pip", *_files(tmp_path, FIXABLE))

    assert result.returncode == 1
    assert "examplelib" in result.stdout
    assert "PYSEC-2027-1" in result.stdout


def test_command_exits_zero_and_still_prints_advisories_that_have_no_fix(tmp_path):
    report = _pip_report(_pip_dep("examplelib", "1.0.0", _pip_vuln("PYSEC-2027-2", fix=[])))
    fix_data = {
        "latest": {"PyPI:examplelib": "1.0.0"},
        "affecting": {"PyPI:examplelib@1.0.0": [_osv("PYSEC-2027-2", "examplelib", [{"introduced": "0"}])]},
    }

    result = _run("pip", *_files(tmp_path, report, fix_data=fix_data))

    assert result.returncode == 0, result.stdout + result.stderr
    assert "PYSEC-2027-2" in result.stdout
    assert "no published fix" in result.stdout


def test_command_stays_red_when_it_has_no_answer_about_a_fix(tmp_path):
    report = _pip_report(_pip_dep("examplelib", "1.0.0", _pip_vuln("PYSEC-2027-2", fix=[])))

    result = _run("pip", *_files(tmp_path, report))

    assert result.returncode == 1
    assert "could not be confirmed" in result.stdout


def test_command_fails_when_the_audit_file_is_missing(tmp_path):
    result = _run("pip", "--audit-json", str(tmp_path / "absent.json"), "--today", "2027-01-01")

    assert result.returncode == 1
    assert "absent.json" in result.stdout + result.stderr


def test_command_reads_an_npm_report_with_saved_answers(tmp_path):
    fix_data = {"latest": {"npm:deep-parser": "6.1.6"}, "affecting": {"npm:deep-parser@6.1.6": [NPM_RECORD]}}

    listed = _run("npm", "--scope", "npm:frontend", *_files(tmp_path, _one_npm_advisory(), fix_data=fix_data))
    red = _run("npm", "--scope", "npm:frontend", *_files(tmp_path, _one_npm_advisory()))

    assert listed.returncode == 0, listed.stdout + listed.stderr
    assert "GHSA-aaaa-bbbb-cccc" in listed.stdout
    assert red.returncode == 1


def test_command_takes_published_versions_from_the_saved_answers(tmp_path):
    record = _osv("GHSA-aaaa-bbbb-cccc", "deep-parser", [{"introduced": "0"}, {"fixed": "7.0.0-beta.5"}], ecosystem="npm")
    fix_data = {
        "latest": {"npm:deep-parser": "6.1.6"},
        "affecting": {"npm:deep-parser@6.1.6": [record]},
        "versions": {"npm:deep-parser": ["6.1.6", "7.0.0-beta.2"]},
    }

    listed = _run("npm", "--scope", "npm:frontend", *_files(tmp_path, _one_npm_advisory(), fix_data=fix_data))
    del fix_data["versions"]
    red = _run("npm", "--scope", "npm:frontend", *_files(tmp_path, _one_npm_advisory(), fix_data=fix_data))

    assert listed.returncode == 0, listed.stdout + listed.stderr
    assert red.returncode == 1


def test_every_tracked_npm_lockfile_is_a_watched_scope():
    """A lockfile added later must join the watch without anyone remembering to add it."""
    tracked = subprocess.run(  # noqa: S603 -- fixed git command, no outside input
        ["git", "ls-files", "--", "*package-lock.json"],  # noqa: S607 -- git comes from PATH
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        check=True,
    ).stdout.split()

    directories = watch.lockfile_dirs(REPO_ROOT)

    assert sorted(directories) == sorted(str(Path(path).parent) for path in tracked)
    assert {".", "frontend", "packages/tracelab-mcp"} <= set(directories)


def test_this_repositorys_constraints_file_is_fully_pinned():
    pins = watch.pins_from_constraints((REPO_ROOT / "constraints.txt").read_text())

    assert len(pins) > 50
    assert "fastapi" in pins


def test_this_repositorys_exceptions_file_is_readable():
    raw = json.loads((REPO_ROOT / ".github" / "dependency-audit-exceptions.json").read_text())

    _entries, problems = watch.load_exceptions(raw, known_scopes=watch.known_scopes(REPO_ROOT), today=date.today())

    assert problems == []
