"""Collect and validate the portfolio's rolling public GitHub telemetry."""

import argparse
from datetime import date, datetime, timezone
from http.client import HTTPException
import json
import os
from os import replace
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from xml.etree import ElementTree

from generate_profile_assets import ROOT, TOKENS, telemetry_svg

API = "https://api.github.com"
DATA_FILE = "github-events.json"
SVG_FILE = "public-events.svg"
FILES = (DATA_FILE, SVG_FILE)
DIRECTORY = ROOT / "assets/telemetry"
ACCOUNT = TOKENS["identity"]["username"]
SCOPE = "GitHub public repositories and the limited public user-events feed"
POLICY = "Owned public repositories, including forks and archived repositories"
METRIC = "Latest public PushEvent by the account to a repository in that inventory, within the returned feed"
USER = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?")
REPO = re.compile(r"[A-Za-z0-9._-]{1,100}")
STAMP = "%Y-%m-%dT%H:%M:%SZ"
PAGE_BYTES = 4 * 1024 * 1024


class RefreshError(ValueError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


open_request = build_opener(NoRedirect()).open


def sources(account):
    if not isinstance(account, str) or not USER.fullmatch(account):
        raise RefreshError("Invalid GitHub account identifier")
    base = f"{API}/users/{account}"
    return {"repositories": f"{base}/repos?type=owner&per_page=100",
            "events": f"{base}/events/public?per_page=100"}


def api_page(url, token=None):
    parts = urlsplit(url)
    if (parts.scheme, parts.netloc) != ("https", "api.github.com"):
        raise RefreshError("Unexpected GitHub API destination")
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "public-profile-telemetry"}
    if token:
        if not re.fullmatch(r"[A-Za-z0-9_]+", token):
            raise RefreshError("Invalid telemetry credential format")
        headers["Authorization"] = f"Bearer {token}"
    for attempt in range(3):
        try:
            with open_request(Request(url, headers=headers), timeout=8) as response:
                raw = response.read(PAGE_BYTES + 1)
                if len(raw) > PAGE_BYTES:
                    raise RefreshError("GitHub API response exceeded the size limit")
                try:
                    return json.loads(raw), response.headers.get("Link", "")
                except (ValueError, UnicodeError):
                    raise RefreshError("Invalid GitHub API JSON") from None
        except HTTPError as exc:
            wait = (exc.headers or {}).get("Retry-After", "")
            remaining = (exc.headers or {}).get("X-RateLimit-Remaining")
            if exc.code == 429 or exc.code == 403 and (remaining == "0" or wait):
                raise RefreshError(f"GitHub API rate limit (HTTP {exc.code})") from None
            if not 500 <= exc.code <= 599 or wait or attempt == 2:
                raise RefreshError(f"GitHub API HTTP {exc.code}") from None
        except (URLError, OSError, HTTPException):
            if attempt == 2:
                raise RefreshError("GitHub API network error or timeout") from None
        time.sleep(2 ** attempt)


def pages(endpoint, request, limit):
    for page in range(1, limit + 1):
        payload, link = request(endpoint if page == 1 else f"{endpoint}&page={page}")
        matches = re.findall(r'<([^>]+)>;\s*rel="next"', link)
        if (not isinstance(payload, list) or len(payload) > 100
                or not all(isinstance(row, dict) for row in payload)
                or not payload and (page > 1 or matches)):
            raise RefreshError("Unexpected or incomplete GitHub API page")
        yield from payload
        if not matches:
            if re.search(r'rel\s*=\s*"?next\b', link):
                raise RefreshError("Malformed GitHub API next-page link")
            return
        next_url = urlsplit(matches[0])
        if (len(matches) != 1 or (next_url.scheme, next_url.netloc) != ("https", "api.github.com")
                or parse_qs(next_url.query).get("page") != [str(page + 1)] or page == limit):
            raise RefreshError("Invalid or incomplete GitHub API pagination")


def utc(value):
    if not isinstance(value, str):
        raise RefreshError("Missing GitHub UTC timestamp")
    try:
        parsed = datetime.strptime(value, STAMP).replace(tzinfo=timezone.utc)
    except ValueError:
        raise RefreshError("Invalid GitHub UTC timestamp") from None
    if parsed.strftime(STAMP) != value:
        raise RefreshError("Noncanonical GitHub UTC timestamp")
    return parsed


