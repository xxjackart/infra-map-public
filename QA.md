# QA and sources

**Artifact:** Private AI Infrastructure, Architecture Atlas
**Version:** v7.0
**Review date:** 2026-12-19
**Owner:** [xxjackart](https://github.com/xxjackart)
**Audience:** technical readers evaluating architecture, security posture and engineering judgment

## Provenance model

- The published artifact is a layered capability map, not a network diagram or C4 container diagram.
- Every node is a capability. Product names identify representative implementations, not deployment boundaries.
- Edges describe logical dependencies and control flow, never physical routes or host placements.
- The Trust Plane is cross-cutting: its six controls apply to every layer.
- External model APIs are the explicit locality boundary shown in the reasoning plane; external content sources and cloud utilities stay outside the capability diagram.
- Internal notes and model sources stay outside this public repository.
- This public repository is a release mirror. It is not a dump of internal development history.

## Reproducible verification

Run from the repository root:

```bash
npm test
```

Latest verified result: **51 checks passed, 0 failed** (18 unit, 15 static, 6 print, 12 browser; 2026-12-19).

| Level | Command | Scope | Evidence |
|---|---|---|---|
| Unit | `npm run test:unit` | Node test runner | Node parsing, layers, edges, legacy hash aliases, prototype safety, plural metadata |
| Static | `npm run test:static` | Stdlib Python | DOM contract, 19 nodes, 16 edges, geometry without overlap, metadata, security scan, print contracts |
| Print | `npm run test:print` | Headless Chrome | Valid PDF, A4 landscape, 2-12 pages, `transform: scale(.58)`, no `zoom`, selected-node print pass |
| Browser | `npm run test:browser` | Headless Chrome | Selection, inspector, label fit, Previous/Next, Escape, Reset, trust view, legacy/invalid hashes, mobile pan, local-only resources |

No installation or third-party packages are required. Chrome is located through `CHROME_BIN` or standard macOS/Linux paths.

## Measured facts verified by the suite

- 19 capabilities across 5 layers: Surfaces 3, Agency 3, Intelligence 4, Automation & Records 3, Trust Plane 6
- All 19 node labels and subtitles fit inside their cards without ellipsis at desktop width
- 16 logical edges; every non-trust capability has at least one edge; exactly one boundary edge to External model APIs
- Print PDF: 8 pages A4 landscape (test range 2-12)
- No overlapping node boxes on the 1320x744 canvas; nodes stay inside their layer bands
- System and Trust boundary view switching verified in real Chrome
- Legacy deep link `#map-openwebui` resolves to RAG workspace; `#atlas-workflow` selects Workflow engine
- Invalid hashes `#atlas-toString` and `#atlas-__proto__` stay safe with no selection
- Mobile 390 px: canvas overflows, pan hint visible, selecting Recovery pans the canvas, Reset returns scroll to zero
- Desktop 1440 px: canvas fits and pan hint stays hidden
- Icons: 8/8 local SVG files served; all image elements load; no external runtime resources
- Em dash U+2014: absent from the public artifact
- Local sensitive-literal guard: optional `tests/local_blocklist.txt` is gitignored and never enters the public archive

## Review history

- v7.0 redesign started from user feedback that v6.2 System Metro no longer represented the intended visual or professional standard.
- Independent implementation review and test logs are recorded in the Redmine ticket and release journal.
- No unresolved BLOCKER or MAJOR findings at release time.

## Security checklist

- [x] No addresses, domains, hostnames, physical locations, ports, software versions, infrastructure usernames, exact data volumes, live health data or service-to-host mappings in the current artifact
- [x] No third-party runtime scripts, fonts, trackers or analytics
- [x] External inference and document embeddings disclosed as the explicit locality exception
- [x] Recovery statements describe operating requirements, not universal backup coverage
- [x] Third-party icons pinned to Simple Icons 16.35.0 with CC0 and trademark notes
- [x] Public repository contains only release artifacts, tooling source and executable tests
- [x] Print output is readable and A4 landscape; reduced motion disables animation

## Release checklist

- [x] Reproducible test suite passes
- [x] Independent release review
- [x] Scoped commit on public release mirror
- [x] GitHub Pages configured for `main /docs`
- [x] Public URL, social preview and QA links verified after deploy

## Public verification

- Release commit: `5b554a9` (22 files, clean release tree built in a fresh staging clone; no monorepo history, no local blocklist)
- Public URL: https://xxjackart.github.io/infra-map-public/ returns 200 with title `Private AI, engineered as a system | Architecture Atlas`
- Social preview: https://xxjackart.github.io/infra-map-public/social-preview.png returns 200, 1200x630 PNG, sha matches local release file
- `docs/map.js` returns 200 and sha matches local release file; icons and robots.txt return 200; `/model/infra.c4` returns 404
- QA evidence: https://github.com/xxjackart/infra-map-public/blob/main/QA.md returns 200
- Smoke verified 2026-12-19 22:54 CET (2026-12-19T21:54Z); full post-deploy log in the release journal.
