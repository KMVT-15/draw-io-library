#!/usr/bin/env python3
import re
import subprocess
import sys

from build import draw_device, expand_port, fail, find_component_paths, get_component_name, read_device


# shortcut: L-R always means left and right, change this if a device has ports lettered from L through R
def expand_range(range_label):
    stereo_range = re.fullmatch(r"(.+) L-R", range_label)
    if stereo_range:
        name = stereo_range[1]
        return [f"{name} L", f"{name} R"]

    letter_range = re.fullmatch(r"(.+) ([A-Z])-([A-Z])", range_label)
    if letter_range:
        name, first_letter, last_letter = letter_range.groups()
        if first_letter >= last_letter:
            fail(range_label, "the letters have to be in alphabetical order")
        letter_codes = range(ord(first_letter), ord(last_letter) + 1)
        return [f"{name} {chr(letter_code)}" for letter_code in letter_codes]

    number_range = re.fullmatch(r"(.+) (\d+)-(\d+)", range_label)
    if not number_range:
        fail(range_label, "write a range like 'In 1-8', 'SDI Out A-B' or 'Aux Out L-R'")
    name, first_number, last_number = number_range.groups()
    expanded_label = f"{name} {first_number}..{last_number}"
    range_ports = expand_port(expanded_label, "", range_label)
    return [label for label, tag in range_ports]


def collapse_ports(ports, range_label):
    range_labels = expand_range(range_label)
    matching_ports = [port for port in ports if port[0] in range_labels]
    if not matching_ports:
        return ports
    if len(matching_ports) < len(range_labels):
        fail(range_label, "some of these ports don't exist or are in another range")

    tags = {tag for label, tag in matching_ports}
    if len(tags) > 1:
        fail(range_label, f"these ports mix connectors ({', '.join(sorted(tags))})")

    first_row = ports.index(matching_ports[0])
    other_ports = [port for port in ports if port not in matching_ports]
    other_ports.insert(first_row, (range_label, tags.pop()))
    return other_ports


def collapse_device(device, range_labels):
    for range_label in range_labels:
        inputs = collapse_ports(device["inputs"], range_label)
        outputs = collapse_ports(device["outputs"], range_label)
        is_unchanged = inputs == device["inputs"] and outputs == device["outputs"]
        if is_unchanged:
            fail(range_label, "these ports don't exist or are in another range")
        device["inputs"] = inputs
        device["outputs"] = outputs


def main():
    if len(sys.argv) < 3:
        sys.exit("Usage: python3 collapse.py 'VideoHub 20x20 12G' 'In 1-8' 'Out 1-20'")
    device_name = sys.argv[1]
    range_labels = sys.argv[2:]

    yaml_paths = [path for path in find_component_paths() if path.suffix == ".yaml"]
    device_paths = {get_component_name(path): path for path in yaml_paths}
    device_path = device_paths.get(device_name)
    if not device_path:
        device_list = "\n".join(sorted(device_paths))
        sys.exit(f"There is no device '{device_name}'. Choose from:\n{device_list}")
    device = read_device(device_path)
    collapse_device(device, range_labels)

    component = draw_device(device)
    subprocess.run(["pbcopy"], input=component["xml"], encoding="utf-8", check=True)
    print(f"Copied {device['title']}. Paste it into draw.io.")


if __name__ == "__main__":
    main()
