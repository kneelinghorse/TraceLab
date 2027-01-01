#!/usr/bin/env python3
"""Decide whether a dependency audit turns the watch red.

The watch workflow runs `pip-audit` on constraints.txt and `npm audit` on every
tracked package-lock.json, prints each tool's own output in full, and then hands
the JSON report to this script. The script only decides the colour:

  red    an advisory that has a published fix and no dated exception;
         a package reported as malicious, unless a dated exception covers it;
         an exception whose re-check date has passed;
         an exceptions file, or an audit report, that cannot be read;
         a question about a fix that could not be answered.
  green  everything else. Advisories with no published fix are printed, not failed.

Whether a fix is published is not taken from the audit tools alone. pip-audit can
lose a fix when it folds two records of one advisory together, and npm's "fix
available" only says whether the current dependency ranges can reach one. So the
script asks the package registry for the newest release, and the OSV advisory
database which advisories apply to it. An advisory that applies to the installed
version and not to the newest release has a published fix.

The database's answer is cross-checked, because its query ignores an upper bound
it stores beside some ranges: a newest release outside that bound, or outside the
range npm itself prints, is not affected. Versions are ordered here only for that
cross-check; a version or range that cannot be read counts as "unknown", which is red.

Exceptions live in .github/dependency-audit-exceptions.json. Each names one
advisory in one package in one scope ("python", or "npm:<lockfile folder>") with
a reason and a re-check date at most 90 days after it was added. An exception is
the only way to leave a red finding in place, a malware report included, and it
is printed on every run. Nothing here removes a line from a tool's output.

Standard library only, so the watch has no dependencies of its own to audit.
"""

from __future__ import annotations

import argparse
import http.client
import json
import platform
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from importlib import metadata
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EXCEPTIONS = REPO_ROOT / ".github" / "dependency-audit-exceptions.json"
OSV_QUERY_URL = "https://api.osv.dev/v1/query"
PYPI_URL = "https://pypi.org/pypi/{name}/json"
NPM_URL = "https://registry.npmjs.org/{name}/latest"
NPM_DOCUMENT_URL = "https://registry.npmjs.org/{name}"
# The short form of npm's package document: the version list without each version's full manifest.
NPM_SHORT_DOCUMENT = "application/vnd.npm.install-v1+json"
# Where the GitHub advisory export keeps a range's real end when it has no fixed version.
STORED_BOUND = "last_known_affected_version_range"
USER_AGENT = "dependency-watch/1 (python-urllib)"
# An exception is a decision to wait, so it is decided again at least this often.
MAX_EXCEPTION_DAYS = 90
# Installed by the Python toolchain itself, never by this project's requirements.
TOOLCHAIN_PACKAGES = frozenset({"pip", "setuptools", "wheel"})
PROJECT_PACKAGE = "tracelab"
# How the advisory databases mark a package that is itself the attack.
MALICIOUS_CODE_CWE = "CWE-506"
MALICIOUS_ID_PREFIX = "MAL-"
MALICIOUS_TITLE = re.compile(r"\s*(embedded\s+)?(malicious\s+(package|code)|malware)\b", re.IGNORECASE)

# Newest release of a package, by (ecosystem, name). None: the registry did not say.
LatestLookup = Callable[[str, str], "str | None"]
# Advisory records that apply to (ecosystem, name, version). None: the database did not say.
AffectingLookup = Callable[[str, str, str], "list[dict] | None"]
# Every version the registry has published of (ecosystem, name). None: it did not say.
VersionsLookup = Callable[[str, str], "frozenset[str] | None"]


@dataclass(frozen=True)
class Finding:
    """One advisory against one package, as an audit tool reported it.

    has_fix is True when a fixed release is published, False when none is, and
    None while that is not known. Only an explicit False keeps a finding green.
    """

    package: str
    advisory: str
    ecosystem: str = "PyPI"
    installed: str = ""
    aliases: tuple[str, ...] = ()
    has_fix: bool | None = None
    detail: str = ""
    malicious: bool = False
    # npm only: the vulnerable range as npm's own report states it.
    vulnerable_range: str = ""

    @property
    def ids(self) -> frozenset[str]:
        return frozenset(value.upper() for value in (self.advisory, *self.aliases) if value)

    def line(self) -> str:
        known_as = f" ({', '.join(self.aliases)})" if self.aliases else ""
        detail = f": {self.detail}" if self.detail else ""
        warning = " | reported as a malicious package: remove it" if self.malicious else ""
        return f"{self.package}  {self.advisory}{known_as}{detail}{warning}"


@dataclass(frozen=True)
class ExceptionEntry:
    """A decision to leave one fixable advisory in place until a stated date."""

    advisory: str
    package: str
    scope: str
    reason: str
    added: date
    recheck_by: date

    def covers(self, finding: Finding, scope: str) -> bool:
        """An exception names an advisory by the id the watch prints first, never by an alias.

        The tools fold the alias lists of related advisories together, so matching
        on an alias would let one exception quietly cover a second advisory.
        """
        return (
            self.scope == scope
            and same_package(scope, self.package, finding.package)
            and self.advisory.upper() == finding.advisory.upper()
        )

    def label(self) -> str:
        return f"{self.package}  {self.advisory}"


