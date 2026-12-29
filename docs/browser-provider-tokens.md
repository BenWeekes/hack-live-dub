# Direct browser translation with temporary credentials

The browser pipeline page includes a separate **Direct browser translation** audio
trial. Explicitly press Test direct translation. It streams the original English
reference audio in real time from the browser to Palabra Delta2 or Gemini 4 Live
Translate, and plays returned PCM locally. Targets currently exposed are French,
Spanish and German. This is a bounded provider transport test, not the full browser
dubbing pipeline: translated audio does not yet drive local A2C, mouth articulation,
video buffering or output RTC. Normal visual replay uses prepared reference tracks.

## Trust and limits

`POST /api/browser-token` accepts exactly `{provider, language}` after existing site
authentication and the exact configured Origin check. It uses private provider
credentials to create a single-use temporary credential, returned with no-store headers.
The master key never reaches the client. Browser media goes directly to the provider;
the broker has no audio endpoint. There is one mint in flight, a global three-attempts
per-minute limit and at most two admitted leases. This protects the small shared demo;
a production service needs account quotas and durable admission across restarts.

Palabra tokens are scoped to speech-to-speech WebSockets, a 60-second connect window
and a 180-second maximum stream. The broker returns Delta2 settings for English input
and the selected target. The token's product/transport scope does not enforce target or
task settings. Stop requests attempt revocation of the server-owned Palabra session;
failure retains its bounded admission lease until expiration. Session handles are
bound to the authenticated user; an unrelated user cannot revoke them.

Gemini tokens allow one initial connection, a 60-second new-session window and a
180-second expiration. Constraints lock `gemini-4-live-translate`, audio response
modality and target language (`generationConfig.translationConfig`). WebSockets use
the constrained v1beta endpoint with `access_token`. A stopped
browser closes the socket; the controller retains Gemini admission until expiration
because no revocation is implemented. Provider error bodies, URLs, tokens and captions
are excluded from reports and application logs. A temporary credential remains visible
in browser developer tools, so it must still be treated as a short-lived secret.

## Trial lifetime

The audio trial and visual/model tests cannot run together. Loading the page, opening
details and running the visual replay mint no token. The trial decodes the English
reference locally to 16kHz mono, sends PCM16 in paced 320ms chunks after setup acknowledgement,
and plays returned 24kHz PCM using bounded Web Audio scheduling. Input backpressure,
timer stalls over 500ms or an output queue over ten seconds end the trial explicitly.
This queue is diagnostic playback, not the native source-slot scheduler or a live-delay
guarantee. The trial allows ten seconds after the 20.87-second reference for response,
with an overall 55-second deadline and a 20-second setup deadline. Stop, hidden tab and
page exit close socket/audio, cancel timers and release the lease. A mint response
arriving after Stop is consumed and released rather than opening a connection.

Reports contain provider, language, sent/received duration, first-audio arrival and
numeric close code. They omit credentials, socket URLs, source bytes and transcripts.
First-audio arrival is transport evidence, not a fixed translation-latency SLA.

## Preparation and checks

Prepare reference assets with `prepare_browser_mouth.py`, then
`prepare_browser_languages.py`, using authorized local recordings and the separately
configured local model. Only derived reference coefficients/audio are served; no
trained weights are distributed. Run preparation and browser checks inside the existing
two-core `mouth-live.slice`.

Unit checks in `test_browser_tokens.py` and `test_server.py` use fake upstreams to verify
scopes, single-use limits, authentication, Origin, ownership, rate admission and error
redaction. `scripts/check_browser_provider.cjs` is a separate, explicit paid-provider
opt-in (`LIVE_DUB_PROVIDER_TESTS=1`) using the existing authenticated page. It requires
real returned audio and verifies that audio is never POSTed to the controller. Use the
public HTTPS URL with privately supplied test login, matching PUBLIC_ORIGIN.

Provider references: [Gemini ephemeral tokens](https://aistudio.google.com/docs/live-api/ephemeral-tokens),
[Palabra temporary sessions](https://docs.palabra.ai/docs/auth/temporary_sessions),
[Palabra WebSocket transport](https://docs.palabra.ai/docs/quick-start/websockets).
