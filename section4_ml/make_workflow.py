"""Export an editable draw.io workflow and a matching PNG."""

from pathlib import Path
from xml.etree.ElementTree import Element, ElementTree, SubElement, indent

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from matplotlib.path import Path as PlotPath


OUT = Path(__file__).resolve().parent / "evidence"
WIDTH, HEIGHT = 1180, 621
BLUE, GREEN, AMBER = "#275574", "#31705E", "#9A5A1D"
INK = "#173041"
PANELS = {
    "local-panel": (28, 90, 1124, 153, "#EDF4F9", "#C4D7E4"),
    "cloud-panel": (28, 267, 1124, 326, "#F0F7F3", "#B6D2C2"),
}
NODES = {
    "held-out": (62, 151, 260, 65, BLUE, "Held-out public record", ("V1–V28 and Amount",)),
    "local-score": (459, 151, 260, 65, BLUE, "Local Python scorer", ("score.py and versioned model.json",)),
    "local-result": (856, 151, 262, 65, BLUE, "Scoring output", ("Model score, version and queue",)),
    "eligible": (52, 342, 210, 82, GREEN, "Eligible case", ("Section 2 queue", "Case reference and version")),
    "retrieval": (328, 342, 232, 82, GREEN, "Authorised retrieval", ("Case-scoped identity", "Scoring-time features")),
    "service": (626, 342, 232, 82, GREEN, "Versioned scoring service", ("Azure Container Apps", "Internal ingress")),
    "specialist": (924, 342, 204, 82, GREEN, "Specialist workspace", ("Priority or ordinary queue", "Specialist decides")),
    "fallback": (638, 504, 273, 60, AMBER, "Ordinary manual review", ("Keep the case available",)),
}
ARROWS = [
    ("held-out", "local-score", "right", "left", (), BLUE, "", (0, 0)),
    ("local-score", "local-result", "right", "left", (), BLUE, "", (0, 0)),
    ("eligible", "retrieval", "right", "left", (), GREEN, "", (0, 0)),
    ("retrieval", "service", "right", "left", (), GREEN, "", (0, 0)),
    ("service", "specialist", "right", "left", (), GREEN, "", (0, 0)),
    ("retrieval", "fallback", "bottom", "left", ((444, 534),), AMBER, "Features unavailable", (532, 520)),
    ("service", "fallback", "bottom", "top", ((742, 454), (774.5, 454)), AMBER, "Scoring fails", (830, 472)),
    ("fallback", "specialist", "right", "bottom", ((1026, 534),), AMBER, "", (0, 0)),
]
TEXT = (
    ("title", 28, 20, 1124, 48, "Fraud review prioritisation workflow", 32, INK, True),
    ("local-heading", 58, 108, 900, 31, "Tested locally", 21, BLUE, True),
    ("cloud-heading", 58, 289, 920, 33, "Proposed Azure integration", 21, GREEN, True),
    ("feature-gap", 54, 463, 350, 80,
     "Section 3 supplies evidence completeness.\nA bank feature mapping must be validated.", 14, GREEN, False),
)
SIDES = {"right": (1, 0.5), "left": (0, 0.5), "top": (0.5, 0), "bottom": (0.5, 1)}


def point(node, side):
    x, y, w, h, *_ = NODES[node]
    dx, dy = SIDES[side]
    return x + w * dx, y + h * dy


def add_vertex(root, name, value, x, y, w, h, style):
    cell = SubElement(root, "mxCell", id=name, value=value, parent="1", vertex="1", style=style)
    SubElement(cell, "mxGeometry", x=str(x), y=str(y), width=str(w),
               height=str(h), attrib={"as": "geometry"})


