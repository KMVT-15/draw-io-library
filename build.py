#!/usr/bin/env python3
import html
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import quoteattr

ROOT = Path(__file__).resolve().parent
DEVICES_FOLDER = ROOT / "components"
BUILD_FOLDER = ROOT / "build"
COMPONENTS_FOLDER = BUILD_FOLDER / "components"
LIBRARY_TITLE = "A/V Devices"

ROW_HEIGHT = 20
TAG_WIDTH = 40
TAG_HEIGHT = 14
MAX_TAG_CHARACTERS = 6
LABEL_PADDING = 6
MIN_LABEL_WIDTH = 40
NAME_PADDING = 16
MAX_ROWS_WITH_CENTERED_NAME = 10
TOP_NAME_HEIGHT = 40
MIN_WIDTH_WITH_TOP_NAME = 200
NAME_FONT_SIZE = 10
LABEL_FONT_SIZE = 8

DEVICE_STYLE = "rounded=0;whiteSpace=wrap;html=1;container=1;collapsible=0;fontSize=10;"
TOP_NAME_STYLE = "verticalAlign=top;spacingTop=4;"
LABEL_STYLE = (
    "text;html=1;whiteSpace=wrap;strokeColor=none;fillColor=none;align={align};"
    "verticalAlign=middle;rounded=0;fontSize=8;"
)
TAG_STYLE = (
    "shape=hexagon;perimeter=hexagonPerimeter2;fixedSize=1;size=6;whiteSpace=wrap;html=1;"
    "fontSize=8;align=center;verticalAlign=middle;spacing=0;movable=0;resizable=0;rotatable=0;"
    "points=[[{connection_x},0.5]];"
)

HELVETICA_WIDTHS_FROM_SPACE_TO_TILDE = [
    278,
    278,
    355,
    556,
    556,
    889,
    667,
    191,
    333,
    333,
    389,
    584,
    278,
    333,
    278,
    278,
    556,
    556,
    556,
    556,
    556,
    556,
    556,
    556,
    556,
    556,
    278,
    278,
    584,
    584,
    584,
    556,
    1015,
    667,
    667,
    722,
    722,
    667,
    611,
    778,
    722,
    278,
    500,
    667,
    556,
    833,
    722,
    778,
    667,
    778,
    722,
    667,
    611,
    722,
    667,
    944,
    667,
    667,
    611,
    278,
    278,
    278,
    469,
    556,
    333,
    556,
    556,
    500,
    556,
    556,
    278,
    556,
    556,
    222,
    222,
    500,
    222,
    833,
    556,
    556,
    556,
    556,
    333,
    500,
    278,
    556,
    500,
    722,
    500,
    500,
    500,
    334,
    260,
    334,
    584,
]
OTHER_CHARACTER_WIDTH = 556


def fail(location, message):
    sys.exit(f"{location}: {message}. Nothing was built.")


def find_component_paths():
    paths = sorted(DEVICES_FOLDER.rglob("*"))
    return [path for path in paths if path.is_file() and not path.name.startswith(".")]


def get_component_name(path):
    return " ".join(path.relative_to(DEVICES_FOLDER).with_suffix("").parts)


# shortcut: reads only the YAML that device files use, switch to PyYAML if they need more
def read_device(path):
    file_name = path.relative_to(DEVICES_FOLDER)
    device = {"title": get_component_name(path), "label": [], "inputs": [], "outputs": []}
    section = None

    for line_number, line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), 1
    ):
        location = f"{file_name} line {line_number}"

        is_label_line = section == "label" and line.startswith(" ")
        if is_label_line:
            device["label"].append(line.strip())
            continue

        line = re.sub(r"(^|\s)#.*", "", line).rstrip()
        if not line:
            continue

        has_quotes_or_brackets = re.search(r"""(: +|- +)["'\[{]""", line)
        if has_quotes_or_brackets:
            fail(
                location,
                "write names as plain text, without quotes or brackets around them",
            )

        if line in ("label: |", "inputs:", "outputs:"):
            section = line.split(":")[0]
            continue

        text_setting = re.fullmatch(r"(title|label): +(.+)", line)
        if text_setting:
            name, value = text_setting.groups()
            device[name] = value if name == "title" else [value]
            section = None
            continue

        port = re.fullmatch(r" *- +(.+?): +(.+)", line)
        is_in_port_list = section in ("inputs", "outputs")
        if not port or not is_in_port_list:
            fail(location, f"can't read '{line.strip()}'")
        device[section] += expand_port(port[1], port[2], location)

    check_device(device, file_name)
    return device