@dataclass
class Verdict:
    failures: list[str] = field(default_factory=list)
    excepted: list[str] = field(default_factory=list)
    without_fix: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.failures


def normalize_name(name: str) -> str:
    """Compare package names the way the Python packaging index does."""
    return re.sub(r"[-_.]+", "-", name).lower()


def same_package(scope: str, left: str, right: str) -> bool:
    """Python names are compared the way the index does; npm names are exact.

    npm treats lodash-template and lodash.template as two packages, and one
    advisory can name both.
    """
    if scope == "python":
        return normalize_name(left) == normalize_name(right)
    return left == right


def names_malware(ids: Iterable[object], *, title: str = "", weaknesses: object = None) -> bool:
    """True when an advisory says the package itself is malicious, not merely flawed."""
    classes = weaknesses if isinstance(weaknesses, list | tuple) else ()
    return (
        any(str(value).upper().startswith(MALICIOUS_ID_PREFIX) for value in ids)
        or any(str(value).upper() == MALICIOUS_CODE_CWE for value in classes)
        or bool(MALICIOUS_TITLE.match(title or ""))
    )


# --- Reading the audit tools' reports ---------------------------------------------------


def read_pip_report(report: object) -> tuple[list[Finding], list[str]]:
    """Turn a `pip-audit --format json` report into findings, plus anything unreadable.

    A finding with no fix named by the tool is left undecided (has_fix None):
    pip-audit can drop a fix, so resolve_fixes checks before it is called unfixable.
    """
    if not isinstance(report, dict) or not isinstance(report.get("dependencies"), list):
        return [], ["The pip-audit report has no dependency list, so nothing was audited."]
    if not report["dependencies"]:
        return [], ["The pip-audit report lists no packages, so nothing was audited."]

    findings: dict[tuple[str, str], Finding] = {}
    problems: list[str] = []
    for dependency in report["dependencies"]:
        name = str(dependency.get("name", "?"))
        if "skip_reason" in dependency:
            problems.append(f"{name} could not be audited: {dependency['skip_reason']}")
            continue
        version = dependency.get("version")
        if not isinstance(version, str) or not version.strip():
            problems.append(f"{name} has no version in the audit report, so it was not checked.")
            continue
        for vuln in dependency.get("vulns") or []:
            advisory = str(vuln.get("id", "?"))
            fixes = [str(fixed) for fixed in vuln.get("fix_versions") or []]
            aliases = tuple(sorted(str(alias) for alias in vuln.get("aliases") or []))
            detail = f"installed {version}, fixed in {', '.join(fixes)}" if fixes else f"installed {version}"
            has_fix: bool | None = True if fixes else None
            key = (normalize_name(name), advisory.upper())
            earlier = findings.get(key)
            if earlier is not None:
                # The same advisory listed twice: keep every alias, and a fix if either copy names one.
                aliases = tuple(sorted({*earlier.aliases, *aliases}))
                if earlier.has_fix and not has_fix:
                    has_fix, detail = True, earlier.detail
            findings[key] = Finding(
                package=name,
                advisory=advisory,
                ecosystem="PyPI",
                installed=version,
                aliases=aliases,
                has_fix=has_fix,
                detail=detail,
                malicious=names_malware([advisory, *aliases]),
            )
    return list(findings.values()), problems


def read_npm_report(report: object) -> tuple[list[Finding], list[str]]:
    """Turn an `npm audit --json` report into findings whose fix status is not yet known.

    A package listed only because it depends on an affected one carries package
    names, not advisories, in `via`; it adds no finding of its own. The report
    does not say which version is installed, so these findings carry none.
    """
    if not isinstance(report, dict) or "auditReportVersion" not in report:
        summary = ""
        if isinstance(report, dict) and report.get("error"):
            summary = f" ({json.dumps(report['error'])[:300]})"
        return [], [f"The npm audit report is not an audit result, so nothing was audited{summary}."]

    listed = report.get("vulnerabilities")
    if not isinstance(listed, dict):
        return [], ["The npm audit report has no list of affected packages, so nothing was audited."]
    counted = ((report.get("metadata") or {}).get("vulnerabilities") or {}).get("total")
    if isinstance(counted, int) and not isinstance(counted, bool) and counted != len(listed):
        return [], [
            f"The npm audit report counts {counted} affected packages and lists {len(listed)}, so it cannot be relied on."
        ]

    findings: dict[tuple[str, str], Finding] = {}
    for entry in listed.values():
        for via in entry.get("via") or []:
            if not isinstance(via, dict):
                continue
            package = str(via.get("name") or entry.get("name") or "?")
            url = str(via.get("url") or "")
            advisory = url.rstrip("/").rsplit("/", 1)[-1] if url else str(via.get("source", "?"))
            title = str(via.get("title") or "")
            detail = f"{via.get('severity', '?')}, affects {via.get('range', '?')}: {title}".rstrip(": ")
            findings.setdefault(
                (package, advisory.upper()),
                Finding(
                    package=package,
                    advisory=advisory,
                    ecosystem="npm",
                    detail=detail,
                    malicious=names_malware([advisory], title=title, weaknesses=via.get("cwe")),
                    vulnerable_range=str(via.get("range") or ""),
                ),
            )
    return list(findings.values()), []


