#!/usr/bin/env python3
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from build import DEVICES_FOLDER, ROOT, draw_device, fail, read_device, read_drawing
from collapse import collapse_device

HOST = "0.0.0.0"
PORT = 8000


def find_component_paths():
    paths = sorted(DEVICES_FOLDER.iterdir())
    return {path.name: path for path in paths if path.suffix in (".yaml", ".drawio")}


def find_port_groups(ports):
    groups = []
    for label, tag in ports:
        numbered_label = re.fullmatch(r"(.+) (\d+)", label)
        if not numbered_label:
            continue
        name = numbered_label[1]
        number = int(numbered_label[2])
        continues_last_group = groups and groups[-1] == {
            "name": name,
            "tag": tag,
            "first": groups[-1]["first"],
            "last": number - 1,
        }
        if continues_last_group:
            groups[-1]["last"] = number
        else:
            groups.append({"name": name, "tag": tag, "first": number, "last": number})
    return [group for group in groups if group["last"] > group["first"]]


def list_components():
    components = []
    for file_name, path in find_component_paths().items():
        title = path.stem
        groups = []
        if path.suffix == ".yaml":
            device = read_device(path)
            title = device["title"]
            groups = find_port_groups(device["inputs"]) + find_port_groups(device["outputs"])
        components.append({"file": file_name, "title": title, "groups": groups})
    components.sort(key=lambda component: component["title"].lower())
    return components


def draw_component(file_name, range_labels):
    path = find_component_paths().get(file_name)
    if not path:
        fail(file_name, "there is no such component")
    if path.suffix == ".drawio":
        return read_drawing(path)
    device = read_device(path)
    collapse_device(device, range_labels)
    return draw_device(device)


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
                answer = draw_component(file_name, query.get("range", []))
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
