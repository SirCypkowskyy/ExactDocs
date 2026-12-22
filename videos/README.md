# Walkthrough videos

Five short videos show ExactDocs in use (#988). Playwright takes terminals and parts of the UI from
the running product, and this [Remotion](https://www.remotion.dev) project puts them together with
the headlines, the voice and the sounds. The finished videos are on YouTube. No recording, audio or
video file is committed.

```bash
just videos-record setup    # record what one video shows (all of them without a name)
cd videos && pnpm sounds    # fetch the sound effects and the music, once
just videos setup           # render it and its captions (.srt) into videos/out/
```

| Where | What |
|---|---|
| `scenes.json` | Every scene: spoken line, length in seconds, when the line starts. Also the voice and how it says names. |
| `words.json` | When each word is said, for the captions and the light |
| `../e2e/videos.ts`, `../e2e/capture.ts` | What is recorded, and how |
| `../e2e/film.ts` | Films a whole page, frame by frame |
| `src/film.tsx`, `src/camera.ts` | Play a film over the full frame, with the camera and the pointer |
| `src/add-library-take.tsx`, `src/add-library-cues.ts` | A sample of that, and its times and places: scenes 2 to 5 of `add-library` in one take |
| `../e2e/videos.py` | The server, its data and its stand-in hosts |
| `src/setup.tsx`, `src/add-library.tsx`, `src/connect-agent.tsx` | The scenes of a video |
| `src/drawing.tsx`, `src/demo.ts` | Drawn data: plates, discs and tables, and the names and commits on them |
| `src/syntax.ts` | The colours of commands, the app's own for code in the dark theme |
| `src/bookends.tsx` | The intro and the outro of all videos |
| `src/mole.ts` | How the mole moves in them |
| `public/`, `out/` | Recordings, voice, sounds and rendered videos, all ignored by git |

`setup` and `add-library` are finished, and so are scenes 1 and 8 of `connect-agent`. The other
scenes still have only the full-page recordings of the first version (`public/recordings/`), and
`callout` and `action` in `scenes.json` belong to those.

## Change a scene

```bash
cd videos && pnpm install && pnpm studio
```

Studio lists the whole video, the intro, the outro and every scene. A scene in the video opens on
its own with a double click. Headlines, and the place and time of what comes into a shot, can be
edited there. The light and the typing follow the recording and the words, so they are code.

- Scene lengths are in `scenes.json`. `pnpm check` fails if a line doesn't fit its scene with half a
  second of silence after it.
- `said("setup-4", "terminal")` is the frame in which that word starts. Use it for whatever has to
  happen on a word.
- Mark new elements with `data-role`: `object`, `headline`, `text`, `caption` or `lockup`.
  `src/guard.tsx` measures them in every frame. A render stops if one leaves the frame or its panel,
  if a headline or caption touches an object, or if a text is under 30 pixels.
- The logo is `docs/assets/logo/exactdocs-lockup-dark.svg`, cut into parts in `src/lockup.ts`.
  `pnpm check` compares the two. If the logo changes, cut the new file the same way.

`just videos --draft setup` renders 1080p instead of 4K, `--no-music` leaves out the music, and
`just videos setup-1` renders one scene. In Studio, `music` is a prop of the whole video.

## The demo repository

Acme Payments is a fictional SDK. Its documentation is in a public repository,
[SirCypkowskyy/acme-payments](https://github.com/SirCypkowskyy/acme-payments), so that anyone can
import what the videos import. ExactDocs gives it the library ID `/sircypkowskyy/acme-payments`.

The repository is built from the fixture the tests use. `payments_fixture` in `../e2e/videos.py`
replaces the files that are there to test the importer with the pages in `../e2e/demo-repository/`.
This writes it to a new folder, with the same commits as on GitHub:

```bash
uv run python e2e/videos.py --demo-repository <folder>
```

**Its commits must not change.** The videos and the recorded agent session show them: `v1.4.0` is
4d22cd3, `v1.3.0` is 4c950dc and `next` is ddf57d9. The command fails if the fixture no longer gives
these three. In that case leave the repository on GitHub as it is.

Acme Store isn't on GitHub. A stand-in host serves it during the recording.

## Record

- Record from the tag of a release, so the videos show what people install.
- A part of the UI is a picture at three times its size, in the dark theme, with the places of what
  is in it. A terminal is stored as text and drawn by `src/terminal.tsx`. With each of them the
  recorder reads the text on the page, and it stops at a token, address, host name or home folder
  that isn't on the short list of demo names in `../e2e/frame-check.ts`, and at the user and host
  name of the machine.
- A film (`../e2e/film.ts`) has a picture for every frame in which the page changes. The recorder
  stops the page's animations and moves them on by a frame of the video for each picture, so a slow
  machine doesn't show. The pointer isn't in the pictures. `src/film.tsx` draws it, and its places
  and clicks are written by hand next to the times of the pieces.
- A film leaves a band of 75 pixels under the page for the captions, so they never lie on it. The
  recorder also writes down where the controls and the lines of text are. A render stops if the edge
  of the frame cuts a control while the camera rests.
- `just videos-record` deletes the old recordings of a video first, so a skipped scene is missing
  afterwards. With `--grep <pattern>` it records only the tests that match and keeps the rest.
- The open list of a native select box is not part of the page, so it can't be recorded. The
  pointer clicks the field and the value changes.
- Recording needs the network. The server imports the demo repository from GitHub, and the GitHub
  pages in `setup` and `add-library` are recorded there, signed out. The run fails if the README has
  another command than the terminal.
- `add-library` shows the import while it runs. The demo repository is small, so the import can be
  over before the picture is taken. The run then fails and says so: start it again.
- Scenes 1 and 2 of `setup` need Docker. The screen shows the README's command, but the shell's
  `docker` is a function that runs the same image under a name of its own, on a free port of
  127.0.0.1. The recorder removes that container and its volume, and the run fails if it can't.
- `connect-agent` needs a free port 3000. Its scenes 4 to 10 show a real Claude Code session, on the
  account of whoever records and at the cost of some of its limits. With `RECORD_AGENT=1` the
  session runs first, in a temporary folder with the `.mcp.json` of scene 1, and everything it
  writes to the terminal is stored with its times in `public/recordings/agent-session.json`. The
  scenes then replay that file, and later runs do so without a new session.
- The replay cuts and stretches the waiting time to fit the scenes. The text is never changed, and
  scene 8 checks that the answer has the files, tags and commits the callouts talk about.
- The session gets none of its owner's settings, memory, plugins or other MCP servers. The frames
  leave out Claude Code's header, which names the plan, and a session that shows the account's email
  address or IDs isn't kept. The file is not for sharing: it does have the header. Claude Code keeps
  a project entry in `~/.claude.json` and a transcript for each session's folder.

## Voice

The voice is AI-generated with ElevenLabs. `just videos` needs its files, so make them once, and
again after changing a line:

```bash
ELEVENLABS_API_KEY=... pnpm voice
```

It sends only the lines whose text or voice settings changed, and lists the files that are too long
for their scene. Then run `pnpm words`. It finds the time of each word with Whisper on your machine
and writes `words.json`.

`just videos` raises the finished mix by 6.5 dB, limits the peaks, and stops if the result clips.
This step needs `ffmpeg`.

## Sounds

`pnpm sounds` downloads these files from their source and checks their hashes. All three are
[CC0](https://creativecommons.org/publicdomain/zero/1.0/).

| Used for | Work | Author |
|---|---|---|
| Keys and Enter | [Keyboard Soundpack #1](https://opengameart.org/content/keyboard-soundpack-1-typing-and-single-keystrokes) | Unicae Games |
| Clicks, the lamp, an object that arrives | [51 UI sound effects](https://opengameart.org/content/51-ui-sound-effects-buttons-switches-and-clicks) | Kenney |
| Music | [First Light Particles](https://opengameart.org/node/182244) | Yoiyami |

The effects peak 15 dB under the voice, and 20 dB while she speaks. The music is 22 dB under the
voice, and 27 dB while she speaks. It comes in with the light of the intro and ends with the lamp in
the outro. The piece is longer than any of the videos, so it never starts again.

## Publish

1. Upload `out/<number>-<video>.mp4` to YouTube with the `.srt` of the same name as its English captions. Say in the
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