def expand_port(label, tag, location):
    if len(tag) > MAX_TAG_CHARACTERS:
        fail(
            location,
            f"connector '{tag}' is longer than {MAX_TAG_CHARACTERS} characters",
        )
    if ".." not in label:
        return [(label, tag)]

    port_range = re.fullmatch(r"(.+) (\d+)\.\.(\d+)", label)
    if not port_range:
        fail(location, f"the range in '{label}' has to be at the end, as in 'In 1..40'")
    name = port_range[1]
    first_number = int(port_range[2])
    last_number = int(port_range[3])
    if first_number >= last_number:
        fail(location, f"the range in '{label}' has to count up")
    return [
        (f"{name} {number}", tag) for number in range(first_number, last_number + 1)
    ]


def check_device(device, location):
    if not any(device["label"]):
        fail(location, "the label is missing")
    if not device["inputs"] and not device["outputs"]:
        fail(location, "there are no ports")
    for side in ("inputs", "outputs"):
        labels = [label for label, tag in device[side]]
        for label in labels:
            if labels.count(label) > 1:
                fail(location, f"'{label}' is in {side} more than once")


# shortcut: other characters count as average width, measure with a font if such labels wrap
def text_width(text, font_size):
    total_width = 0
    for character in text:
        if " " <= character <= "~":
            total_width += HELVETICA_WIDTHS_FROM_SPACE_TO_TILDE[
                ord(character) - ord(" ")
            ]
        else:
            total_width += OTHER_CHARACTER_WIDTH
    return total_width * font_size / 1000


def round_up(value, step):
    return math.ceil(value / step) * step


def shape_xml(
    shape_id, parent_id, style, text, x, y, width, height, is_connectable=True
):
    return (
        f'<mxCell id="{shape_id}" parent="{parent_id}" style={quoteattr(style)} '
        f'value={quoteattr(text)} vertex="1" connectable="{int(is_connectable)}">'
        f'<mxGeometry x="{x}" y="{y}" width="{width}" height="{height}" as="geometry"/></mxCell>'
    )


def draw_device(device):
    inputs = device["inputs"]
    outputs = device["outputs"]
    row_count = max(len(inputs), len(outputs))
    has_name_on_top = row_count > MAX_ROWS_WITH_CENTERED_NAME

    name_width = max(text_width(line, NAME_FONT_SIZE) for line in device["label"])
    longest_label_width = max(
        text_width(label, LABEL_FONT_SIZE) for label, tag in inputs + outputs
    )
    label_columns_width = 2 * (longest_label_width + LABEL_PADDING)
    width = round_up(label_columns_width + name_width + NAME_PADDING, 20)

    device_style = DEVICE_STYLE
    first_row_y = 10
    height = row_count * ROW_HEIGHT + 20
    if has_name_on_top:
        device_style += TOP_NAME_STYLE
        first_row_y = TOP_NAME_HEIGHT
        height = row_count * ROW_HEIGHT + TOP_NAME_HEIGHT
        width = max(width, MIN_WIDTH_WITH_TOP_NAME)

    left_margin = TAG_WIDTH if inputs else 0
    right_margin = TAG_WIDTH if outputs else 0
    device_id = 2
    escaped_lines = [html.escape(line, quote=False) for line in device["label"]]
    name = "<br>".join(escaped_lines)
    shapes = [
        shape_xml(device_id, 1, device_style, name, left_margin, 0, width, height)
    ]

    for side, ports in (("left", inputs), ("right", outputs)):
        for row, (label, tag) in enumerate(ports):
            label_width = round_up(
                text_width(label, LABEL_FONT_SIZE) + LABEL_PADDING, 10
            )
            label_width = max(label_width, MIN_LABEL_WIDTH)
            label_x = 0
            tag_x = -TAG_WIDTH
            connection_x = 0
            if side == "right":
                label_x = width - label_width
                tag_x = width
                connection_x = 1

            row_y = first_row_y + row * ROW_HEIGHT
            tag_y = row_y + (ROW_HEIGHT - TAG_HEIGHT) // 2
            label_id = device_id + len(shapes)
            shapes.append(
                shape_xml(
                    label_id,
                    device_id,
                    LABEL_STYLE.format(align=side),
                    html.escape(label, quote=False),
                    label_x,
                    row_y,
                    label_width,
                    ROW_HEIGHT,
                    is_connectable=False,
                )
            )
            shapes.append(
                shape_xml(
                    label_id + 1,
                    device_id,
                    TAG_STYLE.format(connection_x=connection_x),
                    html.escape(tag, quote=False),
                    tag_x,
                    tag_y,
                    TAG_WIDTH,
                    TAG_HEIGHT,
                )
            )

    return {
        "title": device["title"],
        "xml": (
            '<mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>'
            + "".join(shapes)
            + "</root></mxGraphModel>"
        ),
        "w": left_margin + width + right_margin,
        "h": height,
    }


