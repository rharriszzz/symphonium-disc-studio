# Listening Room

From this directory, with the dependencies in the project README installed, run

```sh
python3 refresh_audio.py
python3 build.py
node tests/playback.test.cjs
node tests/access.mjs
python3 -m http.server 8080 --bind 127.0.0.1 --directory public
```

Open http://127.0.0.1:8080/ in Chrome. The static page needs no account. The playlist has 24 titles and three tests. It omits disc changes. The encoder strips metadata and uses FFmpeg libmp3lame at quality 3. The build checks every path and digest in assets.json. Review any differences individually before updating that file.

The optional Worker uses a trusted identity gateway and BUCKET storage. Its source includes the public documents. Audio objects must be provisioned separately as mp3/ followed by the lowercase SHA-256 of the MP3 bytes. A new bucket starts empty. Static hosting is sufficient for the collection here. Never trust client-supplied authentication headers. The access tests simulate the gateway with local data.
