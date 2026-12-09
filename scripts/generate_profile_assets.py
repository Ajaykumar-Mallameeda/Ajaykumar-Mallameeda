"""Regenerate the original profile SVGs using the checked-in design tokens."""

import argparse
from datetime import date
import json
from math import cos, pi, sin
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
TOKENS = json.loads((ROOT / "assets/design/design-tokens.json").read_text(encoding="utf-8"))
C = TOKENS["colors"]
S = TOKENS["stroke"]
R = TOKENS["radius"]
SPACE = TOKENS["spacing"]
I = TOKENS["identity"]


def rect(x, y, w, h, fill, stroke=None, radius=0):
    outline = f' stroke="{C[stroke]}" stroke-width="{S["frame"]}"' if stroke else ""
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{C[fill]}"{outline}/>'


def path(d, color="border", width=None, opacity=1):
    return (f'<path d="{d}" fill="none" stroke="{C[color]}" '
            f'stroke-width="{width or S["frame"]}" opacity="{opacity}" stroke-linecap="round" stroke-linejoin="round"/>')


def dot(x, y, radius=4, color="teal"):
    return f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{radius}" fill="{C[color]}"/>'


def label(x, y, value, size, color="platinum", *, mono=False, bold=False):
    family = TOKENS["typography"]["technical" if mono else "display"]
    weight = 700 if bold else 400
    return (f'<text x="{x}" y="{y}" fill="{C[color]}" font-family="{family}" '
            f'font-size="{size}" font-weight="{weight}">{escape(value)}</text>')


def plate(key, body, piano=False):
    w, h = TOKENS["dimensions"][key]
    return rect(0, 0, w, h, "piano" if piano else "matte", radius=R["panel"]) + (
        rect(1, 1, w - 2, h - 2, "piano" if piano else "matte", "border", R["panel"]) + body
    )


def save(relative, key, title, description, body):
    svg = svg_document(key, title, description, body)
    output = ROOT / "assets" / relative
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(svg, encoding="utf-8", newline="\n")
    print(f"{relative}  {output.stat().st_size:,} bytes")


def svg_document(key, title, description, body):
    w, h = TOKENS["dimensions"][key]
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">\n'
           f'<title>{escape(title)}</title><desc>{escape(description)}</desc>\n{body}\n</svg>\n')
    if len(svg.encode("utf-8")) > TOKENS["budgetsBytes"]["svg"]:
        raise ValueError(f"{key} exceeds the SVG budget")
    return svg


def drafting_grid(x, y, columns, rows, step):
    w, h = columns * step, rows * step
    lines = [f"M{x + i * step} {y}v{h}" for i in range(columns + 1)]
    lines += [f"M{x} {y + i * step}h{w}" for i in range(rows + 1)]
    return path(" ".join(lines), opacity=0.56)


def phase_portrait():
    """An abstract phase-space figure with no geographic or measured data."""
    result = drafting_grid(554, 36, 10, 10, 24)
    for index in range(11):
        scale = 1 - index * 0.047
        points = []
        for sample in range(97):
            angle = sample * 2 * pi / 96
            x = 677 + scale * (102 * cos(angle) + 14 * sin(3 * angle + index / 6))
            y = 154 + scale * (60 * sin(angle) + 41 * sin(2 * angle + index / 9))
            points.append(f"{x:.1f} {y:.1f}")
        result += path("M" + "L".join(points) + "Z", "teal" if index in (0, 5) else "silver",
                       opacity=0.55 if index in (0, 5) else 0.25)
    return result + path("M554 60V36h24 M770 276h24v-24", "teal") + dot(677, 154)


