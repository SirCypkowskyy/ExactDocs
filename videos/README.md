# Walkthrough videos

Five short videos show ExactDocs in use (#988). Playwright records the scenes from the running
product, and this [Remotion](https://www.remotion.dev) project adds the zoom, the pointer, the
callouts and the voice. The finished videos are on YouTube. No recording, audio or video file is
committed.

```bash
just videos-record setup    # record the scenes of one video (all of them without a name)
just videos setup           # render it and its captions (.srt) into videos/out/
```

| Where | What |
|---|---|
| `scenes.json` | Every scene: callout, spoken line, length in seconds. Also the voice and how it says names. |
| `../e2e/videos.ts` | What happens on screen in each scene |
| `../e2e/videos.py` | The server, its fictional data and its stand-in hosts |
| `public/recordings/`, `public/voice/`, `out/` | The recorded scenes, the spoken lines and the rendered videos, all ignored by git |
| `src/` | The timeline |

## Change a scene

Edit `scenes.json` and run `pnpm check`. It fails if a callout is up for less time than it takes to
read, or if the line doesn't fit the scene with half a second of silence at both ends. `action` is
how long the actions of a scene take, and the callout has to fit after them. The recorder measures it
and says what to write there when it changed.

A line starts half a second into its scene, or where the scene calls `take.say()`, because what the
line is about shows only then. `just videos` stops if a scene is too short for that.

To see a scene while you work on it, run `pnpm install` and `pnpm studio`. This renders a draft of
part of a video, silent where a line has no audio yet:

```bash
pnpm render setup out/draft.mp4 --frames=495-1319
```

## Record

- Record from the tag of a release, so the videos show what people install.
- A recording is a series of pictures of the page, one for each change. With each picture the
  recorder reads the text on the page, and it stops at a token, address, host name or home folder
  that isn't on the short list of demo names in `../e2e/frame-check.ts`, and at the user and host
  name of the machine.
- `just videos-record` deletes the old recordings of a video first, so a skipped scene is missing
  afterwards. With `--grep <pattern>` it records only the tests that match and keeps the rest.
- The open list of a native select box is not part of the page, so it can't be recorded. The
  pointer clicks the field and the value changes.
- Scenes 1 and 2 of `setup` need Docker. The screen shows the README's command, but the shell's
  `docker` is a function that runs the same image under a name of its own, on a free port of
  127.0.0.1. The recorder removes that container and its volume, and the run fails if it can't.
- `connect-agent` needs a free port 3000. Its scenes 4 to 10 are a real Claude Code session on the
  account of whoever records and use some of its limits, so they run only with `RECORD_AGENT=1`.
  The session runs in a temporary folder with the `.mcp.json` of scene 1, and the folder is deleted
  after the run. Claude Code keeps an entry for it in its own settings.

## Voice

The voice is AI-generated with ElevenLabs. `just videos` needs its files, so make them once, and
again after changing a line:

```bash
ELEVENLABS_API_KEY=... pnpm voice
```

It sends only the lines whose text or voice settings changed, and lists the files that are too long
for their scene. `just videos` raises all of them by the same 9 dB, limits the peaks, and stops if
the result clips. This step needs `ffmpeg`.

## Publish

1. Upload `out/<video>.mp4` to YouTube with `out/<video>.srt` as its English captions. Say in the
   description that the voice is AI-generated.
2. Put the video's ID in `youtube` in `scenes.json`.
3. Run `pnpm links`. It adds the player to the video's page in the docs, and a still image with a
   link to the README. `pnpm check` fails if this step was forgotten.

A video without an ID isn't shown anywhere.

## Licences

- The Apache-2.0 licence of this repository doesn't cover the voice files or the voice track in the
  videos. They may be used only as [ElevenLabs' terms](https://elevenlabs.io/terms-of-use) allow.
  To get files under your own licence, change the voice in `scenes.json` and generate them with your
  own account.
- Remotion is free for individuals and for companies of up to three people. Larger companies need a
  [paid licence](https://www.remotion.dev/docs/license/pricing) to render the videos.
- Nothing here ends up in the wheel or the Docker image.