# --- Asking the registry and the advisory database ------------------------------------------


def fetch_json(
    url: str,
    *,
    body: dict | None = None,
    accept: str = "application/json",
    opener: Callable = urllib.request.urlopen,
    pause: Callable[[float], object] = time.sleep,
    attempts: int = 3,
) -> object:
    """GET a URL, or POST it a JSON body, and return the decoded answer.

    None means no answer was had, whatever the cause; callers treat that as
    "unknown" and stay red. A dropped connection is tried again; a plain refusal
    (for example a package the registry does not have) is not.
    """
    data = None if body is None else json.dumps(body).encode()
    headers = {"Accept": accept, "User-Agent": USER_AGENT}
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers)  # noqa: S310 -- fixed https origins
    for attempt in range(attempts):
        try:
            with opener(request, timeout=30) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as error:
            if error.code != 429 and error.code < 500:
                return None
        except (OSError, http.client.HTTPException, ValueError):
            pass
        if attempt + 1 < attempts:
            pause(2 * (attempt + 1))
    return None


def _registry_name(ecosystem: str, package: str) -> str:
    return normalize_name(package) if ecosystem == "PyPI" else package


def registry_latest(ecosystem: str, package: str, *, fetch: Callable = fetch_json) -> str | None:
    """The newest release the package's registry offers. None: it could not be asked."""
    name = _registry_name(ecosystem, package)
    if ecosystem == "PyPI":
        answer = fetch(PYPI_URL.format(name=urllib.parse.quote(name, safe="")))
        version = (answer.get("info") or {}).get("version") if isinstance(answer, dict) else None
    elif ecosystem == "npm":
        answer = fetch(NPM_URL.format(name=urllib.parse.quote(name, safe="@")))
        version = answer.get("version") if isinstance(answer, dict) else None
    else:
        return None
    return version if isinstance(version, str) and version else None


def registry_versions(ecosystem: str, package: str, *, fetch: Callable = fetch_json) -> frozenset[str] | None:
    """Every version the registry offers of this package. None: it could not be asked.

    A release whose every file is yanked, or that has no files, is not offered.
    """
    name = _registry_name(ecosystem, package)
    if ecosystem == "PyPI":
        answer = fetch(PYPI_URL.format(name=urllib.parse.quote(name, safe="")))
        releases = answer.get("releases") if isinstance(answer, dict) else None
        if not isinstance(releases, dict):
            return None
        return frozenset(
            version
            for version, files in releases.items()
            if isinstance(files, list) and any(isinstance(file, dict) and not file.get("yanked") for file in files)
        )
    if ecosystem == "npm":
        answer = fetch(NPM_DOCUMENT_URL.format(name=urllib.parse.quote(name, safe="@")), accept=NPM_SHORT_DOCUMENT)
        versions = answer.get("versions") if isinstance(answer, dict) else None
        return frozenset(versions) if isinstance(versions, dict) and versions else None
    return None


def osv_affecting(ecosystem: str, package: str, version: str, *, fetch: Callable = fetch_json) -> list[dict] | None:
    """Every advisory record the OSV database applies to this version. None: it could not be asked."""
    query: dict = {"package": {"name": _registry_name(ecosystem, package), "ecosystem": ecosystem}, "version": version}
    records: list[dict] = []
    for _page in range(50):
        answer = fetch(OSV_QUERY_URL, body=query)
        if not isinstance(answer, dict):
            return None
        records += [record for record in answer.get("vulns") or [] if isinstance(record, dict)]
        token = answer.get("next_page_token")
        if not token:
            return records
        query = {**query, "page_token": token}
    return None


# --- Ordering versions, only to cross-check the database ------------------------------------

_PEP_440 = re.compile(
    r"""v?
    (?:(?P<epoch>\d+)!)?
    (?P<release>\d+(?:\.\d+)*)
    (?:[-_.]?(?P<pre>alpha|a|beta|b|preview|pre|c|rc)[-_.]?(?P<pre_n>\d*))?
    (?P<post>-(?P<post_bare>\d+)|[-_.]?(?:post|rev|r)[-_.]?(?P<post_n>\d*))?
    (?P<dev>[-_.]?dev[-_.]?(?P<dev_n>\d*))?
    (?:\+[a-z0-9]+(?:[-_.][a-z0-9]+)*)?
    """,
    re.VERBOSE | re.IGNORECASE,
)
_PEP_440_PHASE = {"a": 0, "alpha": 0, "b": 1, "beta": 1, "c": 2, "rc": 2, "pre": 2, "preview": 2}
_SEMVER = re.compile(r"v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?(?:\+[0-9A-Za-z.-]+)?")


