# Walkthrough videos

Five short videos show ExactDocs in use (#988). Playwright films the
pages of the running product and saves the text of real terminals, and this
[Remotion](https://www.remotion.dev) project plays them back with the pointer, the voice, the
captions and the sounds. The finished videos are on YouTube. No recording, audio or
video file is committed.

```bash
just videos-record setup    # record what one video shows (all of them without a name)
cd videos && pnpm sounds    # fetch the sound effects and the music, once
just videos setup           # render it and its captions (.srt) into videos/out/
```

| Where | What |
|---|---|
| `scenes.json` | Every scene: spoken line, length in seconds, when the line starts. Also the voice and how it says names. |
| `words.json` | When each word is said, for the captions and the cues |
| `../e2e/videos.ts` | What is recorded |
| `../e2e/film.ts`, `../e2e/terminal.ts` | Film a whole page, frame by frame, and run a real shell |
| `src/<video>.tsx`, `src/<video>-cues.ts` | A video, and when each piece of its film plays and where the pointer goes |
| `src/film.tsx`, `src/camera.ts` | Play a film over the full frame, with the pointer and the captions |
| `src/shell.tsx`, `src/syntax.ts` | Draw a terminal, in the app's own colours for code in the dark theme |
| `../e2e/videos.py` | The server, its data and its stand-in hosts |
| `src/drawing.tsx`, `src/demo.ts` | The two graphics, in `setup` and `add-library`, and the names and commits on them |
| `src/bookends.tsx` | The intro and the outro of all videos |
| `src/mole.ts` | How the mole moves in them |
| `public/`, `out/` | Recordings, voice, sounds and rendered videos, all ignored by git |

## Change a scene

```bash
cd videos && pnpm install && pnpm studio
```

Studio lists the five videos, the intro and the outro. What happens when is in the cues files:
`film.click("menu", at(4, "leaves"))` clicks what the recorder named `menu` when Helen says "leaves"
in scene 4. Without a new recording you can move, shorten or leave out pieces.

- Scene lengths are in `scenes.json`. `pnpm check` fails if a line doesn't fit its scene with half a
  second of silence after it.
- Mark new drawn elements with `data-role`: `object`, `headline`, `text`, `caption` or `lockup`.
  `src/guard.tsx` measures them in every frame. A render stops if one leaves the frame or its panel,
  if a headline or caption touches an object, or if a text is under 30 pixels.
- The logo is `docs/assets/logo/exactdocs-lockup-dark.svg`, cut into parts in `src/lockup.ts`.
  `pnpm check` compares the two. If the logo changes, cut the new file the same way.

`just videos --draft setup` renders 1080p instead of 4K, and `--no-music` leaves out the music. In Studio, `music` is a prop of the whole video.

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
- The recorder reads the text of every page it films and every terminal it saves. It stops at a
  token, address, host name or home folder that isn't on the short list of demo names in
  `../e2e/frame-check.ts`, and at the user and host name of the machine.
- `FILM_QUICK=1` takes only the last picture of each piece, which is enough to check the steps.
- A film (`../e2e/film.ts`) has a picture for every frame in which the page changes. The recorder
  stops the page's animations and moves them on by a frame of the video for each picture, so a slow
  machine doesn't show. The pointer isn't in the pictures. `src/film.tsx` draws it, and its places
  and clicks are written by hand next to the times of the pieces.
- A film leaves a band of 75 pixels under the page for the captions, so they never lie on it. The
  recorder also writes down where the controls and the lines of text are. A render stops if the edge
  of the frame cuts a control while the camera rests.
- A new film of a video replaces the old one. With `--grep <pattern>` only the tests that match run:
  `just videos-record setup --grep films` leaves out the terminal, which needs Docker.
- The open list of a native select box is not part of the page, so it can't be recorded. The
  pointer clicks the field and the value changes.
- Recording needs the network. The server imports the demo repository from GitHub, and the pages
  of GitHub are filmed there, signed out. The run fails if the README has
  another command than the terminal.
- `add-library` shows the import while it runs. The demo repository is small, so the import can be
  over before the picture is taken. The run then fails and says so: start it again.
- Scenes 1 and 2 of `setup` need Docker. The screen shows the README's command, but the shell's
  `docker` is a function that runs the same image under a name of its own, on a free port of
  127.0.0.1. The recorder removes that container and its volume, and the run fails if it can't.
- `connect-agent` needs a free port 3000. It shows a real Claude Code session, on the
  account of whoever records and at the cost of some of its limits. With `RECORD_AGENT=1` the
  session runs during the recording, in a temporary folder with the `.mcp.json` of scene 1, and the
  text it leaves in the terminal is stored in `public/terminals/`. Later runs keep that text, but
  their film has another job ID on the Jobs page than the session.
- The text of the session is never changed. `src/connect-agent-cues.ts` says when its rows appear, by
  their numbers, so check them after a new session: the answer can have another length.
- The session gets none of its owner's settings, memory, plugins or other MCP servers. The video
  leaves out Claude Code's header, which names the plan, and the recording fails if the rest shows the
  account's email address or IDs. `agent-session-whole.json` is not for sharing: it does have the
  header. Claude Code keeps
  a project entry in `~/.claude.json` and a transcript for each session's folder.

## The promotional film

`intro-film` in Studio is a film of 55 seconds without a voice (#1180). It is
[on YouTube](https://www.youtube.com/watch?v=seKV5oIq9Is); the links in the README and on the docs
home page are written by hand, so `pnpm links` leaves them alone. Its files are `src/intro-*.ts*`. `src/intro-time.ts` has a row for each move, and `intro.test.ts` fails if more than
two of them overlap or if nothing moves for 2.5 seconds.

```bash
uv run python e2e/videos.py intro --grep "intro 1"          # the app: rebuild the web UI first
uv run videos/intro-type.py                                 # the outlines of the letters
cd videos && pnpm render intro-film <picture.mp4> --muted
node intro-mix.ts <picture.mp4> <music> <sounds> <folder>   # with sounds, and with music only
```

- Claude Code and Codex are real sessions. `../e2e/agents.ts` keeps every byte a program wrote and
  when, and `../e2e/replay.ts` gives the bytes to xterm.js again and saves the cells of each picture.
  The film draws these cells. It leaves out waits and runs typing faster, and it changes one
  thing: the name of the account's plan on Claude Code's first screen is blank, in the terminal's own
  ground colour. The window shows 23 of the 28 rows that were recorded, and scrolls.
- A session costs some of the limits of the account that records it. Record one with
  `AGENT_FOLDER=<folder> RECORD_AGENT=claude` (or `codex`) and `--grep "session of claude"`, then make
  the pictures of both with `--grep "pictures of both"`.
- `replay.ts` blanks the name of the plan, and stops if it is on the screen a second time. The files in
  `AGENT_FOLDER` do have it, so don't share them.
- The letters are curves. A browser puts text on whole or quarter pixels, so it trembles when it
  moves slowly.
- `src/intro-sounds.ts` has the time and the level of every sound.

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
- The letters of the promotional film are
  [Schibsted Grotesk](https://github.com/schibsted/schibsted-grotesk), the app's own typeface,
  copyright 2023 The Schibsted-Grotesk Project Authors, under the
  [SIL Open Font License 1.1](https://openfontlicense.org). It comes from the package
  `@fontsource-variable/schibsted-grotesk`.
- The promotional film's music is "[Night Owl](https://freemusicarchive.org/music/Broke_For_Free/Directionless_EP/Broke_For_Free_-_Directionless_EP_-_01_Night_Owl/)"
  by Broke For Free, shortened, under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). Give
  this credit wherever the film is published.
- Remotion is free for individuals and for companies of up to three people. Larger companies need a
  [paid licence](https://www.remotion.dev/docs/license/pricing) to render the videos.
- Nothing here ends up in the wheel or the Docker image.
