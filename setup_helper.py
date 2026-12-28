#!/usr/bin/env python3
"""Careful file edits for install.sh. Python standard library only.

Every edit is made on a copy in memory and checked before the real file is written.
Usage: setup_helper.py mounts CONTAINER | add-card CONTAINER CONF | remove-card CONTAINER CONF
       | add-mount COMPOSE_FILE HOST_FOLDER
"""
import json
import re
import subprocess
import sys

START, END = "# >>> solar panel (added by install.sh)", "# <<< solar panel"
CARD = f"""{START}
- name: Solar
  icon: fas fa-sun
  displayData:
    cols: 2
  widgets:
    - type: embed
      options:
        html: '<div id="odin-solar"></div>'
        scriptSrc: /solar/card.js
{END}
""".splitlines()
# Dashy has a YAML reader and Python does not, so Dashy's own container reads both versions.
NODE = """const m=require('/app/node_modules/js-yaml'),y=m.default||m;
let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{const [a,b]=JSON.parse(s).map(t=>y.load(t));
const solar=x=>JSON.stringify(x).includes('/solar/card.js');
const rest=c=>JSON.stringify({...c,sections:(c.sections||[]).filter(x=>!solar(x))});
const n=c=>(c.sections||[]).filter(solar).length;
console.log(JSON.stringify({same:rest(a)===rest(b),after:n(b)}))})"""


def stop(text):
    sys.exit("  " + text)


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def write(path, text):
    """Same file, new contents: a container would not notice a replaced file until a restart."""
    with open(path, "r+", encoding="utf-8", newline="") as f:
        f.write(text)
        f.truncate()


def check(container, old, new, want):
    r = subprocess.run(["docker", "exec", "-i", container, "node", "-e", NODE],
                       input=json.dumps([old, new]), universal_newlines=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        result = json.loads(r.stdout)
    except ValueError:
        stop("Dashy could not read the edited settings file, so it was not changed.")
    if not result["same"] or result["after"] != want:
        stop("The edited settings file did not come out right, so it was not changed.")


def mounts(container):
    """Prints two lines: the settings file, and the folder already served at /solar (or -)."""
    data = json.loads(subprocess.check_output(["docker", "inspect", container]))[0]
    binds = {m["Destination"]: m["Source"] for m in data["Mounts"] if m["Type"] == "bind"}
    whole = binds.get("/app/user-data")
    print(binds.get("/app/user-data/conf.yml") or (whole + "/conf.yml" if whole else "-"))
    print(binds.get("/app/user-data/solar") or (whole + "/solar" if whole else "-"))


def add_card(container, path):
    old = read(path)
    nl = "\r\n" if "\r\n" in old else "\n"
    lines = old.splitlines()
    try:
        top = next(i for i, l in enumerate(lines) if re.match(r"sections:\s*(#.*)?$", l))
        first = next(l for l in lines[top + 1:] if l.strip() and l.strip()[0] != "#")
        indent = re.match(r"( *)- ", first).group(1)
    except (StopIteration, AttributeError):
        stop("Could not find the list of sections in " + path + ", so it was not changed.")
    end = next((i for i in range(top + 1, len(lines)) if re.match(r"[^\s#-]", lines[i])), len(lines))
    while not lines[end - 1].strip() or lines[end - 1].startswith("#"):
        end -= 1
    new = nl.join(lines[:end] + [indent + l for l in CARD] + lines[end:]) + nl
    check(container, old, new, 1)
    write(path, new)


def remove_card(container, path):
    old = read(path)
    lines = old.splitlines(keepends=True)
    a = [i for i, l in enumerate(lines) if l.strip() == START]
    b = [i for i, l in enumerate(lines) if l.strip() == END]
    if len(a) != 1 or len(b) != 1 or b[0] < a[0]:
        stop("install.sh's markers are not around the Solar card, so remove that card yourself in\n  "
             + path + "\n  (or in Dashy's editor), then run this again.")
    new = "".join(lines[:a[0]] + lines[b[0] + 1:])
    check(container, old, new, 0)
    write(path, new)


def add_mount(path, folder):
    lines = read(path).splitlines(keepends=True)
    hits = [i for i, l in enumerate(lines)
            if re.match(r"\s*- .*:/app/user-data/conf\.yml(:\w+)?['\"]?\s*(#.*)?$", l)]
    if len(hits) != 1:
        stop("Could not tell where to add the folder in " + path + ".\n"
             f"  Add this under Dashy's volumes yourself, then run install.sh again:\n"
             f"      - {folder}:/app/user-data/solar:ro")
    i = hits[0]
    if not lines[i].endswith("\n"):
        lines[i] += "\n"
    indent = re.match(r"\s*", lines[i]).group()
    lines.insert(i + 1, f"{indent}- {folder}:/app/user-data/solar:ro\n")
    write(path, "".join(lines))


if __name__ == "__main__":
    {"mounts": mounts, "add-card": add_card, "remove-card": remove_card,
     "add-mount": add_mount}[sys.argv[1]](*sys.argv[2:])