def _pep_440_key(text: str) -> tuple | None:
    """A sort key for a Python version, following PEP 440. None: not a version this reads."""
    match = _PEP_440.fullmatch(text.strip())
    if match is None:
        return None
    release = [int(part) for part in match.group("release").split(".")]
    while release and release[-1] == 0:
        release.pop()
    phase = match.group("pre")
    post = match.group("post") is not None
    dev = match.group("dev") is not None
    if phase is not None:
        pre_key = (0, _PEP_440_PHASE[phase.lower()], int(match.group("pre_n") or 0))
    elif dev and not post:
        pre_key = (-1, 0, 0)  # 1.0.dev1 sorts before every pre-release of 1.0
    else:
        pre_key = (1, 0, 0)
    post_key = (1, int(match.group("post_bare") or match.group("post_n") or 0)) if post else (0, 0)
    dev_key = (0, int(match.group("dev_n") or 0)) if dev else (1, 0)
    return (int(match.group("epoch") or 0), tuple(release), pre_key, post_key, dev_key)


def _semver_key(text: str) -> tuple | None:
    """A sort key for an npm version, following semver precedence. None: not a full version."""
    match = _SEMVER.fullmatch(text.strip())
    if match is None:
        return None
    release = (int(match.group(1)), int(match.group(2)), int(match.group(3)))
    if match.group(4) is None:
        return (release, 1, ())
    tags = tuple((0, int(tag), "") if tag.isdigit() else (1, 0, tag) for tag in match.group(4).split("."))
    return (release, 0, tags)


def compare_versions(ecosystem: str, left: str, right: str) -> int | None:
    """-1, 0 or 1 as left sorts before, with or after right. None: one of them cannot be read."""
    key = _pep_440_key if ecosystem == "PyPI" else _semver_key if ecosystem == "npm" else None
    if key is None:
        return None
    left_key, right_key = key(left), key(right)
    if left_key is None or right_key is None:
        return None
    return (left_key > right_key) - (left_key < right_key)


def semver_satisfies(version: str, vulnerable: str) -> bool | None:
    """Whether an npm version lies in a range as npm's audit report writes it.

    Reads comparator sets joined by "||" (">=1.0.0 <1.2.3 || >=2.0.0 <2.0.5"),
    which is the only form the advisory feed uses. Pre-releases are ordinary
    versions here, as they are to npm's audit. None: the version, or any part of
    the range, is in a form this does not read.
    """
    text = re.sub(r"(<=|>=|<|>|=)\s+", r"\1", vulnerable.replace(",", " ")).strip()
    if _semver_key(version) is None:
        return None
    if text in {"", "*"}:
        return True
    alternatives: list[list[tuple[str, str]]] = []
    for alternative in text.split("||"):
        comparators: list[tuple[str, str]] = []
        for comparator in alternative.split():
            parsed = re.fullmatch(r"(<=|>=|<|>|=)?(\S+)", comparator)
            if parsed is None:
                return None
            operator, operand = parsed.group(1) or "=", parsed.group(2)
            if operator == ">=" and re.fullmatch(r"\d+(\.\d+)?", operand):
                operand += ".0" * (2 - operand.count("."))  # ">=0" is exactly ">=0.0.0"
            if _semver_key(operand) is None:
                return None
            comparators.append((operator, operand))
        alternatives.append(comparators)

    def holds(operator: str, operand: str) -> bool:
        order = compare_versions("npm", version, operand)
        return {"<": order == -1, "<=": order in (-1, 0), ">": order == 1, ">=": order in (0, 1), "=": order == 0}[operator]

    return any(all(holds(*comparator) for comparator in comparators) for comparators in alternatives)


def inside_bound(ecosystem: str, version: str, bound: str) -> bool | None:
    """Whether a version lies under a stored upper bound such as "< 1.0.0". None: it cannot be told."""
    parsed = re.fullmatch(r"\s*(<=|<)\s*(\S+)\s*", bound)
    if parsed is None:
        return None
    order = compare_versions(ecosystem, version, parsed.group(2))
    if order is None:
        return None
    return order == -1 or (order == 0 and parsed.group(1) == "<=")


def _is_offered(ecosystem: str, version: str, offered: frozenset[str]) -> bool:
    return version in offered or any(compare_versions(ecosystem, version, other) == 0 for other in offered)


# --- Reading advisory records ----------------------------------------------------------------


def _record_id(record: dict) -> str:
    return str(record.get("id") or "").upper()


def package_entries(record: dict, ecosystem: str, package: str) -> list[dict]:
    """The parts of a record that are about this package. Empty: the record never names it."""
    wanted = _registry_name(ecosystem, package)
    entries = []
    for affected in record.get("affected") or []:
        described = (affected.get("package") or {}) if isinstance(affected, dict) else {}
        if described.get("ecosystem") != ecosystem:
            continue
        if _registry_name(ecosystem, str(described.get("name") or "")) == wanted:
            entries.append(affected)
    return entries


def release_events(entries: list[dict]) -> list[tuple[str, str]]:
    """("fixed" | "last_affected", version) for every release range in these entries.

    A fix recorded only as a source commit is not a release and is left out.
    """
    events: list[tuple[str, str]] = []
    for entry in entries:
        for version_range in entry.get("ranges") or []:
            if str(version_range.get("type") or "").upper() == "GIT":
                continue
            for event in version_range.get("events") or []:
                for kind in ("fixed", "last_affected"):
                    if kind in event:
                        events.append((kind, str(event[kind])))
    return events