def write_drawio():
    file = Element("mxfile", host="app.diagrams.net", compressed="false")
    diagram = SubElement(file, "diagram", id="section4-scoring", name="Review prioritisation")
    model = SubElement(diagram, "mxGraphModel", page="1", pageScale="1",
                       pageWidth=str(WIDTH), pageHeight=str(HEIGHT), grid="1", html="1")
    root = SubElement(model, "root")
    SubElement(root, "mxCell", id="0")
    SubElement(root, "mxCell", id="1", parent="0")
    for name, (x, y, w, h, fill, stroke) in PANELS.items():
        add_vertex(root, name, "", x, y, w, h,
                   f"rounded=1;arcSize=10;pointerEvents=0;fillColor={fill};strokeColor={stroke};")
    for name, x, y, w, h, value, size, color, bold in TEXT:
        add_vertex(root, name, value.replace("\n", "<br>"), x, y, w, h,
                   "text;html=1;whiteSpace=wrap;align=left;verticalAlign=middle;"
                   f"fontFamily=Helvetica;fontSize={size};fontColor={color};fontStyle={int(bold)};")
    for name, (x, y, w, h, color, title, lines) in NODES.items():
        value = "<b>" + title + "</b><br>" + "<br>".join(lines)
        fill = "#FFF7ED" if color == AMBER else "#FFFFFF"
        add_vertex(root, name, value, x, y, w, h,
                   "rounded=1;arcSize=12;whiteSpace=wrap;html=1;fontFamily=Helvetica;fontSize=15;"
                   f"fontColor={INK};fillColor={fill};strokeColor={color};strokeWidth=1.5;")
    for index, (source, target, exit_side, entry_side, via, color, label, label_pos) in enumerate(ARROWS):
        exit_x, exit_y = SIDES[exit_side]
        entry_x, entry_y = SIDES[entry_side]
        style = (
            "edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;endArrow=block;endFill=1;strokeWidth=2;"
            f"strokeColor={color};exitX={exit_x};exitY={exit_y};entryX={entry_x};entryY={entry_y};"
        )
        if color == AMBER:
            style += "dashed=1;dashPattern=5 4;"
        cell = SubElement(root, "mxCell", id=f"path-{index}", style=style,
                          parent="1", source=source, target=target, edge="1")
        route = SubElement(cell, "mxGeometry", relative="1", attrib={"as": "geometry"})
        if via:
            points = SubElement(route, "Array", attrib={"as": "points"})
            for x, y in via:
                SubElement(points, "mxPoint", x=str(x), y=str(y))
        if label:
            x, y = label_pos
            add_vertex(root, f"label-{index}", label, x - 79, y - 10, 158, 20,
                       f"text;html=1;align=center;verticalAlign=middle;fontFamily=Helvetica;fontSize=13;fontColor={color};")
    indent(file)
    ElementTree(file).write(OUT / "section4-scoring-workflow.drawio", encoding="utf-8", xml_declaration=True)


def render_png():
    figure = plt.figure(figsize=(11.8, 6.21), facecolor="white")
    ax = figure.add_axes([0, 0, 1, 1])
    ax.set(xlim=(0, WIDTH), ylim=(HEIGHT, 0))
    ax.set_axis_off()
    for x, y, w, h, fill, stroke in PANELS.values():
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=14",
                                    facecolor=fill, edgecolor=stroke, lw=1.25))
    for source, target, exit_side, entry_side, via, color, label, label_pos in ARROWS:
        path = [point(source, exit_side), *via, point(target, entry_side)]
        ax.add_patch(FancyArrowPatch(path=PlotPath(path), arrowstyle="-|>", mutation_scale=11,
                                     lw=1.6, color=color, linestyle="--" if color == AMBER else "-"))
        if label:
            ax.text(*label_pos, label, color=color, fontweight="medium", fontsize=9.0, ha="center", va="center")
    for x, y, w, h, color, title, lines in NODES.values():
        fill = "#FFF7ED" if color == AMBER else "white"
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=8",
                                    facecolor=fill, edgecolor=color, lw=1.35, zorder=4))
        labels = (title, *lines)
        for index, label in enumerate(labels):
            ax.text(x + w / 2, y + h / 2 + (index - (len(labels) - 1) / 2) * 20,
                    label, ha="center", va="center", color=INK, zorder=5,
                    fontsize=11 if index == 0 else 10.0, fontweight="bold" if index == 0 else "normal")
    for _, x, y, _, h, text, size, color, bold in TEXT:
        ax.text(x, y + h / 2, text, color=color, va="center",
                fontsize=size * 0.72, fontweight="bold" if bold else "normal", linespacing=1.28)
    figure.savefig(OUT / "section4-scoring-workflow.png", dpi=210, facecolor="white")
    plt.close(figure)


if __name__ == "__main__":
    write_drawio()
    render_png()