def collect(account, get_pages, now):
    endpoints = sources(account)
    repositories = {}
    seen = set()
    for row in get_pages(endpoints["repositories"]):
        owner = row.get("owner")
        name = row.get("name")
        if (not isinstance(owner, dict) or str(owner.get("login", "")).lower() != account.lower()
                or not isinstance(name, str) or not REPO.fullmatch(name)
                or type(row.get("private")) is not bool or type(row.get("fork")) is not bool):
            raise RefreshError("Unexpected repository record or account")
        key = name.lower()
        if key in seen:
            raise RefreshError("Duplicate repository in paginated inventory")
        seen.add(key)
        if not row["private"]:
            repositories[key] = (name, row["fork"])

    pushes = {}
    event_days = []
    for row in get_pages(endpoints["events"]):
        identifier, kind = row.get("id"), row.get("type")
        actor = row.get("actor")
        if (not isinstance(identifier, str) or not identifier.isascii() or not identifier.isdecimal()
                or not isinstance(kind, str) or not kind or type(row.get("public")) is not bool
                or not isinstance(actor, dict) or str(actor.get("login", "")).lower() != account.lower()):
            raise RefreshError("Unexpected public event record or account")
        occurred = utc(row.get("created_at"))
        event_days.append(occurred.date().isoformat())
        if kind != "PushEvent" or not row["public"]:
            continue
        repo = row.get("repo")
        full_name = repo.get("name") if isinstance(repo, dict) else None
        if not isinstance(full_name, str) or full_name.count("/") != 1:
            raise RefreshError("Public push event has no repository name")
        owner, name = full_name.split("/")
        if owner.lower() != account.lower() or name.lower() not in repositories:
            continue
        candidate = (occurred, repositories[name.lower()][0])
        if identifier in pushes and pushes[identifier] != candidate:
            raise RefreshError("Conflicting duplicate GitHub push event")
        pushes[identifier] = candidate

    captured = now()
    latest = max(pushes.values(), default=None)
    capture_time = utc(captured)
    if (event_days and max(event_days) > capture_time.date().isoformat()) or (latest and latest[0] > capture_time):
        raise RefreshError("Push event occurs after the capture time")
    forks = sum(is_fork for _, is_fork in repositories.values())
    return {
        "schemaVersion": 2,
        "account": account,
        "sources": endpoints,
        "capturedAt": captured,
        "scope": SCOPE,
        "repositoryPolicy": POLICY,
        "pushMetric": METRIC,
        "eventPeriodUtc": {"from": min(event_days), "through": max(event_days)} if event_days else None,
        "repositories": {"public": len(repositories), "nonFork": len(repositories) - forks, "forks": forks},
        "latestPush": {"repository": latest[1], "day": latest[0].date().isoformat()} if latest else None,
    }


def validate_snapshot(snapshot, account):
    fields = {"schemaVersion", "account", "sources", "capturedAt", "scope", "repositoryPolicy",
              "pushMetric", "eventPeriodUtc", "repositories", "latestPush", "artworkBytes"}
    if (not isinstance(snapshot, dict) or snapshot.keys() != fields or snapshot["schemaVersion"] != 2
            or snapshot["account"] != account or snapshot["sources"] != sources(account)
            or (snapshot["scope"], snapshot["repositoryPolicy"], snapshot["pushMetric"]) != (SCOPE, POLICY, METRIC)):
        raise RefreshError("Invalid telemetry schema, account or provenance")
    count = snapshot["repositories"]
    if (not isinstance(count, dict) or count.keys() != {"public", "nonFork", "forks"}
            or any(type(value) is not int or not 0 <= value <= 2000 for value in count.values())
            or count["nonFork"] + count["forks"] != count["public"]):
        raise RefreshError("Inconsistent public repository counts")
    captured = utc(snapshot["capturedAt"]).date()
    period = snapshot["eventPeriodUtc"]
    if period is not None:
        if (not isinstance(period, dict) or period.keys() != {"from", "through"}
                or not all(isinstance(day, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) for day in period.values())):
            raise RefreshError("Invalid returned feed period")
        try:
            first, last = (date.fromisoformat(period[field]) for field in ("from", "through"))
        except ValueError:
            raise RefreshError("Invalid returned feed date") from None
        if not first <= last <= captured:
            raise RefreshError("Inconsistent returned feed period")
    push = snapshot["latestPush"]
    if push is not None:
        if (not isinstance(push, dict) or push.keys() != {"repository", "day"} or count["public"] == 0
                or not isinstance(push["repository"], str) or not REPO.fullmatch(push["repository"])
                or not isinstance(push["day"], str)):
            raise RefreshError("Invalid public push entry")
        try:
            day = date.fromisoformat(push["day"])
        except ValueError:
            raise RefreshError("Invalid public push UTC date") from None
        if day.isoformat() != push["day"] or period is None or not first <= day <= last:
            raise RefreshError("Public push date is inconsistent with capture")
    if type(snapshot["artworkBytes"]) is not int or not 0 < snapshot["artworkBytes"] <= TOKENS["budgetsBytes"]["svg"]:
        raise RefreshError("Invalid telemetry artwork byte count")


def bundle(snapshot):
    svg = telemetry_svg(snapshot).encode("utf-8")
    data = json.dumps({**snapshot, "artworkBytes": len(svg)}, ensure_ascii=False, indent=2) + "\n"
    return data.encode("utf-8"), svg