def resolve_fixes(
    findings: list[Finding],
    latest_release: LatestLookup,
    affecting: AffectingLookup,
    published: VersionsLookup | None = None,
) -> tuple[list[Finding], list[str]]:
    """Decide, for every finding the tool left open, whether a fixed release is published.

    The advisory database is asked which records apply to the installed version
    and which to the newest release. A record of this advisory that applies to the
    first and not the second has a fix. Records are matched by their own id against
    the ids the tool gave, so a neighbouring advisory that merely lists this one as
    an alias cannot stand in for it.

    The database's word that a record reaches the newest release is checked against
    the bound the record stores beside its range, and against the range npm prints;
    a newest release outside either is not affected. When it is affected, a later
    fixed version the registry offers, or an earlier end to the affected stretch,
    still counts as a fix. Anything that cannot be asked, read or reconciled is
    counted as fixable, with a note.
    """
    resolved: list[Finding] = []
    notes: list[str] = []
    newest: dict[tuple[str, str], str | None] = {}
    listed: dict[tuple[str, str, str], list[dict] | None] = {}
    offered: dict[tuple[str, str], frozenset[str] | None] = {}

    def newest_release(ecosystem: str, name: str) -> str | None:
        if (ecosystem, name) not in newest:
            newest[(ecosystem, name)] = latest_release(ecosystem, name)
        return newest[(ecosystem, name)]

    def records_for(ecosystem: str, name: str, version: str) -> list[dict] | None:
        if (ecosystem, name, version) not in listed:
            listed[(ecosystem, name, version)] = affecting(ecosystem, name, version)
        return listed[(ecosystem, name, version)]

    def versions_offered(ecosystem: str, name: str) -> frozenset[str] | None:
        if (ecosystem, name) not in offered:
            offered[(ecosystem, name)] = published(ecosystem, name) if published is not None else None
        return offered[(ecosystem, name)]

    def unknown(finding: Finding, why: str) -> Finding:
        notes.append(
            f"{finding.package}  {finding.advisory}: a published fix could not be confirmed either way "
            f"({why}), so it is counted as fixable."
        )
        return replace(finding, has_fix=True)

    def decide(finding: Finding) -> Finding:
        ecosystem, name = finding.ecosystem, _registry_name(finding.ecosystem, finding.package)
        latest = newest_release(ecosystem, name)
        if latest is None:
            return unknown(finding, "the registry did not name the newest release")
        at_latest = records_for(ecosystem, name, latest)
        if at_latest is None:
            return unknown(finding, "the advisory database did not answer")
        listed_at_latest = [record for record in at_latest if _record_id(record) in finding.ids]

        if finding.installed:
            at_installed = at_latest if finding.installed == latest else records_for(ecosystem, name, finding.installed)
            if at_installed is None:
                return unknown(finding, "the advisory database did not answer")
            applies = [record for record in at_installed if _record_id(record) in finding.ids]
            if not applies:
                return unknown(finding, f"the advisory database does not list it for {finding.installed}")
        else:
            # npm's report gives one advisory id and no installed version.
            applies = listed_at_latest

        # Which of the listed records really reach the newest release.
        still: list[tuple[dict, list[dict]]] = []
        beyond: list[str] = []
        for record in listed_at_latest:
            entries = package_entries(record, ecosystem, name)
            if not entries:
                return unknown(finding, f"{record.get('id')} does not name the package")
            for entry in entries:
                bound = (entry.get("database_specific") or {}).get(STORED_BOUND)
                if not bound:
                    continue
                inside = inside_bound(ecosystem, latest, str(bound))
                if inside is None:
                    return unknown(finding, f"the range {bound!r} of {record.get('id')} could not be compared with {latest}")
                if not inside:
                    beyond.append(f"{record.get('id')} ends at {bound}")
                    break
            else:
                still.append((record, entries))
        if still and finding.vulnerable_range:
            inside = semver_satisfies(latest, finding.vulnerable_range)
            if inside is None:
                return unknown(finding, f"the range {finding.vulnerable_range!r} could not be compared with {latest}")
            if not inside:
                beyond.append(f"it covers {finding.vulnerable_range}")
                still = []

        malicious = finding.malicious or any(
            names_malware(
                [record.get("id"), *(record.get("aliases") or [])],
                title=str(record.get("summary") or ""),
                weaknesses=(record.get("database_specific") or {}).get("cwe_ids"),
            )
            for record in [*applies, *listed_at_latest]
        )

        still_ids = {_record_id(record) for record, _entries in still}
        if finding.installed:
            gone = sorted({str(record.get("id")) for record in applies if _record_id(record) not in still_ids})
        else:
            gone = [] if still else [finding.advisory]
        if gone:
            if finding.installed and (
                finding.installed == latest or compare_versions(ecosystem, finding.installed, latest) == 0
            ):
                return unknown(finding, f"its recorded range does not reach {latest}, the newest release and the one installed")
            if beyond:
                reason = f"is outside the advisory's range ({'; '.join(beyond)})"
            elif [advisory.upper() for advisory in gone] == [finding.advisory.upper()]:
                reason = "is not listed as affected"
            else:
                reason = f"is not listed as affected under {', '.join(gone)}"
            detail = f"{finding.detail}; the newest release, {latest}, {reason}"
            return replace(finding, has_fix=True, detail=detail, malicious=malicious)

        # The newest release is affected. A release without the advisory may still exist.
        ways_out: list[str] = []
        never_released: list[str] = []
        for _record, entries in still:
            for kind, version in release_events(entries):
                behind = compare_versions(ecosystem, version, finding.installed) if finding.installed else None
                if kind == "fixed":
                    if behind in (-1, 0):
                        continue  # a fix at or below what is installed is not an upgrade
                    available = versions_offered(ecosystem, name)
                    if available is not None and not _is_offered(ecosystem, version, available):
                        never_released.append(version)
                        continue
                    ways_out.append(f"fixed in {version}")
                elif version != latest and compare_versions(ecosystem, version, latest) not in (0, 1) and behind != -1:
                    ways_out.append(f"it stops applying after {version}")
        if ways_out:
            detail = (
                f"{finding.detail}; the newest release, {latest}, is still listed as affected, "
                f"but a release without it exists: {', '.join(sorted(set(ways_out)))}"
            )
            return replace(finding, has_fix=True, detail=detail, malicious=malicious)
        detail = f"{finding.detail}; no fixed release: the newest release, {latest}, is still listed as affected"
        if never_released:
            detail += (
                f" (the advisory names {', '.join(sorted(set(never_released)))} as fixed, "
                "which the registry does not have)"
            )
        return replace(finding, has_fix=False, detail=detail, malicious=malicious)

    for finding in findings:
        resolved.append(finding if finding.has_fix is not None else decide(finding))
    return resolved, notes


