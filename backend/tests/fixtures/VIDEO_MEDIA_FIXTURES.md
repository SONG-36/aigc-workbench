`tt17_p01_permissions.sanitized.json` is a whitelist projection of the actual P01
response (`P01_20261116T082356_586962Z/response.body`, SHA-256
`d8cbfba0a80115451f841bab92ff823754110057fcae0da66508152d7e9a874d`).
All 19 entries explicitly have `allow_download=false`. URLs are replaced with an
inert redaction path; no signatures or API credentials are included. This verifies
denial, not permission to download these videos.

`cc0_flower_1s.mp4` is an offline synthetic-transport fixture, NOT a TikTok download.
Source: MDN's CC0 flower example,
https://interactive-examples.mdn.mozilla.net/media/cc0-videos/flower.mp4
Converted locally using Apple's avconvert, PresetLowQuality, duration 1 second.
18729 bytes; SHA-256 `9b693235ef7f299b9c68d93fd0e3aa16d4a206bc333cbe004fc841137fcd0e3c`.
It exercises complete playable MP4 delivery, boundaries and corruption detection
without contacting TikTok or a paid provider. A test that sets permission=true is
explicitly synthetic and does not override the historical permission evidence.
