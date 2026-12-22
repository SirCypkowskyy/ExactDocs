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
read, or if the line doesn't fit the scene with half a second of silence at both ends. The recorder
stops with an error when the actions of a scene run into its callout.

A line starts half a second into its scene, or where the scene calls `take.say()`, because what the
line is about shows only then. `just videos` stops if a scene is too short for that.

To see a scene while you work on it, run `pnpm install` and `pnpm studio`. This renders a draft of
part of a video, silent where a line has no audio yet:

```bash
pnpm render setup out/draft.mp4 --frames=495-1319
```

## Record

- Record from the tag of a release, so the videos show what people install.
- A recording is a series of pictures of the page, one for each change. Before each picture the
  recorder reads the text on the page and stops if it finds a token, a home folder, an email
  address outside example.com, or the user or host name of the machine.
- The open list of a native select box is not part of the page, so it can't be recorded. The
  pointer clicks the field and the value changes.
- Scenes 1 and 2 of `setup` need Docker and a free port 3000. They run the README's command with
  the published image. If the machine already has a container `exactdocs` or a volume
  `exactdocs-data`, the recorder stops and leaves both alone.
- `connect-agent` needs port 3000 as well. Its scenes 4 to 10 are a real Claude Code session on the
  account of whoever records, so they run only with `AGENT_FOLDER` set to an empty folder. Name
  it `acme-shop` and let Claude Code trust it beforehand, because its question shows the full path.
  Scene 1 writes the `.mcp.json` there.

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