def validate_bundle(data, svg, account):
    try:
        snapshot = json.loads(data)
        validate_snapshot(snapshot, account)
        tree = ElementTree.fromstring(svg)
        allowed = {"svg", "title", "desc", "path", "rect", "circle", "text"}
        if (tree.tag != "{http://www.w3.org/2000/svg}svg"
                or any(node.tag.split("}")[-1] not in allowed for node in tree.iter())
                or bundle(snapshot) != (data, svg)):
            raise RefreshError("Telemetry dataset or SVG differs from deterministic rendering")
    except (json.JSONDecodeError, UnicodeError, ElementTree.ParseError):
        raise RefreshError("Invalid telemetry JSON or SVG") from None
    return snapshot


def read_bundle(folder):
    if (not folder.is_dir() or folder.is_symlink() or {p.name for p in folder.iterdir()} != set(FILES)
            or any(not (folder / name).is_file() or (folder / name).is_symlink() for name in FILES)):
        raise RefreshError("Unexpected telemetry bundle paths")
    return tuple((folder / name).read_bytes().replace(b"\r\n", b"\n") for name in FILES)


def write_bundle(folder, files):
    folder.mkdir(parents=True, exist_ok=True)
    lock = folder.parent / f".{folder.name}-refresh"
    lock.mkdir()
    try:
        if folder.is_symlink():
            raise RefreshError("Unexpected telemetry output path")
        if any(folder.iterdir()):
            read_bundle(folder)
            previous = tuple((folder / name).read_bytes() for name in FILES)
        else:
            previous = (None, None)
        with TemporaryDirectory(dir=folder.parent) as staging:
            staged = Path(staging)
            for name, content in zip(FILES, files, strict=True):
                (staged / name).write_bytes(content)
            installed = []
            try:
                for name in FILES:
                    replace(staged / name, folder / name)
                    installed.append(name)
            except OSError:
                for name, old in zip(FILES, previous, strict=True):
                    if name not in installed:
                        continue
                    if old is None:
                        (folder / name).unlink()
                    else:
                        (staged / name).write_bytes(old)
                        (staged / name).replace(folder / name)
                raise
    finally:
        lock.rmdir()


def refresh_bundle(account, baseline, output, collect_snapshot):
    previous_data, previous_svg = read_bundle(baseline)
    previous = validate_bundle(previous_data, previous_svg, account)
    fresh = collect_snapshot(account)
    if (fresh["repositories"], fresh["latestPush"]) == (previous["repositories"], previous["latestPush"]):
        return False
    if utc(fresh["capturedAt"]) <= utc(previous["capturedAt"]):
        raise RefreshError("New telemetry capture would move the snapshot clock backward")
    candidate = bundle(fresh)
    validate_bundle(*candidate, account)
    write_bundle(output, candidate)
    return True


def collect_public(account):
    endpoints = sources(account)
    token = os.environ.get("PROFILE_TELEMETRY_TOKEN")

    def get_pages(endpoint):
        limit = 3 if endpoint == endpoints["events"] else 20
        return pages(endpoint, lambda url: api_page(url, token), limit)

    return collect(account, get_pages, lambda: datetime.now(timezone.utc).strftime(STAMP))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account", default=ACCOUNT)
    parser.add_argument("--output", type=Path, default=DIRECTORY)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--initialize", action="store_true", help="Create a first snapshot in an empty folder")
    modes.add_argument("--check", type=Path, help="Validate the exact bundle without writing")
    modes.add_argument("--apply", type=Path, help="Validate a staged bundle and install the two files")
    args = parser.parse_args()
    try:
        if args.check:
            validate_bundle(*read_bundle(args.check), args.account)
            print("Telemetry dataset and artwork validated.")
        elif args.apply:
            candidate = read_bundle(args.apply)
            validate_bundle(*candidate, args.account)
            write_bundle(args.output, candidate)
            print("Validated telemetry bundle installed.")
        elif args.initialize:
            if args.output.exists() and any(args.output.iterdir()):
                raise RefreshError("Initialization requires an empty output folder")
            candidate = bundle(collect_public(args.account))
            validate_bundle(*candidate, args.account)
            write_bundle(args.output, candidate)
            print("Initial public GitHub snapshot created.")
        elif refresh_bundle(args.account, DIRECTORY, args.output, collect_public):
            print("Public telemetry metrics changed. Validated snapshot generated.")
        else:
            print("Public telemetry metrics unchanged. Prior capture date retained.")
    except RefreshError as exc:
        parser.exit(1, f"Telemetry refresh stopped: {exc}. Existing publication is untouched.\n")
    except (OSError, ValueError, KeyError):
        parser.exit(1, "Telemetry refresh stopped: invalid input or local filesystem failure. Revalidate the bundle.\n")


if __name__ == "__main__":
    main()