# --- The exceptions file ------------------------------------------------------------------


def _parse_day(value: object) -> date | None:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def load_exceptions(
    raw: object, *, known_scopes: set[str], today: date
) -> tuple[list[ExceptionEntry], list[str]]:
    """Read the exceptions file. Anything it cannot read is a problem, never a silent skip."""
    if not isinstance(raw, dict) or not isinstance(raw.get("exceptions"), list):
        return [], ['The exceptions file must be an object with an "exceptions" list.']

    entries: list[ExceptionEntry] = []
    problems: list[str] = []
    for position, item in enumerate(raw["exceptions"], start=1):
        label = f"Exception {position}"
        if not isinstance(item, dict):
            problems.append(f"{label} is not an object.")
            continue
        missing = [
            key for key in ("id", "package", "scope", "reason") if not str(item.get(key) or "").strip()
        ]
        added, recheck_by = _parse_day(item.get("added")), _parse_day(item.get("recheck_by"))
        if added is None:
            missing.append("added (a YYYY-MM-DD date)")
        if recheck_by is None:
            missing.append("recheck_by (a YYYY-MM-DD date)")
        if missing or added is None or recheck_by is None:
            problems.append(f"{label} is missing or has an unreadable {', '.join(missing)}.")
            continue
        if item["scope"] not in known_scopes:
            problems.append(
                f"{label} names the scope {item['scope']!r}, which is not one of {', '.join(sorted(known_scopes))}."
            )
            continue
        if recheck_by < added:
            problems.append(
                f"{label} has a recheck_by ({recheck_by.isoformat()}) before its added date ({added.isoformat()})."
            )
            continue
        # One day of slack: the date is written in local time and read here in UTC.
        if added > today + timedelta(days=1):
            problems.append(f"{label} has an added date in the future ({added.isoformat()}).")
            continue
        if (recheck_by - added).days > MAX_EXCEPTION_DAYS:
            problems.append(
                f"{label} asks to wait {(recheck_by - added).days} days. An exception lasts at most "
                f"{MAX_EXCEPTION_DAYS} days from its added date; after that it is decided again."
            )
            continue
        entries.append(
            ExceptionEntry(
                advisory=str(item["id"]).strip(),
                package=str(item["package"]).strip(),
                scope=item["scope"],
                reason=str(item["reason"]).strip(),
                added=added,
                recheck_by=recheck_by,
            )
        )
    return entries, problems


