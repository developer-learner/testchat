# Third-party libraries (not written in this project)

Stored here so that maths and code colouring work without internet.
Downloaded unchanged from jsDelivr on 2026-12-28 with the owner's approval;
every file's SHA-256 matched the hash jsDelivr publishes for it.

| Folder | Library | Version | Licence | Source |
|---|---|---|---|---|
| `katex/` | KaTeX: `katex.min.js`, `katex.min.css`, the 20 `.woff2` fonts | 0.19.4 | MIT (`katex/LICENSE`) | npm package `katex` |
| `highlight/` | highlight.js, common-languages build: `highlight.min.js` | 11.13.0 | BSD-3-Clause (`highlight/LICENSE`) | npm package `@highlightjs/cdn-assets` |

Only the `.woff2` fonts are kept: `katex.min.css` lists them first, and every
browser the app supports reads them. Do not edit these files; replace them with
a newer release instead.
