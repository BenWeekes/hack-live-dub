# Live Dub — Repo Card

> Translate an Agora speaker and drive an experimental generated lower face from the translated audio.

## Identity

| Field | Value |
| --- | --- |
| Repo | `BenWeekes/hack-live-dub` (public hackathon package) |
| Type | api-service with browser application |
| Language | Python 3.12 / aiohttp, JavaScript, Go / Agora, OpenGL |
| Deploy Target | Linux GPU host; systemd and nginx at `https://sa-dev.agora.io/live-dub/` |
| Team | Ben Weekes and Yi Zu · 13LiveDub · RTE+ |
| Last Reviewed | 2026-12-20 · current-frame recovery, pre-warmed demonstrations and optional Gemini speech fitting design |

## L1 — Summaries

Read all eight summaries at session start; follow their deep-dive links only as needed. These documents describe the current system and operating procedures, not development history.

| File | Purpose | Audience |
| --- | --- | --- |
| [01_setup](L1/01_setup.md) | Install dependencies, configure private settings and start locally | Use & Maintain |
| [02_architecture](L1/02_architecture.md) | Understand the media path and timing decisions | Maintain |
| [03_code_map](L1/03_code_map.md) | Find code and owning documents | Maintain |
| [04_conventions](L1/04_conventions.md) | Preserve lifecycle, diagnostics and documentation rules | Maintain |
| [05_workflows](L1/05_workflows.md) | Test, deploy and operate safely on the shared host | Use & Maintain |
| [06_interfaces](L1/06_interfaces.md) | Understand HTTP, Agora and model boundaries | Use & Maintain |
| [07_gotchas](L1/07_gotchas.md) | Recognize quality and runtime limitations | Maintain |
| [08_security](L1/08_security.md) | Protect credentials, media and proxy authentication | Use & Maintain |
