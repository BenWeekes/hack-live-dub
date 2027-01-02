# 08 Security

> Protect provider credentials, Agora authorization and private media diagnostics.

## Secrets and assets

- Keep provider keys and Agora certificates only in a private ignored environment file, preferably mode 0600. An ignored file alone cannot guarantee no leak: code, logs, proxy configuration and deployment permissions must preserve this boundary.
- The browser receives short-lived RTC tokens and, only for an explicit direct-provider
  test, single-use provider session tokens; never master provider keys or the app certificate.
  The authenticated exact-Origin broker has global mint/lease bounds, no-store responses
  and owner-bound Palabra revocation. Gemini leases remain admitted until expiration.
  [Token scopes and limits](../../browser-provider-tokens.md).
- Never commit `.env`, `.models`, `.deps`, `.run`, `.build`, trained weights, datasets, logs or arbitrary captured media. The only recording exception is the reviewed submission demo listed by hash in `submission/media-manifest.json`. Run the export audit before publication.
- Keep A2C weights outside the checkout. Included reference geometry/textures and inference/rendering implementation retain their provenance; code and reference assets have separate terms in NOTICE.md.

## Web trust

- Bind the controller to loopback behind HTTPS and the existing nginx login.
- Enable `TRUST_PROXY_AUTH` only with a trusted loopback proxy that overwrites `X-Live-Dub-User` from authenticated `$remote_user`.
- Do not forward client-controlled identity or expose the backend port. The page has no separate access-code field.
- Optional operator tokens use `X-Live-Dub-Token`; legacy Bearer also works for direct API calls. Preserve Basic Authorization for site login.
- Review CSP permits same-origin timeline requests; external connections remain blocked.
- Origin checks protect mutation requests; channel/UID validation and scoped tokens protect media selection.

## Private data and errors

Source audio leaves the host for the chosen translation provider; Agora transports source and generated media. Runtime captions/logs are private. Closed report archives omit captions; safe provider metadata excludes raw descriptions, URLs and arbitrary reason strings. Native token configuration is removed on readiness and failure cleanup. Treat report access and source-channel access as authorized operations.

The opt-in recording analyzer sends the selected final audio to Soniox for independent STT. It reads `SONIOX_API_KEY` from an explicitly supplied private file without copying that file. Uploaded audio and transcription jobs are deleted after fetching results; cleanup outcomes are recorded without credentials. Transcripts and analysis remain beside ignored authenticated review media and must not be committed.

## Related Deep Dives

- [Private settings and trust configuration](../../setup.md)
- [Site login](../../operations.md)
- [Export scope and provenance](../../scope.md)
- [Component licenses and Trulience credit](../../../NOTICE.md)
