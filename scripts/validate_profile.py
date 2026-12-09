"""Check the assembled portfolio. Requires Mistune and, for raster media, Pillow."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
import json
from pathlib import Path, PurePosixPath
import re
import shlex
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, unquote, urldefrag, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

import mistune
import yaml

from update_telemetry import ACCOUNT, DATA_FILE, SVG_FILE, read_bundle, validate_bundle

ROOT = Path(__file__).resolve().parents[1]
SECTIONS = [
    "Engineer Profile", "Flagship System", "Engineered Systems", "Research & Development",
    "Engineering Domains", "Technology Matrix", "Achievements", "System Telemetry",
    "Engineering Terminal", "Communication Channels",
]
PROJECTS = {
    "Distributed Maritime Route Optimization Platform": "Functional prototype · Team project · Public WorldSmall scope",
    "HaloIsland": "Functional prototype · Source-only Windows overlay",
    "Intelligent Traffic Flow Management System": "Team functional prototype with integration requirements",
    "RL Liner Shipping Engine": "Research experiment · Team project",
    "Diabetic Retinopathy Detection": "Research experiment · Academic image grading",
}
SAFE_HTML = {
    "a", "blockquote", "br", "code", "details", "div", "em", "h1", "h2", "h3", "h4",
    "hr", "img", "li", "ol", "p", "picture", "pre", "source", "strong", "sub", "summary", "ul",
}
SAFE_SVG = {"svg", "title", "desc", "path", "rect", "circle", "text", "g", "line", "polyline", "polygon"}
PRIVATE_PATH = re.compile(r"(?:\b[A-Z]:[/\\]|(?<![\w:/])/(?:home|Users|mnt/[a-z])/|file://)", re.I)
SECRETS = re.compile(
    r"(?:-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----|\b(?:gh[pousr]_[A-Za-z0-9]{30,}"
    r"|github_pat_[A-Za-z0-9_]{30,}|AKIA[A-Z0-9]{16}|sk-[A-Za-z0-9_-]{24,})\b)"
)
WORKFLOW = ".github/workflows/update-telemetry.yml"
TELEMETRY_FILES = {f"assets/telemetry/{name}" for name in (DATA_FILE, SVG_FILE)}
PORTRAITS = {f"assets/profile/ascii-portrait.{kind}" for kind in ("png", "gif")}
PINNED_ACTIONS = {
    "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
    "actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9",
    "actions/download-artifact@9000827ccba6bdab643e8b6fd33ac0654aef8333",
}


class WorkflowLoader(yaml.BaseLoader):
    def construct_mapping(self, node, deep=False):
        keys = [self.construct_object(key, deep=deep) for key, _ in node.value]
        if len(keys) != len(set(keys)):
            raise ValueError("Duplicate YAML mapping key in workflow")
        return super().construct_mapping(node, deep=deep)


class Readme(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.headings = []
        self.heading = None
        self.comments = []
        self.text = []
        self.targets = []
        self.errors = []
        self.feed(html)
        self.close()

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag not in SAFE_HTML or any(key.startswith("on") or key == "style" for key in attrs):
            self.errors.append(f"Unsupported markup on <{tag}>")
        if tag in {"h1", "h2", "h3"}:
            self.heading = (tag, [])
        if tag == "img" and ("alt" not in attrs or not attrs.get("src")):
            self.errors.append("Image requires src and alt attributes")
        for key in ("href", "src"):
            if attrs.get(key):
                self.targets.append((attrs[key], tag == "img"))
        if tag == "source":
            for item in (attrs.get("srcset") or "").split(","):
                if item.strip():
                    self.targets.append((item.split()[0], True))

    def handle_endtag(self, tag):
        if self.heading and self.heading[0] == tag:
            self.headings.append((tag, "".join(self.heading[1]).strip()))
            self.heading = None

    def handle_data(self, data):
        self.text.append(data)
        if self.heading:
            self.heading[1].append(data)

    def handle_comment(self, data):
        self.comments.append(data.strip())


def exact_path(root, relative):
    parts = PurePosixPath(relative)
    if not relative or parts.is_absolute() or "\\" in relative or ".." in parts.parts:
        raise ValueError(f"Invalid repo-relative path {relative!r}")
    path = root
    for part in parts.parts:
        if not path.is_dir() or part not in {child.name for child in path.iterdir()}:
            raise ValueError(f"Missing path or wrong capitalization: {relative}")
        path = path / part
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"Path escapes checkout: {relative}")
    return path


def scan(content, name, errors):
    if PRIVATE_PATH.search(content):
        errors.append(f"Absolute private path in {name}")
    if SECRETS.search(content):
        errors.append(f"Possible credential in {name}")


def validate_workflow(root):
    text = exact_path(root, WORKFLOW).read_text(encoding="utf-8")
    errors = []
    scan(text, WORKFLOW, errors)
    workflow = yaml.load(text, Loader=WorkflowLoader)
    jobs = workflow["jobs"]
    collect = jobs["collect"]
    publish = jobs["publish"]
    if workflow["on"] != {"schedule": [{"cron": "23 4 * * *"}], "workflow_dispatch": ""}:
        errors.append("Workflow triggers must be schedule and input-free dispatch only")
    if (workflow["permissions"] != {"contents": "read"} or set(jobs) != {"collect", "publish"}
            or collect.get("permissions", {"contents": "read"}) != {"contents": "read"}
            or publish.get("permissions") != {"contents": "write"} or publish.get("needs") != "collect"):
        errors.append("Unexpected telemetry workflow permissions or publish dependency")
    if workflow["concurrency"] != {"group": "profile-telemetry", "cancel-in-progress": "false"}:
        errors.append("Unexpected telemetry workflow concurrency")
    guard = "github.repository == 'Ajaykumar-Mallameeda/Ajaykumar-Mallameeda' && github.ref == 'refs/heads/main'"
    if (collect.get("if") != guard or publish.get("if") != guard
            + " && needs.collect.outputs.changed == 'true' && vars.PROFILE_TELEMETRY_PUBLISH == 'true'"):
        errors.append("Workflow requires the expected repository, main branch and explicit publish opt-in")
    steps = collect["steps"] + publish["steps"]
    if any(job.get("timeout-minutes") != "5" or job.get("runs-on") != "ubuntu-24.04" for job in (collect, publish)):
        errors.append("Unexpected workflow runner or timeout")
    if {step["uses"] for step in steps if "uses" in step} != PINNED_ACTIONS:
        errors.append("Workflow action pins differ from the reviewed commit allowlist")
    if any(step.get("with") != {"ref": "${{ github.sha }}", "persist-credentials": "false"}
           for step in steps if step.get("uses", "").startswith("actions/checkout@")):
        errors.append("Workflow checkout must use the triggering SHA without persistent credentials")
    upload, download = collect["steps"][-1], publish["steps"][1]
    artifact_paths = {f"${{{{ runner.temp }}}}/telemetry-candidate/{Path(name).name}" for name in TELEMETRY_FILES}
    if (set(upload.get("with", {}).get("path", "").splitlines()) != artifact_paths
            or download.get("with", {}).get("digest-mismatch") != "error"):
        errors.append("Unexpected workflow artifact paths or digest policy")
    collect_run = "\n".join(step.get("run", "") for step in collect["steps"])
    publish_run = "\n".join(step.get("run", "") for step in publish["steps"])
    stage_commands = re.findall(r"^\s*git add[^\n]*", publish_run, flags=re.M)
    if (len(stage_commands) != 1 or set(shlex.split(stage_commands[0])[3:]) != TELEMETRY_FILES
            or shlex.split(stage_commands[0])[:3] != ["git", "add", "--"]
            or "--force" in publish_run or re.search(r"\bgit\s+(?:add|commit|push)\b", collect_run)):
        errors.append("Unexpected workflow Git write or telemetry publication paths")
    if (publish_run.count("push origin HEAD:refs/heads/main") != 1
            or '--apply "$RUNNER_TEMP/telemetry-candidate"' not in publish_run
            or "--check assets/telemetry" not in publish_run
            or any("${{" in step.get("run", "") for step in steps)):
        errors.append("Workflow must validate before publishing to main and avoid expression interpolation in shell")
    if ([step.get("env") for step in steps if step.get("env")] != [{"GH_TOKEN": "${{ github.token }}"}]
            or "env" in workflow or any("env" in job for job in (collect, publish))):
        errors.append("Unexpected workflow credential environment")
    return errors


def inspect_image(path, palette, errors):
    if path.suffix == ".svg":
        content = path.read_text(encoding="utf-8")
        scan(content, path.name, errors)
        if re.search(r"<!\s*(DOCTYPE|ENTITY)", content, flags=re.I):
            raise ValueError(f"SVG declarations are unsupported: {path.name}")
        tree = ElementTree.fromstring(content)
        if tree.tag != "{http://www.w3.org/2000/svg}svg":
            raise ValueError(f"Invalid SVG document: {path.name}")
        x, y, w, h = map(int, tree.attrib["viewBox"].split())
        if (x, y) != (0, 0) or min(w, h) <= 0:
            raise ValueError(f"Invalid SVG viewBox: {path.name}")
        for node in tree.iter():
            if node.tag.split("}")[-1] not in SAFE_SVG:
                errors.append(f"Unexpected element in {path.name}")
            for key, value in node.attrib.items():
                key = key.split("}")[-1].lower()
                if key.startswith("on") or key in {"style", "href", "src"} or re.search(
                    r"url\s*\(|javascript\s*:", value, flags=re.I
                ):
                    errors.append(f"Unsupported SVG resource or script in {path.name}")
                if key in {"fill", "stroke"} and value not in palette:
                    errors.append(f"Off-palette SVG color in {path.name}")
        return w, h

    if path.suffix in {".png", ".gif"}:
        from PIL import Image, ImageSequence

        with Image.open(path) as image:
            if image.format != path.suffix[1:].upper():
                raise ValueError(f"Raster format mismatch: {path.name}")
            if image.format == "GIF" and (image.n_frames < 2 or image.info.get("loop") != 0):
                raise ValueError(f"Invalid GIF loop metadata: {path.name}")
            if {"exif", "xmp", "XML:com.adobe.xmp", "comment", "transparency"} & image.info.keys():
                raise ValueError(f"Unexpected raster metadata or transparency: {path.name}")
            duration = 0
            for frame in ImageSequence.Iterator(image):
                frame.load()
                if image.format == "GIF":
                    delay = frame.info.get("duration", 0)
                    if delay <= 0:
                        raise ValueError(f"Invalid GIF frame duration: {path.name}")
                    duration += delay
            if path.name == "ascii-portrait.gif" and not 4000 <= duration <= 5000:
                raise ValueError("Portrait GIF loop duration is outside the 4–5 second window")
            return image.size
    raise ValueError(f"Unsupported image type: {path.name}")


def validate(root, require_portrait=False, *, review_portrait=False):
    content = (root / "README.md").read_text(encoding="utf-8")
    if not content.strip():
        raise ValueError("README is empty")
    doc = Readme(mistune.create_markdown(escape=False)(content))
    errors = doc.errors
    scan(content, "README.md", errors)
    headings = [(tag, title) for tag, title in doc.headings if tag in {"h1", "h2"}]
    identity = "Ajaykumar Mallameeda"
    expected = [("h1", identity)] + [("h2", f"{i:02} — {name}") for i, name in enumerate(SECTIONS, 1)]
    if headings != expected or doc.comments.count("00: System Initialization") != 1 or not content.lstrip().startswith(
        "<!-- 00: System Initialization -->"
    ):
        errors.append("Incorrect logical section order or H1")
    visible = " ".join(doc.text)
    if not re.search(r"\bGitHub display name Ajaykumar\s*·\s*@Ajaykumar-Mallameeda\b", " ".join(visible.split())):
        errors.append("Missing exact GitHub display name or username")
    if any(re.search(r"Performance\s*(?:&|and)\s*Benchmarks", title, re.I) for _, title in doc.headings):
        errors.append("Forbidden benchmark heading")
    if re.search(r"\b\d{1,3}(?:\.\d+)?\s*%", visible):
        errors.append("Unsupported hardcoded percentage")
    titles = [title for tag, title in doc.headings if tag == "h3"]
    if titles != list(PROJECTS) or any(stage not in visible for stage in PROJECTS.values()):
        errors.append("Incorrect project order or missing project stages")

    manifest_path = root / "assets/ASSET_MANIFEST.json"
    manifest_text = manifest_path.read_text(encoding="utf-8")
    scan(manifest_text, manifest_path.name, errors)
    rows = json.loads(manifest_text)["assets"]
    manifest = {entry["path"]: entry for entry in rows}
    if len(rows) != len(manifest):
        errors.append("Duplicate paths in asset manifest")
    token_text = (root / "assets/design/design-tokens.json").read_text(encoding="utf-8")
    scan(token_text, "design-tokens.json", errors)
    tokens = json.loads(token_text)
    if tuple(tokens["identity"][field] for field in ("displayName", "fullName", "username")) != (
        "Ajaykumar", identity, "Ajaykumar-Mallameeda"
    ):
        errors.append("Design token identity mismatch")
    budgets = tokens["budgetsBytes"]
    telemetry = None
    telemetry_path = f"assets/telemetry/{SVG_FILE}"
    try:
        directory = exact_path(root, "assets/telemetry")
        telemetry = validate_bundle(*read_bundle(directory), ACCOUNT)
        if manifest[telemetry_path].get("bytesFrom") != f"assets/telemetry/{DATA_FILE}":
            errors.append("Telemetry manifest must reference the validated rolling byte metadata")
        if set(manifest[telemetry_path]["source"]) != {*telemetry["sources"].values(),
                                                       f"assets/telemetry/{DATA_FILE}"}:
            errors.append("Telemetry manifest source does not match snapshot provenance")
        errors.extend(validate_workflow(root))
    except (ValueError, OSError, KeyError, TypeError, yaml.YAMLError) as exc:
        errors.append(str(exc))
    remote, images, local = set(), set(), set()
    for target, is_image in doc.targets:
        parts = urlsplit(target)
        if parts.username is not None or {"access_token", "token", "api_key"} & {
            key.lower() for key in parse_qs(parts.query, keep_blank_values=True)
        }:
            errors.append("Unexpected credential-like data in README link")
        elif parts.scheme == "https" and not is_image:
            remote.add(urldefrag(target).url)
            if parts.path.rstrip("/").lower() == "/ajaykumar-mallameeda/liner_shipping_optimizer":
                errors.append("Legacy inaccessible flagship destination")
        elif parts.scheme or parts.netloc:
            errors.append(f"Unsupported target scheme or remote image: {target}")
        elif parts.path:
            relative = unquote(parts.path)
            try:
                exact_path(root, relative)
                local.add(relative)
                if is_image:
                    images.add(relative)
                pending_review = review_portrait and relative in PORTRAITS
                if relative in manifest and not pending_review and manifest[relative].get("publicDisplayEligible") is not True:
                    errors.append(f"Reference to uncleared asset: {relative}")
            except ValueError as exc:
                errors.append(str(exc))
        elif parts.fragment:
            anchors = {re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-") for _, title in doc.headings}
            if unquote(parts.fragment) not in anchors:
                errors.append(f"Missing local heading anchor: {parts.fragment}")

    if images - manifest.keys():
        errors.append("Images missing from manifest: " + ", ".join(sorted(images - manifest.keys())))
    if (telemetry_path not in images or f"assets/telemetry/{DATA_FILE}" not in local
            or "UTC-dated snapshot" not in visible):
        errors.append("README telemetry must expose the visual, UTC scope and snapshot data")
    has_portrait = any((root / relative).exists() for relative in PORTRAITS)
    portrait_eligible = not review_portrait
    if require_portrait or has_portrait or PORTRAITS & local:
        if not PORTRAITS <= local or not PORTRAITS <= manifest.keys():
            errors.append("Missing approved portrait pair or independently accessible static portrait")
        elif any(manifest[path].get("publicDisplayEligible") is not portrait_eligible
                 or manifest[path].get("classification") != "derivative" for path in PORTRAITS):
            errors.append("Portrait pair is missing derivative provenance or publication eligibility")
        elif len({tuple(manifest[path]["dimensions"].values()) for path in PORTRAITS}) != 1:
            errors.append("Portrait still and animation dimensions differ")
    if any(path.name.startswith("ascii-portrait") and path.suffix not in {".png", ".gif"}
           for path in (root / "assets").rglob("*") if path.is_file()):
        errors.append("Private portrait source is present under assets")
    total = 0
    palette = {"none", *tokens["colors"].values()}
    required = {"section", "type", "classification", "source", "sourceRevision", "rights",
                "transformation", "generationScript", "publicDisplayEligible", "dimensions"}
    for relative, entry in manifest.items():
        try:
            if required - entry.keys():
                raise ValueError(f"Incomplete provenance for {relative}")
            exact_path(root, entry["generationScript"])
            path = exact_path(root, relative)
            w, h = inspect_image(path, palette, errors)
            size = path.stat().st_size
            if size > budgets[path.suffix[1:]]:
                errors.append(f"Asset exceeds design budget: {relative}")
            expected_size = telemetry["artworkBytes"] if telemetry and relative == telemetry_path else entry.get("bytes")
            canonical_size = len(path.read_text(encoding="utf-8").encode("utf-8")) if path.suffix == ".svg" else size
            if entry["dimensions"] != {"width": w, "height": h} or expected_size != canonical_size:
                errors.append(f"Stale asset metadata: {relative}")
            if relative in images:
                total += size
        except (ValueError, OSError, KeyError, ElementTree.ParseError) as exc:
            errors.append(str(exc))
    if total > budgets["readmeMedia"]:
        errors.append("README image payload exceeds design budget")
    return errors, remote, len(images), total


def remote_status(url):
    method = "GET" if url.startswith("https://api.github.com/") else "HEAD"
    try:
        request = Request(url, method=method, headers={"User-Agent": "profile-local-review"})
        with urlopen(request, timeout=10) as response:
            return response.status, "reachable"
    except HTTPError as exc:
        if exc.code in (404, 410):
            return exc.code, "not found"
        if exc.code == 429 or exc.code == 403 and (exc.headers or {}).get("X-RateLimit-Remaining") == "0":
            return exc.code, "rate limited"
        if exc.code == 401:
            return exc.code, "authentication required"
        if exc.code in (403, 999):
            return exc.code, "permission or anti-bot restriction"
        return exc.code, "temporarily unavailable or unexpected HTTP response"
    except (URLError, TimeoutError):
        return None, "network unavailable or timed out"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check-remote", action="store_true", help="Probe public README links anonymously")
    parser.add_argument("--require-portrait", action="store_true", help="Enforce the full-redesign portrait gate")
    args = parser.parse_args()
    try:
        errors, remote, image_count, total = validate(ROOT, args.require_portrait)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")
    if args.check_remote:
        ordered = sorted(remote)
        with ThreadPoolExecutor(max_workers=6) as pool:
            for url, (code, status) in zip(ordered, pool.map(remote_status, ordered)):
                print(f"{code or '—'} {status} {url}")
                if code in (404, 410):
                    errors.append(f"Broken remote link: {url}")
    for issue in errors:
        print(f"ERROR: {issue}")
    if not errors:
        print(f"Validated 11 sections, 5 exhibits and {image_count} unique images ({total:,} bytes).")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
