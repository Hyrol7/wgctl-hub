#!/usr/bin/env python3
"""Build share/static/icons.svg: an SVG sprite with the Tabler icons the panel uses (for developers).

  npm pack @tabler/icons@3.60.0 && tar xzf tabler-icons-3.60.0.tgz
  tools/icons.py package/icons/outline

The panel refers to an icon as <svg class="ic"><use href="/static/icons.svg?v=…#key"/></svg>.
Tabler Icons are MIT licensed (share/static/vendor/LICENSE-tabler-icons).
"""
import re
import sys
from pathlib import Path

ICONS = ["layout-dashboard", "router", "key", "world", "plug-connected", "users", "lock-access", "settings",
         "search", "menu-2", "moon", "sun", "logout", "topology-star-3", "x", "plus", "external-link",
         "alert-triangle", "circle-check", "info-circle", "circle-x", "server", "user", "list-details",
         "shield-lock", "bell", "language", "database", "arrow-right", "refresh", "fingerprint", "lock", "check", "zoom-check", "pencil",
         "devices", "inbox"]

OUT = Path(__file__).resolve().parent.parent / "share" / "static" / "icons.svg"


def main():
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if not src or not src.is_dir():
        sys.exit(__doc__)
    out = ['<svg xmlns="http://www.w3.org/2000/svg">']
    for name in ICONS:
        body = (src / f"{name}.svg").read_text()
        inner = re.search(r">\s*(.*)</svg>", body, re.S).group(1)
        inner = re.sub(r'<path stroke="none" d="M0 0h24v24H0z" fill="none"\s*/>', "", inner)
        inner = re.sub(r"\s*\n\s*", "", inner).replace(" />", "/>")
        out.append(f'<symbol id="{name}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
                   f'stroke-linecap="round" stroke-linejoin="round">{inner}</symbol>')
    out.append("</svg>\n")
    OUT.write_text("\n".join(out))
    print(f"{OUT}: {len(ICONS)} icons")


if __name__ == "__main__":
    main()
