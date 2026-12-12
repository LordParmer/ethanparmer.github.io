# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Two co-primary audiences, weighted equally:

- **Practitioners:** data engineers, platform architects and QA/validation staff running Databricks in GxP-regulated healthcare, life sciences and finance. They usually arrive from a search for one specific problem (retention, audit trails, Unity Catalog permissions, ALCOA+), read closely, copy code and queries, and return to reference material.
- **Reviewers:** Databricks MVP reviewers, community leads, conference committees and hiring managers judging Ethan Parmer's depth and credibility, often in a few minutes and often from a link in a nomination, LinkedIn post or talk proposal.

## Product Purpose

ethanparmer.dev is the personal site of Ethan Parmer, Lead Data Engineer. It exists to make him a go-to source for Databricks in regulated industries and to support a Databricks MVP nomination.

Success over the next year means all of:

- MVP recognition, with the site serving as primary evidence
- return readers who bookmark the guide, reference pages and tools
- newsletter signups for a monthly digest
- talks, community roles and other opportunities that trace back to the site

## Positioning

Databricks writing from someone who builds lakehouses under GxP and financial regulation every day. Posts start from an auditor's question and answer it with platform defaults, configuration and code that have been tested in a real workspace. The lane is narrow on purpose: Databricks for regulated industries (GxP, healthcare, life sciences, finance).

## Operating Context

- Practitioners read on desktop at work, beside a Databricks workspace, often copying SQL, Python and config into notebooks; long tables and code blocks are normal.
- Reviewers skim on phones and laptops from shared links.
- Content arrives about twice a month, each piece shared with a short summary on LinkedIn and the Databricks Community.
- Site: Hugo with the PaperMod theme (git submodule), customised through `layouts/` and `assets/css/extended/custom.css`; deployed to GitHub Pages by GitHub Actions; Cloudflare DNS; GoatCounter analytics.

## Capabilities and Constraints

- Current pages: home (hero, info strip, focus areas), Posts, Projects, About, Search, RSS.
- Every post gets generated artwork from `tools/post_art.py`, seeded by slug with a colour per tag, used for the post card, post header and share image. The deploy workflow regenerates missing art.
- `{{< callout >}}` shortcode exists for in-post callouts.
- Pages load Instrument Serif, Inter and JetBrains Mono, self-hosted as WOFF2 in `static/fonts/` (`@font-face` in `assets/css/extended/custom.css`); the TTFs in `assets/fonts/` are used only to render generated images. A first load under 100 KB is planned.
- Planned, not yet built: a multi-chapter "GxP on Databricks" guide; reference pages (Unity Catalog permissions cheat sheet, history-retention table settings, an audit-log query library); small interactive tools such as a retention checker; a monthly "release notes, explained for regulated teams" digest with an email newsletter; a public repo of deployment templates; a talks and community page.
- Undecided: newsletter provider; whether light mode stays (and if so, as a designed "print edition") or the site goes dark-only.

## Brand Commitments

- Name and wordmark: "Ethan Parmer" in italic Instrument Serif over a red spray-paint swipe; favicon is an italic E over the swipe. Two rounds of icon marks were rejected; keep the wordmark.
- Hero: Ethan's front-facing black-and-white portrait (`assets/images/portrait.jpg`), blended into the page, kept still, with nothing drawn over it.
- Copy is factual and engineering-focused. Creativity shows through the visuals, never through artist language in the words (no "artist's eye", no named artists).
- Never: crosshairs, scope-like rings, laser dots, paint splatters or drips, or red splashes near the portrait (they read as violence).
- Do not publish an email address until Ethan supplies one (`params.contact.email` is empty on purpose).
- Voice: first person, plain, precise; states documented defaults and limits rather than hype.

## Evidence on Hand

- Databricks Certified Data Engineer Associate and Professional, with credential links in `hugo.yaml`.
- Published posts: "GxP-ready pipelines on Databricks: an ALCOA+ map" (2026-10-15) and "Your evidence expires: building an audit-evidence layer you own" (2026-11-22), tested in a workspace.
- Portrait, wordmark and generated post art under `assets/images/`.
- No talks, testimonials, client names, case studies, newsletter subscriber counts or community stats yet. Do not invent any.

## Product Principles

1. Stay in the lane: every page serves Databricks practitioners in regulated industries.
2. Show the work: real defaults, real configuration, code that has been run. Accuracy beats volume.
3. Build things worth bookmarking: guides, reference pages and tools, not only posts.
4. Earn credibility at a glance and in depth: a reviewer should grasp the expertise in seconds, and a practitioner should find it holds up line by line.
5. Let the design carry the personality; keep the words factual.

## Accessibility & Inclusion

WCAG 2.2 AA across the site, including colour contrast, keyboard access, screen-reader structure for tables and code, and respect for reduced-motion preferences.