def judge(findings: list[Finding], exceptions: list[ExceptionEntry], *, scope: str, today: date) -> Verdict:
    """Decide the colour for one scope."""
    verdict = Verdict()
    in_scope = [entry for entry in exceptions if entry.scope == scope]
    used: set[ExceptionEntry] = set()

    for entry in in_scope:
        if today > entry.recheck_by:
            verdict.failures.append(
                f"The re-check date has passed for {entry.label()} "
                f"({entry.recheck_by.isoformat()}): fix it, or decide again and set a new date. "
                f"Its reason was: {entry.reason}"
            )

    for finding in sorted(findings, key=lambda item: (normalize_name(item.package), item.advisory)):
        # Only a confirmed "no fixed release" is listed without failing; unknown stays red.
        if finding.has_fix is False and not finding.malicious:
            verdict.without_fix.append(finding.line())
            continue
        covering = next((entry for entry in in_scope if entry.covers(finding, scope)), None)
        if covering is None or today > covering.recheck_by:
            verdict.failures.append(finding.line())
        else:
            verdict.excepted.append(
                f"{finding.line()} | left in place until {covering.recheck_by.isoformat()}: {covering.reason}"
            )
        if covering is not None:
            used.add(covering)

    for entry in in_scope:
        if entry in used or today > entry.recheck_by:
            continue
        on_package = [finding for finding in findings if same_package(scope, entry.package, finding.package)]
        named = next((finding for finding in on_package if entry.covers(finding, scope)), None)
        aliased = next((finding for finding in on_package if entry.advisory.upper() in finding.ids), None)
        if named is not None:
            verdict.notes.append(
                f"The exception for {entry.label()} is not needed: that advisory has no published fix, "
                "so it does not fail the watch. Please remove it."
            )
        elif aliased is not None:
            verdict.notes.append(
                f"The exception for {entry.label()} covers nothing: {entry.advisory} is another name for "
                f"{aliased.advisory}, and an exception has to name the id printed first."
            )
        else:
            verdict.notes.append(f"The exception for {entry.label()} matches nothing in this audit: remove it.")
    return verdict


# --- Pinned, audited and installed sets -----------------------------------------------------


def pins_from_constraints(text: str) -> dict[str, str]:
    """Read constraints.txt. Every line must be an exact `name==version` pin."""
    pins: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        match = re.fullmatch(r"([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;=<>!~,]+)", line)
        if match is None:
            raise ValueError(f"constraints line is not an exact pin: {line}")
        pins[normalize_name(match.group(1))] = match.group(2)
    return pins


def pins_the_audit_missed(pins: dict[str, str], report: dict) -> list[str]:
    """Every pin must appear in the audit at the pinned version."""
    audited = {
        normalize_name(str(dependency.get("name", ""))): str(dependency.get("version", ""))
        for dependency in report.get("dependencies") or []
    }
    problems = []
    for name, version in sorted(pins.items()):
        if name not in audited:
            problems.append(f"{name}=={version} is pinned but was not audited.")
        elif audited[name] != version:
            problems.append(f"{name} is pinned at {version} but was audited at {audited[name]}.")
    return problems


def compare_installed(installed: dict[str, str], pins: dict[str, str], *, subset: bool) -> list[str]:
    """Compare what an environment holds with what constraints.txt pins."""
    problems = []
    for name, version in sorted(installed.items()):
        if name not in pins:
            problems.append(f"{name}=={version} is installed but not pinned in constraints.txt.")
        elif pins[name] != version:
            problems.append(f"{name} is installed at {version} but pinned at {pins[name]}.")
    if not subset:
        for name, version in sorted(pins.items()):
            if name not in installed:
                problems.append(f"{name}=={version} is pinned but not installed.")
    return problems


def installed_packages() -> dict[str, str]:
    """Every distribution in this interpreter's environment except the toolchain and the project."""
    found: dict[str, str] = {}
    for distribution in metadata.distributions():
        name = distribution.metadata["Name"]
        if not name:
            continue
        normalized = normalize_name(name)
        if normalized in TOOLCHAIN_PACKAGES or normalized == PROJECT_PACKAGE:
            continue
        found[normalized] = distribution.version
    return found


