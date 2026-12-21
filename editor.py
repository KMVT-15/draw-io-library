#!/usr/bin/env python3
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from build import (
    DEVICES_FOLDER,
    ROOT,
    draw_device,
    fail,
    find_component_paths,
    get_component_name,
    read_device,
    read_drawing,
)
from collapse import collapse_device

HOST = "0.0.0.0"
PORT = 8000


def find_paths_by_file_name():
    paths = [path for path in find_component_paths() if path.suffix in (".yaml", ".drawio")]
    return {path.relative_to(DEVICES_FOLDER).as_posix(): path for path in paths}


def is_next_in_range(previous, current):
    if isinstance(previous, int) and isinstance(current, int):
        return current == previous + 1
    if isinstance(previous, str) and isinstance(current, str):
        is_stereo_pair = previous == "L" and current == "R"
        return is_stereo_pair or ord(current) == ord(previous) + 1
    return False


def find_port_groups(ports):
    groups = []
    for label, tag in ports:
        ordered_label = re.fullmatch(r"(.+) (\d+|[A-Z])", label)
        if not ordered_label:
            continue
        name, position = ordered_label.groups()
        if position.isdigit():
            position = int(position)
        continues_last_group = (
            groups
            and groups[-1]["name"] == name
            and groups[-1]["tag"] == tag
            and is_next_in_range(groups[-1]["last"], position)
        )
        if continues_last_group:
            groups[-1]["last"] = position
            groups[-1]["positions"].append(position)
        else:
            groups.append(
                {
                    "name": name,
                    "tag": tag,
                    "first": position,
                    "last": position,
                    "positions": [position],
                }
            )
    return [group for group in groups if group["last"] > group["first"]]


def list_components():
    components = []
    for file_name, path in find_paths_by_file_name().items():
        title = get_component_name(path)
        groups = []
        if path.suffix == ".yaml":
            device = read_device(path)
            title = device["title"]
            groups = find_port_groups(device["inputs"]) + find_port_groups(device["outputs"])
        family = title
        variant = "Standard"
        is_in_folder = path.parent != DEVICES_FOLDER
        if is_in_folder:
            family = path.parent.name
            variant = path.stem
        components.append(
            {
                "file": file_name,
                "title": title,
                "family": family,
                "variant": variant,
                "groups": groups,
            }
        )
    components.sort(key=lambda component: (component["family"].lower(), component["title"].lower()))
    return components


# shortcut: finds ports by name only, add the side if a component uses one name on both sides
def flip_ports(device, flipped_labels):
    inputs = device["inputs"]
    outputs = device["outputs"]
    flipped_inputs = [port for port in inputs if port[0] in flipped_labels]
    flipped_outputs = [port for port in outputs if port[0] in flipped_labels]
    kept_inputs = [port for port in inputs if port not in flipped_inputs]
    kept_outputs = [port for port in outputs if port not in flipped_outputs]
    device["inputs"] = kept_inputs + flipped_outputs
    device["outputs"] = kept_outputs + flipped_inputs


def draw_component(file_name, range_labels, flipped_labels, deleted_labels):
    path = find_paths_by_file_name().get(file_name)
    if not path:
        fail(file_name, "there is no such component")
    if path.suffix == ".drawio":
        drawing = read_drawing(path)
        return {**drawing, "copied_xml": drawing["xml"]}
    device = read_device(path)
    flip_ports(device, flipped_labels)
    collapse_device(device, range_labels)
    component = draw_device(device)

    device["inputs"] = [port for port in device["inputs"] if port[0] not in deleted_labels]
    device["outputs"] = [port for port in device["outputs"] if port[0] not in deleted_labels]
    has_ports = device["inputs"] or device["outputs"]
    component["copied_xml"] = draw_device(device)["xml"] if has_ports else ""
    return component


class EditorHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        query = parse_qs(url.query)

        if url.path == "/":
            page = (ROOT / "editor.html").read_text(encoding="utf-8")
            self.send(200, "text/html", page)
            return

        try:
            if url.path == "/components":
                answer = list_components()
            elif url.path == "/component":
                file_name = query.get("file", [""])[0]
                answer = draw_component(
                    file_name,
                    query.get("range", []),
                    query.get("flipped", []),
                    query.get("deleted", []),
                )
            else:
                self.send(404, "text/plain", "Not found")
                return
        except SystemExit as error:
            self.send(400, "text/plain", str(error))
            return
        self.send(200, "application/json", json.dumps(answer))

    def send(self, status, content_type, text):
        body = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def main():
    print(f"Editor running at http://localhost:{PORT}")
    ThreadingHTTPServer((HOST, PORT), EditorHandler).serve_forever()


if __name__ == "__main__":
    main()
