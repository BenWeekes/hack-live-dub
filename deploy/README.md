# Deployment templates

These files assume an install under `/opt/live-dub`, an existing HTTPS nginx server,
and a healthy EGL/OpenGL GPU environment. Adjust the install path/user and remove GPU
switches for a slower CPU landmark setup. Put private settings in `/opt/live-dub/.env`
and provide the A2C model as a separately mounted file.

Install the slice/service templates in `/etc/systemd/system/`, run daemon-reload, then
start `live-dub.service`. On a shared host with an existing `mouth-live.slice`, reuse it
instead of replacing its limits. All Chrome/source/benchmark processes must join that
same two-core slice; child quotas do not increase the parent budget. Nginx proxies HTTP
controls only; media uses Agora directly. Set `PUBLIC_ORIGIN` to the public HTTPS origin
and enable the existing nginx web login. With `TRUST_PROXY_AUTH=true`, nginx must
set `X-Live-Dub-User` from `$remote_user` on the loopback proxy. Otherwise configure
`LIVE_DUB_ACCESS_TOKEN`. The app's optional token uses `X-Live-Dub-Token`, leaving the
HTTP Basic Authorization header available for the web login.

The resource/admission watchdog remains active. Driver changes or a reboot are not part
of deployment. Native SDK/model/provider errors close the session; private diagnostics
are under `.run/sessions`. The sample24h runtime limit bounds the controller, not a media
session; individual sessions last at most three minutes including startup.