def core():
    inset = SPACE[-2]
    hero = phase_portrait() + path("M48 58h72 M48 271h744", "border")
    hero += path("M48 58h26", "teal", S["connection"]) + dot(792, 271, 3)
    hero += label(inset, 161, I["displayName"], 82, bold=True)
    for index, line in enumerate(I["positioning"].split(" · ")):
        hero += label(inset, 201 + index * 27, line, 25, "silver")
    hero += label(inset, 300, I["username"], 18, "teal", mono=True)
    save("profile/hero-banner.svg", "hero", I["displayName"], I["positioning"], plate("hero", hero))

    card = rect(26, 26, 114, 116, "graphite", "border", R["node"])
    card += path("M48 105h20V58h25v64h24V79", "teal", S["connection"])
    card += dot(48, 105) + dot(117, 79)
    card += label(176, 81, "IIT Palakkad", 49, bold=True)
    card += label(176, 123, "Computer Science & Engineering", 31, "silver")
    save("profile/identity-card.svg", "identity", I["fullName"], "Computer Science & Engineering, IIT Palakkad.", plate("identity", card))

    divider = path("M0 8h840") + path("M0 8h76", "teal", S["connection"])
    save("profile/section-divider.svg", "divider", "Section divider", "Graphite rule with a teal accent.", divider)

    domains = (
        ("Artificial intelligence", "Mathematical optimization"),
        ("Systems engineering", "Backend & full-stack"),
        ("Computer vision", "Scientific computing & graphics"),
    )
    domain_art = ""
    for row, pair in enumerate(domains):
        y = 24 + row * 84
        for col, name in enumerate(pair):
            x = 24 + col * 396
            domain_art += rect(x, y, 390, 78, "graphite", "border", R["node"])
            domain_art += dot(x + 22, y + 39, 4)
            domain_art += label(x + 40, y + 48, name, 26, bold=True)
    save("profile/engineering-domains.svg", "domains", "Engineering domains",
         "Six domains from artificial intelligence to scientific computing and graphics.", plate("domains", domain_art))

    groups = (
        ("AI / VISION", "PyTorch · Gymnasium · OpenCV"),
        ("OPTIMIZATION", "Hierarchical GA · PuLP · CBC"),
        ("APIS / WEB", "FastAPI · WebSocket · React"),
        ("SYSTEMS", "C# · Win32 · Unity"),
        ("GRAPHICS", "C++17 · OpenGL"),
    )
    matrix = ""
    for row, (name, tools) in enumerate(groups):
        y = 25 + row * 59
        matrix += rect(25, y, 790, 54, "graphite", "border", R["node"])
        matrix += label(44, y + 35, name, 22, "teal", mono=True)
        matrix += label(280, y + 36, tools, 28)
    save("profile/technology-matrix.svg", "matrix", "Technology matrix",
         "Tools grouped by AI and vision, optimization, APIs, systems and graphics.", plate("matrix", matrix))

    terminal = path("M35 55l14 13-14 13 M58 83h19", "teal", S["connection"])
    terminal += label(103, 75, "Designing intelligent systems", 40, bold=True)
    terminal += label(103, 105, "Optimization · learning · architecture", 23, "silver", mono=True)
    save("profile/engineering-terminal.svg", "terminal", "Engineering interests",
         "Optimization, learning and architecture.", plate("terminal", terminal, piano=True))

    footer = label(32, 52, I["username"], 32, bold=True)
    footer += path("M481 60h115l22-30h80l28 30h79", "border", S["connection"])
    footer += path("M618 30h80", "teal", S["connection"]) + dot(806, 60)
    save("profile/footer-banner.svg", "footer", I["username"], "Closing plate with a teal line trace.", plate("footer", footer, piano=True))


def arrow(x1, y1, x2, y2):
    if x1 == x2:
        head = f"M{x2 - 6} {y2 - 7}l6 7 6-7"
    elif x2 < x1:
        head = f"M{x2 + 7} {y2 - 6}l-7 6 7 6"
    else:
        head = f"M{x2 - 7} {y2 - 6}l7 6-7 6"
    return path(f"M{x1} {y1}L{x2} {y2} {head}", "teal", S["connection"])