# shortcut: ignores rotation when it measures a drawing, handle it if rotated shapes look cut off
def read_drawing(path):
    file_name = path.relative_to(DEVICES_FOLDER)
    try:
        drawing = ET.parse(path)
    except ET.ParseError as error:
        fail(file_name, f"not a draw.io file ({error})")

    pages = drawing.findall("diagram")
    if len(pages) != 1:
        fail(file_name, f"it needs exactly one page, but has {len(pages)}")
    root = pages[0].find("mxGraphModel/root")
    if root is None:
        fail(
            file_name,
            "turn off File > Properties > Compressed in draw.io and save it again",
        )

    cells = list(root.iter("mxCell"))
    layer_ids = [cell.get("id") for cell in cells if cell.get("parent") == "0"]
    top_cells = [cell for cell in cells if cell.get("parent") in layer_ids]
    shapes = [
        cell.find("mxGeometry") for cell in top_cells if cell.get("vertex") == "1"
    ]
    if not shapes:
        fail(file_name, "the page has no shapes")

    left = min(number(shape, "x") for shape in shapes)
    top = min(number(shape, "y") for shape in shapes)
    right = max(number(shape, "x") + number(shape, "width") for shape in shapes)
    bottom = max(number(shape, "y") + number(shape, "height") for shape in shapes)

    line_points = [
        point
        for cell in top_cells
        if cell.get("edge") == "1"
        for point in cell.iter("mxPoint")
        if point.get("as") != "offset"
    ]
    for position in shapes + line_points:
        position.set("x", f"{number(position, 'x') - left:g}")
        position.set("y", f"{number(position, 'y') - top:g}")

    root_xml = ET.tostring(root, encoding="unicode").strip()
    root_xml = re.sub(r">\s+<", "><", root_xml)
    return {
        "title": get_component_name(path),
        "xml": f"<mxGraphModel>{root_xml}</mxGraphModel>",
        "w": right - left,
        "h": bottom - top,
    }


def number(element, attribute):
    return float(element.get(attribute, 0))


def read_components():
    components = {}
    for path in find_component_paths():
        name = get_component_name(path)
        file_name = path.relative_to(DEVICES_FOLDER)
        if name in components:
            fail(file_name, "another file has the same name")
        if path.suffix == ".yaml":
            components[name] = draw_device(read_device(path))
        elif path.suffix == ".drawio":
            components[name] = read_drawing(path)
        else:
            fail(file_name, "it isn't a .yaml or .drawio file")
    return components


def write_components(components):
    COMPONENTS_FOLDER.mkdir(parents=True, exist_ok=True)
    for old_path in COMPONENTS_FOLDER.glob("*.drawio"):
        old_path.unlink()
    for name, component in components.items():
        title = quoteattr(component["title"])
        drawing = (
            f"<mxfile><diagram name={title}>{component['xml']}</diagram></mxfile>\n"
        )
        (COMPONENTS_FOLDER / f"{name}.drawio").write_text(drawing, encoding="utf-8")


def write_library(components):
    entries = [
        {
            **component,
            "xml": html.escape(component["xml"], quote=False),
            "aspect": "fixed",
        }
        for component in components.values()
    ]
    entries.sort(key=lambda entry: entry["title"].lower())
    opening_tag = f"<mxlibrary title={quoteattr(LIBRARY_TITLE)}>"
    library = opening_tag + json.dumps(entries, indent=2) + "</mxlibrary>\n"
    (BUILD_FOLDER / "library.xml").write_text(library, encoding="utf-8")


def main():
    components = read_components()
    write_components(components)
    write_library(components)
    print(f"Built {len(components)} components")


if __name__ == "__main__":
    main()
