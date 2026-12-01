"""Gathers the pages of the documentation website into a folder for GitHub Pages' Jekyll.

Only the pages a reader needs are copied. Each Markdown page gets its first heading as its title and is wrapped in raw
tags, since placeholders such as {{owner.region}} would otherwise be taken for Jekyll's own template language. The
README is the home page. A link to a file the site does not have, such as LICENSE or a sample's code, is pointed at
the file on GitHub instead of a page that does not exist.

Usage: python3 .github/pages/gather.py <repository> <site folder>
"""

import os
import re
import shutil
import sys

GITHUB = "https://github.com/synclane-dev/synclane/blob/main/"
FOLDERS = ["docs", "schemas", "assets"]
FILES = ["README.md", "ARCHITECTURE.md", "CHANGELOG.md", "SECURITY.md", "llms.txt", "llms-full.txt",
         "src/SyncLane.Cli/README.md", "src/SyncLane.AspNetCore/README.md"]
LEFT_OUT = ["docs/schema.sql"]
LINK = re.compile(r"(\]\()(?!https?:|mailto:|#)([^)\s#]+)((?:#[^)\s]*)?\))")


def gather(repository: str, site: str) -> None:
    os.makedirs(site, exist_ok=True)
    for folder in FOLDERS:
        shutil.copytree(os.path.join(repository, folder), os.path.join(site, folder), dirs_exist_ok=True)
    for name in FILES:
        target = os.path.join(site, name)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(os.path.join(repository, name), target)
    shutil.copyfile(os.path.join(repository, ".github", "pages", "_config.yml"), os.path.join(site, "_config.yml"))
    for name in LEFT_OUT:
        path = os.path.join(site, name)
        if os.path.exists(path):
            os.remove(path)

    for folder, _, names in os.walk(site):
        for name in names:
            if name.endswith(".md"):
                page = os.path.join(folder, name)
                with open(page, encoding="utf-8") as file:
                    text = file.read()
                with open(page, "w", encoding="utf-8") as file:
                    file.write(prepare(text, os.path.relpath(page, site), site))


def prepare(text: str, path: str, site: str) -> str:
    folder = os.path.dirname(path)

    def point(match: re.Match) -> str:
        target = os.path.normpath(os.path.join(folder, match.group(2)))
        if target.startswith("..") or os.path.exists(os.path.join(site, target)):
            return match.group(0)
        return f"{match.group(1)}{GITHUB}{target.replace(os.sep, '/')}{match.group(3)}"

    text = LINK.sub(point, text)
    heading = re.search(r"^# (.+)$", text, re.MULTILINE)
    title = heading.group(1).strip() if heading else os.path.splitext(os.path.basename(path))[0]
    front = ['---', 'title: "' + title.replace("\\", "\\\\").replace('"', '\\"') + '"']
    if path == "README.md":
        front.append("permalink: /")
    front.append("---")
    return "\n".join(front) + "\n{% raw %}\n" + text + "\n{% endraw %}\n"


if __name__ == "__main__":
    gather(sys.argv[1], sys.argv[2])