def node(x, y, w, h, title, subtitle="", size=31):
    body = rect(x, y, w, h, "graphite", "border", R["node"])
    body += label(x + 16, y + (33 if subtitle else h // 2 + 10), title, size, bold=True)
    if subtitle:
        body += label(x + 16, y + 59, subtitle, 22, "silver")
    return body


def projects():
    graph = drafting_grid(492, 26, 13, 8, 24)
    graph += path("M501 174L554 102 614 129 658 65 715 103 775 62 M554 102L609 63 658 65 M614 129L651 181 715 103 772 151 775 62", "silver", opacity=0.5)
    graph += path("M501 174L554 102 614 129 658 65 715 103 772 151", "teal", S["connection"])
    for x, y in [(501, 174), (554, 102), (614, 129), (658, 65), (715, 103), (772, 151)]:
        graph += dot(x, y)
    feature = graph + label(40, 106, "WorldSmall", 66, bold=True)
    feature += label(42, 150, "Maritime network design", 31, "silver")
    feature += path("M42 205h754") + path("M42 205h61", "teal", S["connection"])
    save("projects/maritime/worldsmall.svg", "maritimeHeader", "WorldSmall",
         "Conceptual maritime route graph with abstract nodes and links.", plate("maritimeHeader", feature))

    maritime = label(32, 52, "WorldSmall architecture", 35, bold=True)
    maritime += path("M32 69h776")
    for y, title, subtitle in [
        (86, "Demand & network data", "Ports, services and cargo demand"),
        (177, "Orchestrator", "Partitions work and dispatches regional agents"),
        (268, "Regional agents", "Hierarchical GA and frequency refinement"),
        (359, "Network reconciliation", "Network MILP · PuLP / CBC"),
        (450, "Coordinator", "Reviews regional results and network ledger"),
    ]:
        maritime += node(32, y, 468, 72, title, subtitle)
    for y in (158, 249, 340, 431):
        maritime += arrow(266, y, 266, y + 19)
    maritime += arrow(500, 213, 554, 213)
    maritime += node(554, 177, 254, 72, "FastAPI", "WebSocket events")
    maritime += arrow(681, 249, 681, 268)
    maritime += node(554, 268, 254, 72, "React / Vite", "Map visualization")
    save("projects/maritime/architecture.svg", "maritimeFlow", "WorldSmall architecture",
         "Regional solving and network reconciliation feed coordinator review. Orchestrator events reach visualization through FastAPI.",
         plate("maritimeFlow", maritime))

    halo = label(30, 53, "HaloIsland presentation states", 35, bold=True)
    for i, (title, subtitle) in enumerate([("Line", "Idle"), ("Compact pill", "Pointer or activity"), ("Expanded", "Dwell or pin")]):
        x = 30 + i * 274
        halo += rect(x, 83, 232, 153, "graphite", "border", R["node"])
        if i == 0:
            halo += path(f"M{x + 72} 128h88", "teal", S["connection"])
        elif i == 1:
            halo += rect(x + 66, 113, 100, 30, "matte", "teal", 15)
        else:
            halo += rect(x + 57, 101, 118, 55, "matte", "teal", R["node"])
            halo += path(f"M{x + 73} 119h57 M{x + 73} 136h84", "silver")
        halo += label(x + 15, 192, title, 30, bold=True)
        halo += label(x + 15, 219, subtitle, 22, "silver")
        if i < 2:
            halo += arrow(x + 238, 129, x + 268, 129)
    halo += label(30, 276, "Leave grace or explicit collapse returns to a compact or idle state.", 23, "silver")
    save("projects/haloisland/states.svg", "projectFlow", "HaloIsland presentation states",
         "Selected presentation paths for idle line, compact pill and expanded panel.", plate("projectFlow", halo))

    traffic = label(30, 53, "Adaptive signal timing", 35, bold=True)
    for i, (title, subtitle) in enumerate([("Python allocator", "Example lane counts"), ("Timing file", "Three green durations"), ("Unity reader", "Last-write polling")]):
        x = 30 + i * 274
        traffic += node(x, 114, 232, 89, title, subtitle, size=27)
        if i < 2:
            traffic += arrow(x + 235, 160, x + 270, 160)
    traffic += path("M30 232h780")
    traffic += label(30, 268, "Shared path and scene setup are integration requirements.", 24, "silver")
    save("projects/traffic/timing-flow.svg", "projectFlow", "Adaptive signal timing",
         "The example Python allocator writes three green durations to a file that the Unity reader polls.", plate("projectFlow", traffic))

    rl = label(30, 53, "Learning to add a shipping service", 35, bold=True)
    rl += arrow(253, 129, 308, 129) + arrow(533, 129, 587, 129)
    rl += arrow(696, 162, 696, 208) + arrow(588, 241, 533, 241)
    rl += arrow(308, 241, 253, 241)
    rl += path("M141 208V162m-6 7 6-7 6 7", "teal", S["connection"])
    for x, y, title, subtitle in [
        (30, 96, "Environment", "Gymnasium state"),
        (308, 96, "Graph encoder", "Graph attention"),
        (587, 96, "LSTM decoder", "Service policy"),
        (587, 208, "Service action", "Add to the network"),
        (308, 208, "Flow evaluation", "Profit and demand"),
        (30, 208, "Next observation", "Transition + reward"),
    ]:
        rl += node(x, y, 225, 66, title, subtitle, size=27)
    save("projects/rl-shipping/policy-loop.svg", "projectFlow", "RL shipping policy loop",
         "Environment state informs the graph encoder and service policy. The action updates the network and flow evaluation supplies transition feedback.",
         plate("projectFlow", rl))

    retina = label(30, 53, "Retinal image grading paths", 35, bold=True)
    retina += node(30, 132, 235, 72, "Preprocessing", "Fundus crop / filters")
    retina += path("M265 168h35v-47h34 M300 168v52h34", "teal", S["connection"])
    retina += arrow(321, 121, 334, 121) + arrow(321, 220, 334, 220)
    retina += node(334, 85, 474, 72, "Classical features", "SVM / KNN")
    retina += node(334, 184, 474, 72, "PyTorch classifiers", "Custom CNN · MobileNetV2 · EfficientNet-B0")
    save("projects/retinopathy/model-paths.svg", "projectFlow", "Retinal image grading paths",
         "Two research paths use classical features or PyTorch models for grading preprocessed fundus images.", plate("projectFlow", retina))


def telemetry_svg(snapshot):
    capture = date.fromisoformat(snapshot["capturedAt"][:10])
    counts = snapshot["repositories"]
    title = "Public GitHub activity"
    body = label(30, 48, title, 36, bold=True)
    body += label(30, 79, f"Snapshot · {capture:%Y-%m-%d} UTC", 27, "silver", mono=True)
    body += path("M30 94h780 M420 108v52 M30 174h780")
    for x, number, caption in [(30, counts["public"], "Public repositories"),
                               (446, counts["nonFork"], "Non-fork repositories")]:
        number_text = str(number)
        body += label(x, 146, number_text, 44, "teal", mono=True, bold=True)
        body += label(x + 28 * len(number_text) + 14, 143, caption, 27)
    if push := snapshot["latestPush"]:
        repository = push["repository"]
        name = repository if len(repository) <= 27 else repository[:26] + "…"
        body += label(30, 211, f"Latest public push · {push['day']}", 25, "silver")
        body += label(412, 211, name, 27, bold=True)
        activity = f"Latest matching push: {repository}, {push['day']} UTC."
    else:
        body += label(30, 211, "No matching push in the returned feed", 27, "silver")
        activity = "No matching push in the returned feed."
    description = (f"Public snapshot captured {snapshot['capturedAt']}. "
                   f"{counts['public']} public repositories, including {counts['nonFork']} non-forks. {activity}")
    return svg_document("telemetry", title, description, plate("telemetry", body))


def telemetry():
    from update_telemetry import DATA_FILE, SVG_FILE, bundle, validate_snapshot

    folder = ROOT / "assets/telemetry"
    snapshot = json.loads((folder / DATA_FILE).read_text(encoding="utf-8"))
    validate_snapshot(snapshot, I["username"])
    data, svg = bundle(snapshot)
    if json.loads(data) != snapshot:
        raise ValueError("Stored telemetry artwork metadata is inconsistent")
    (folder / SVG_FILE).write_bytes(svg)
    print(f"telemetry/{SVG_FILE}  {len(svg):,} bytes from {DATA_FILE}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=("core", "projects", "telemetry"), help="Regenerate one asset group")
    args = parser.parse_args()
    if args.only in (None, "core"):
        core()
    if args.only in (None, "projects"):
        projects()
    if args.only in (None, "telemetry"):
        telemetry()
