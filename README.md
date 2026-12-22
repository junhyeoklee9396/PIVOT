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

## After changing anything in `static/`
    python tools/stamp.py
This makes returning visitors load the new files. Upload `index.html` together with the changed files.

## Things to edit
| What | Where |
|---|---|
| Venue (now "arXiv 2026") | `index.html`, the line under the `VENUE` comment, and the BibTeX entry |
| Code button | `index.html`, uncomment the line in `.links` |
| Author links and affiliation | `index.html`, `.authors` and `.affil` |
| Densities and errors in the viewer, dot plot and density table | `static/js/objects.js` |
| Friction, test conditions, densities of the simulation (Drake) | `tools/simulate.py`; rerunning it rewrites `static/js/rollouts.json` |
| Part meshes of the viewer | `tools/prepare_meshes.py` writes `static/models/*.glb` and `tools/assets.json` |
| Colors and type | `static/css/style.css` |

three.js r170 is bundled under its MIT license (`static/js/THREE_LICENSE.txt`).
