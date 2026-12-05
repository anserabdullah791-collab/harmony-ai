"""
Starting points.

A project should never begin as an empty folder. These scaffolds give Harmony
something real to build on, and give the boss something to open immediately.
"""

from __future__ import annotations

import datetime
from pathlib import Path
from typing import Dict


WEBSITE_INDEX = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{title}</title>
  <link rel="stylesheet" href="styles.css" />
</head>
<body>
  <header class="site-header">
    <a class="brand" href="#">{title}</a>
    <nav>
      <a href="#work">Work</a>
      <a href="#about">About</a>
      <a href="#contact">Contact</a>
    </nav>
  </header>

  <main>
    <section class="hero">
      <h1>{title}</h1>
      <p>Replace this line with the one idea this page should communicate.</p>
      <a class="button" href="#contact">Get in touch</a>
    </section>

    <section id="work">
      <h2>Work</h2>
      <div class="grid">
        <article class="card"><h3>Project one</h3><p>What it was, what changed.</p></article>
        <article class="card"><h3>Project two</h3><p>What it was, what changed.</p></article>
        <article class="card"><h3>Project three</h3><p>What it was, what changed.</p></article>
      </div>
    </section>

    <section id="about">
      <h2>About</h2>
      <p>Two or three honest sentences.</p>
    </section>

    <section id="contact">
      <h2>Contact</h2>
      <p><a href="mailto:hello@example.com">hello@example.com</a></p>
    </section>
  </main>

  <footer><p>&copy; {year} {title}</p></footer>
</body>
</html>
"""


WEBSITE_CSS = """/* {title} */

:root {{
  --bg: #0b0d10;
  --fg: #e9ecf1;
  --muted: #8a93a6;
  --accent: #6f8cff;
  --line: rgba(255, 255, 255, 0.08);
}}

* {{ box-sizing: border-box; }}

body {{
  margin: 0;
  background: var(--bg);
  color: var(--fg);
  font: 16px/1.65 -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, sans-serif;
  -webkit-font-smoothing: antialiased;
}}

a {{ color: inherit; text-decoration: none; }}

.site-header {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 22px 32px;
  border-bottom: 1px solid var(--line);
  position: sticky;
  top: 0;
  backdrop-filter: blur(14px);
  background: rgba(11, 13, 16, 0.75);
}}

.brand {{ font-weight: 600; letter-spacing: -0.01em; }}

nav {{ display: flex; gap: 22px; color: var(--muted); font-size: 14px; }}
nav a:hover {{ color: var(--fg); }}

main {{ max-width: 1080px; margin: 0 auto; padding: 0 32px; }}

.hero {{ padding: 96px 0 72px; max-width: 680px; }}
.hero h1 {{
  font-size: clamp(34px, 6vw, 58px);
  line-height: 1.05;
  letter-spacing: -0.03em;
  margin: 0 0 18px;
}}
.hero p {{ color: var(--muted); font-size: 18px; margin: 0 0 28px; }}

.button {{
  display: inline-block;
  padding: 12px 22px;
  border-radius: 999px;
  background: var(--accent);
  color: #08090c;
  font-weight: 600;
  font-size: 15px;
}}

section {{ padding: 56px 0; border-top: 1px solid var(--line); }}

h2 {{
  font-size: 13px;
  text-transform: uppercase;
  letter-spacing: 0.14em;
  color: var(--muted);
  margin: 0 0 28px;
}}

.grid {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: 18px;
}}

.card {{
  padding: 22px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.02);
}}
.card h3 {{ margin: 0 0 8px; font-size: 17px; }}
.card p {{ margin: 0; color: var(--muted); font-size: 14px; }}

footer {{
  padding: 40px 32px;
  color: var(--muted);
  font-size: 13px;
  border-top: 1px solid var(--line);
}}
"""


APP_JS = """/* {title} — application logic */

const state = {{
  items: [],
}};

function escapeHtml(value) {{
  return String(value).replace(/[&<>"']/g, (c) => ({{
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  }})[c]);
}}

function render() {{
  const list = document.querySelector("#list");
  if (!list) return;
  list.innerHTML = state.items.map((item) => `<li>${{escapeHtml(item)}}</li>`).join("");
}}

function addItem(text) {{
  if (!text.trim()) return;
  state.items.push(text.trim());
  render();
}}

document.addEventListener("DOMContentLoaded", () => {{
  const form = document.querySelector("#add-form");
  if (form) {{
    form.addEventListener("submit", (event) => {{
      event.preventDefault();
      const input = form.querySelector("input");
      addItem(input.value);
      input.value = "";
    }});
  }}
  render();
}});
"""


API_MAIN = '''"""
{title} — HTTP API.

Run:  python3 main.py
Then: http://localhost:8000/docs
"""

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="{title}")


class Item(BaseModel):
    name: str
    done: bool = False


ITEMS: list[Item] = []


@app.get("/health")
def health():
    return {{"ok": True}}


@app.get("/items")
def list_items():
    return ITEMS


@app.post("/items")
def add_item(item: Item):
    ITEMS.append(item)
    return item


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
'''


PY_MAIN = '''"""
{title}

Run: python3 main.py
"""


def main() -> None:
    print("{title} is running.")


if __name__ == "__main__":
    main()
'''


README = """# {title}

{description}

Created with Harmony Forge.

## Run

{run}
"""


def scaffold(name: str, template: str, path: Path) -> None:
    """Write a starter project into `path`."""
    title = name.replace("-", " ").replace("_", " ").title()
    year = datetime.date.today().year

    if template == "website":
        (path / "index.html").write_text(
            WEBSITE_INDEX.format(title=title, year=year), encoding="utf-8"
        )
        (path / "styles.css").write_text(WEBSITE_CSS.format(title=title), encoding="utf-8")
        (path / "README.md").write_text(
            README.format(
                title=title,
                description="A static website.",
                run="Open index.html in a browser, or press Run in Forge.",
            ),
            encoding="utf-8",
        )

    elif template == "webapp":
        (path / "index.html").write_text(
            WEBSITE_INDEX.format(title=title, year=year), encoding="utf-8"
        )
        (path / "styles.css").write_text(WEBSITE_CSS.format(title=title), encoding="utf-8")
        (path / "app.js").write_text(APP_JS.format(title=title), encoding="utf-8")
        (path / "README.md").write_text(
            README.format(
                title=title,
                description="A browser application.",
                run="Press Run in Forge, or open index.html directly.",
            ),
            encoding="utf-8",
        )

    elif template == "api":
        (path / "main.py").write_text(API_MAIN.format(title=title), encoding="utf-8")
        (path / "requirements.txt").write_text("fastapi\nuvicorn\n", encoding="utf-8")
        (path / "README.md").write_text(
            README.format(
                title=title,
                description="A Python HTTP API.",
                run="pip install -r requirements.txt\npython3 main.py",
            ),
            encoding="utf-8",
        )

    elif template == "python":
        (path / "main.py").write_text(PY_MAIN.format(title=title), encoding="utf-8")
        (path / "README.md").write_text(
            README.format(
                title=title,
                description="A Python program.",
                run="python3 main.py",
            ),
            encoding="utf-8",
        )

    else:
        (path / "README.md").write_text(
            README.format(
                title=title,
                description="An empty project.",
                run="Add files, then press Run.",
            ),
            encoding="utf-8",
        )


TEMPLATES: Dict[str, str] = {
    "website": "Static site — index.html, styles.css",
    "webapp": "Browser app — HTML, CSS, JavaScript",
    "api": "Python HTTP API — FastAPI",
    "python": "Python program",
    "empty": "Just a README",
}
