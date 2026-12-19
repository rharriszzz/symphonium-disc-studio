# Listening Room

From this directory, with the dependencies in the project README installed, run

```sh
python3 refresh_audio.py
python3 build.py
node tests/playback.test.cjs
node tests/access.mjs
python3 -m http.server 8080 --bind 127.0.0.1 --directory public
```

Open http://127.0.0.1:8080/ in Chrome. The static page needs no account. The playlist has 28 titles and three tests. It omits disc changes. The encoder strips metadata and uses FFmpeg libmp3lame at quality 3. The build checks every path and digest in assets.json. Review any differences individually before updating that file.

Use `?collection=bach-grieg` for the five Bach and Grieg pieces. The build bundles their MP3s and the sparse Prelude No. 17 by digest. It also supplies the matching titles and layouts to earlier member snapshots.

The optional Worker uses a trusted identity gateway and BUCKET storage. Its source includes the public documents. Public supplements listed in build.py ship with their audio and can update an older member snapshot at read time. Keep them available for frozen links until their matching MP3s have been provisioned in storage. Other audio objects must be provisioned separately as mp3/ followed by the lowercase SHA-256 of the MP3 bytes. A new bucket starts empty. Static hosting is sufficient for the collection here. Never trust client-supplied authentication headers. The access tests simulate the gateway with local data.

## Sharing one piece

On the hosted site the sharing owner can open **Share piece** below the selected arrangement, choose **Get permanent link**, then **Copy link**. Only share music, recordings and layouts you have permission to share. Anyone holding the whole URL, including the fragment, can play and forward all versions of that piece. No account is needed. Links have no expiry. The ordinary address bar in the full collection still gives a sign-in bookmark.

The Worker needs private R2 storage and the trusted identity gateway. A single approved listener is the default sharing owner. With multiple listeners set the server-only SHARE_OWNER to the approved owner's email. Existing listener authentication and any ID pin still apply. Only a same-origin owner request can save a snapshot. A link references that snapshot, even after later catalog changes. Keep the pieces/ and piece-ids/ objects and their referenced mp3/ objects. Do not add production URLs or snapshots to source, logs or test fixtures.

The static public build has no issuing control. Run the access tests to exercise sharing with synthetic recordings in memory. No production data or credentials are required.