def lockfile_dirs(repo_root: Path) -> list[str]:
    """Folders that hold a tracked package-lock.json, relative to the repository root."""
    listed = subprocess.run(  # noqa: S603 -- fixed git command, no outside input
        ["git", "ls-files", "-z", "--", "*package-lock.json"],  # noqa: S607 -- git comes from PATH
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    paths = [Path(path) for path in listed.split("\0") if path]
    return sorted(str(path.parent) for path in paths if path.name == "package-lock.json")


def known_scopes(repo_root: Path) -> set[str]:
    return {"python", *(f"npm:{directory}" for directory in lockfile_dirs(repo_root))}


# --- Command line ---------------------------------------------------------------------------


def _print_section(title: str, lines: list[str]) -> None:
    if not lines:
        return
    print(f"\n{title}")
    for line in lines:
        print(f"  - {line}")


def _report(scope: str, verdict: Verdict) -> int:
    print(f"Dependency watch, scope {scope}")
    _print_section("Advisories with no published fix (listed, not failing):", verdict.without_fix)
    _print_section("Advisories left in place by a dated exception:", verdict.excepted)
    _print_section("Notes:", verdict.notes)
    if verdict.ok:
        print("\nGreen: no advisory with a published fix is outside the exceptions file.")
        return 0
    _print_section("RED. Each of these needs a fix or a dated exception:", verdict.failures)
    print(f"\nExceptions file: {DEFAULT_EXCEPTIONS.relative_to(REPO_ROOT)}")
    return 1


def _load_json(path: Path, what: str) -> tuple[object, list[str]]:
    try:
        return json.loads(path.read_text()), []
    except FileNotFoundError:
        return None, [f"{what} was not found at {path}."]
    except json.JSONDecodeError as error:
        return None, [f"{what} at {path} is not JSON: {error}."]


def _canned_lookups(data: object) -> tuple[LatestLookup, AffectingLookup, VersionsLookup]:
    """Registry and advisory answers read from a file, keyed "PyPI:name" and "PyPI:name@version"."""

    def table(key: str) -> dict:
        value = data.get(key) if isinstance(data, dict) else None
        return value if isinstance(value, dict) else {}

    latest, affecting, versions = table("latest"), table("affecting"), table("versions")

    def offered(ecosystem: str, name: str) -> frozenset[str] | None:
        listed = versions.get(f"{ecosystem}:{name}")
        return frozenset(str(version) for version in listed) if isinstance(listed, list) else None

    return (
        lambda ecosystem, name: latest.get(f"{ecosystem}:{name}"),
        lambda ecosystem, name, version: affecting.get(f"{ecosystem}:{name}@{version}"),
        offered,
    )


def _audit_command(args: argparse.Namespace) -> int:
    today = date.fromisoformat(args.today) if args.today else datetime.now(UTC).date()
    scope = args.scope or ("python" if args.command == "pip" else "")
    if not scope:
        print("--scope is required for npm, for example --scope npm:frontend")
        return 1

    problems: list[str] = []
    report, report_problems = _load_json(Path(args.audit_json), "The audit report")
    raw_exceptions, exception_file_problems = _load_json(Path(args.exceptions), "The exceptions file")
    problems += report_problems + exception_file_problems

    scopes = known_scopes(REPO_ROOT) | {scope}
    exceptions, exception_problems = (
        load_exceptions(raw_exceptions, known_scopes=scopes, today=today)
        if not exception_file_problems
        else ([], [])
    )
    problems += exception_problems

    lookups: tuple[LatestLookup, AffectingLookup, VersionsLookup] = (registry_latest, osv_affecting, registry_versions)
    if args.fix_data:
        canned, canned_problems = _load_json(Path(args.fix_data), "The saved registry and advisory answers")
        problems += canned_problems
        lookups = _canned_lookups(canned)

    findings: list[Finding] = []
    notes: list[str] = []
    if not report_problems:
        if args.command == "pip":
            findings, read_problems = read_pip_report(report)
            problems += read_problems
            if args.constraints and not read_problems:
                pins = pins_from_constraints(Path(args.constraints).read_text())
                problems += pins_the_audit_missed(pins, report)  # type: ignore[arg-type]
        else:
            findings, read_problems = read_npm_report(report)
            problems += read_problems
        findings, notes = resolve_fixes(findings, *lookups)

    verdict = judge(findings, exceptions, scope=scope, today=today)
    verdict.failures[:0] = problems
    verdict.notes.extend(notes)
    return _report(scope, verdict)


def _installed_command(args: argparse.Namespace) -> int:
    pins = pins_from_constraints(Path(args.constraints).read_text())
    problems = compare_installed(installed_packages(), pins, subset=args.subset)
    if problems:
        print("The installed packages are not the audited ones:")
        for line in problems:
            print(f"  - {line}")
        print("\nRegenerate the pins with scripts/update_constraints.sh and commit constraints.txt.")
        if not args.subset and (platform.system(), platform.machine()) != ("Linux", "x86_64"):
            print(
                "This is not Linux on x86-64, which the pins are resolved for and which the image and CI run. "
                "A pin can be absent on another platform without anything being wrong: compare with --subset here."
            )
        return 1
    print(f"Installed packages match constraints.txt ({len(pins)} pins).")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n", 1)[0])
    commands = parser.add_subparsers(dest="command", required=True)

    for name, description in (("pip", "Judge a pip-audit JSON report."), ("npm", "Judge an npm audit JSON report.")):
        audit = commands.add_parser(name, help=description)
        audit.add_argument("--audit-json", required=True, help="The tool's JSON report.")
        audit.add_argument("--scope", default="", help='"python", or "npm:<lockfile folder>".')
        audit.add_argument("--exceptions", default=str(DEFAULT_EXCEPTIONS))
        audit.add_argument("--today", default="", help="YYYY-MM-DD; defaults to today in UTC.")
        audit.add_argument(
            "--fix-data",
            default="",
            help="Read registry and advisory answers from this file and ask nothing over the network. "
            "For tests and for re-reading a saved audit; the watch workflow never passes it.",
        )
        if name == "pip":
            audit.add_argument("--constraints", default="", help="Check the audit covered every pin in this file.")
        audit.set_defaults(run=_audit_command)

    installed = commands.add_parser("installed", help="Compare this environment with constraints.txt.")
    installed.add_argument("--constraints", default=str(REPO_ROOT / "constraints.txt"))
    installed.add_argument("--subset", action="store_true", help="Allow pins that are not installed.")
    installed.set_defaults(run=_installed_command)

    lockfiles = commands.add_parser("lockfiles", help="Print the folders that hold a tracked package-lock.json.")
    lockfiles.set_defaults(run=lambda _args: print(json.dumps(lockfile_dirs(REPO_ROOT))) or 0)

    args = parser.parse_args(argv)
    return int(args.run(args))


if __name__ == "__main__":
    raise SystemExit(main())
