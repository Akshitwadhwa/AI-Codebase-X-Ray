# AI Codebase X-Ray download website

Reference-inspired landing page for the desktop app. Original copy and CSS artwork; no Notchy assets or notch feature.

## Run locally

From the repository root:

```sh
python3 -m http.server 18770 --directory website
```

Open http://localhost:18770. No npm dependencies or build step are required.

## What works

- Responsive light/dark website and five-chapter scrolling Mac-style product tour.
- Editable illustrative repository URL; a preview only, not a real scan.
- Architecture, cited-answer, generated-test and change-impact illustrations.
- Mac/Windows links resolve to actual public GitHub release assets. If unavailable, the page clearly links to release availability instead.
- GitHub source/star links and installation notes.

The website does not embed the backend access key, GitHub token, or model credentials. Its public GitHub Releases request needs no token. Actual analysis occurs in the desktop app against the configured backend.

## Still to implement

AWS user login, per-user authorization, download-event storage and confirmed installation/activation telemetry are not part of this static demo. Download clicks alone cannot establish an installation count. Windows currently opens cloud setup on first launch and requires the privately supplied team key; it has no bundled Python runtime. Installers are unsigned demo builds.

The portal source is also maintained in the separate `ai-codebase-xray-website` folder next to the app checkout, with its Sites hosting configuration. Hosting identity and credentials are excluded from this portable copy.
