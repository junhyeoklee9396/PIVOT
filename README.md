# PIVOT project page

Static site. No build step.

## Preview
    python3 -m http.server 8000
Open http://localhost:8000. Opening index.html directly will not draw the density plot.

## Publish on GitHub Pages
This page lives in junhyeoklee9396/PIVOT.
In Settings > Pages, choose Deploy from a branch > `main`, `/ (root)`.
Address: https://junhyeoklee9396.github.io/PIVOT/

If the address changes, update the `og:url` and `og:image` lines in `index.html`.

## Things to edit
| What | Where |
|---|---|
| Venue (now "arXiv 2026") | `index.html`, the line under the `VENUE` comment, and the BibTeX entry |
| Code button | `index.html`, uncomment the line in `.links` |
| Author links and affiliation | `index.html`, `.authors` and `.affil` |
| Densities and errors in the viewer, dot plot and density table | `static/js/objects.js` |
| Simulation shapes, friction, conditions (Drake) | `tools/simulate.py`; rerunning it rewrites `static/js/rollouts.json` |
| Real part meshes in the viewer | `static/models/README.md` |
| Colors and type | `static/css/style.css` |

The simulation viewer (`static/js/explorer.js`, `rollouts.json`, `tools/`) is not on the page at the moment: its shapes and
friction are assumed values, not the setup used in the paper.

three.js r170 is bundled under its MIT license (`static/js/THREE_LICENSE.txt`).
