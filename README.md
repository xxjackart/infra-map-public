# Private AI Infrastructure · Architecture Atlas

An interactive, security-conscious architecture atlas of a local-first AI platform: five responsibility layers, bounded agency, explicit trust boundaries and the decisions that hold them together.

**Live:** https://xxjackart.github.io/infra-map-public/

**Version:** v7.0 · **Edition:** December 2026 · **Owner:** [xxjackart](https://github.com/xxjackart)

Static HTML + CSS + vanilla JavaScript. No external runtime dependencies, no tracking, no build step.

## Explore the atlas

- **19 capabilities across 5 layers:** Surfaces, Agency, Intelligence, Automation & Records, and a cross-cutting Trust Plane.
- **16 logical edges:** dependency and control flow between capabilities, including one explicit external model API boundary.
- **Interactive inspector:** every node exposes its responsibility, tools, operating boundary and failure behaviour.
- **System and Trust boundary views:** inspect the full platform or isolate cross-cutting controls and the external locality exception.
- **Deep links:** `#atlas-workflow` shares a specific capability. Legacy v6 links such as `#map-openwebui` still resolve to the redesigned capability.
- **Previous / Next / Reset / Escape:** keyboard-friendly traversal. The mobile canvas pans horizontally without shrinking labels.
- **Editorial record:** signal-to-action control points, eight architectural decisions with rejected alternatives, a responsibility index and a threat-modeled public boundary.

## Public artifact

Only `docs/` belongs to the published site. Internal development models and notes stay outside this public repository.

- `docs/index.html`: page, responsive and print styles, capability definitions and accessible relationship text
- `docs/map.js`: UMD interaction module shared by the browser and Node tests
- `docs/icons/`: local SVG brand icons pinned to Simple Icons 16.35.0; monograms are original inline labels
- `docs/social-preview.png`: 1200x630 sharing image
- `docs/robots.txt` and `docs/.nojekyll`: GitHub Pages support
- `tools/social.html` and `tools/make_social.sh`: reproducible source and renderer for the social preview card
- `tests/`: unit, static, print and real-browser regression harness
- `QA.md`: review evidence and release checklist
- `THIRD_PARTY_NOTICES.md`: icon provenance and licensing

GitHub Pages source: `main` branch, `/docs` folder. This public repository is a clean release mirror, not a dump of internal development history.

## Local preview

```bash
python3 -m http.server 4174 --directory docs
```

Open `http://127.0.0.1:4174/`.

## Regression tests

No installation or third-party packages are required.

```bash
npm test
```

The suite runs four levels:

1. **Unit:** Node's built-in test runner for node parsing, layer counts, edge selection, legacy hashes, prototype-key safety and metadata.
2. **Static:** HTML skeleton, ARIA and IDs, local assets, metadata, geometry (no overlapping nodes), node/edge counts, security scans and print contracts.
3. **Print:** headless Chrome PDF generation, A4 landscape geometry, readable print CSS and a selected-node PDF pass.
4. **Browser:** real Chrome interactions for selection, inspector, Previous/Next, Escape, Reset, legacy deep links, invalid hashes, trust view, mobile pan and local-only resources.

Individual commands:

```bash
npm run test:unit
npm run test:static
npm run test:print
npm run test:browser
```

Set `CHROME_BIN` if Chrome is not installed in a standard location.

## Changelog

### v7.0 · 2026-12-19

- Complete visual and informational redesign from v6.2 System Metro to Architecture Atlas
- Five-layer capability model with 19 nodes, 16 logical edges and an external locality boundary
- Inspector with boundary and failure notes; System / Trust boundary view switch
- Legacy v6 deep links preserved through an alias map
- Editorial sections: signal-to-action path, decision record with rejected alternatives, responsibility index, public boundary statement
- New 1200x630 social preview and a rebuilt four-level regression suite
- Hardened public boundary: no addresses, domains, hostnames, locations, ports, versions, usernames, volumes, live health or host mappings

### v6.2 · 2026-10-25

- System metro capability map, standards audit remediation and public release mirror

## Security boundary

The public presentation intentionally includes tool names, responsibilities and architectural patterns only. It omits addresses, domains, hostnames, locations, ports, software versions, infrastructure usernames, exact data volumes, live health data and service-to-host mappings.

Recovery statements are operating requirements, not claims that every workload has a tested backup. The public GitHub author identity is intentional project identity, not an infrastructure credential or deployment identifier.

This is a capability map, not a network map.
