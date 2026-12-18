"""Put together the pages served at abnegative-dev.github.io/open-door.

    python scripts/build_site.py OUT_DIR

OUT_DIR receives:

    index.html, app.js, example.mjs   the page that files a claim in front of you (site/)
    lib/*.mjs                         the JavaScript checker it runs, copied from js/ unchanged
    examples.html                     every example packet and what the checker found: docs/index.html
                                      with links to the other pages added (scripts/build_demo.py)
    .nojekyll                         so that GitHub Pages serves the files as they are

Nothing is bundled or minified. What the page runs is what is in js/.
"""

import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import build_demo  # noqa: E402

LIBRARY = ("canonical.mjs", "read.mjs", "text.mjs", "packet.mjs", "sign.mjs", "check.mjs")


def build(out_dir):
    os.makedirs(os.path.join(out_dir, "lib"), exist_ok=True)
    for name in sorted(os.listdir(os.path.join(ROOT, "site"))):
        shutil.copyfile(os.path.join(ROOT, "site", name), os.path.join(out_dir, name))
    for name in LIBRARY:
        shutil.copyfile(os.path.join(ROOT, "js", name), os.path.join(out_dir, "lib", name))
    with open(os.path.join(out_dir, "examples.html"), "w", encoding="utf-8") as handle:
        handle.write(build_demo.build(on_site=True))
    with open(os.path.join(out_dir, ".nojekyll"), "w", encoding="utf-8"):
        pass
    return sorted(os.listdir(out_dir))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print("\n".join(build(sys.argv[1])))
