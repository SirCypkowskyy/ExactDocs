// Video 2. Each scene is a composition of its own, and `AddLibrary` puts them together.
import { AbsoluteFill, Easing, Interactive, interpolate, useCurrentFrame } from "remotion";
import { MONO, partOf, useComponents } from "./assets.ts";
import { Intro, Outro } from "./bookends.tsx";
import { FOLDERS, PAYMENTS, REPOSITORY, RULES } from "./demo.ts";
import { Drawing, Label, Plate, Rule } from "./drawing.tsx";
import { Guard } from "./guard.tsx";
import type { Stop } from "./light.tsx";
import { SeriesLine, STATIONS } from "./line.tsx";
import { Corner, Lamp } from "./logo.tsx";
import { OFF } from "./mole.ts";
import { BAR, Browser, Enter, Headline, LitPiece, Pointer } from "./parts.tsx";
import { frames, INTRO, length, OUTRO, said, sceneStart, spokenAt, videoOf } from "./scenes.ts";
import { Music, Sound, type SoundName, Voice } from "./sound.tsx";

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const move = { ...clamp, easing: Easing.bezier(0.77, 0, 0.175, 1) };
const enter = { ...clamp, easing: Easing.bezier(0.23, 1, 0.32, 1) };
const scene = { layout: "absolute-fill", schema: {} } as const;
const YELLOW = "#f5c542";

/** The entrance of something drawn: it rises into its place at frame `at`. */
function rising(frame: number, at: number) {
  const up = interpolate(frame, [at, at + 32], [0, 1], enter);
  return { opacity: up, transform: `translate(0 ${20 * (1 - up)})` };
}

const CHOICES = { x: 120, y: 448, width: 1680, height: 360, row: 180 };

/** Two repositories to choose from: one's own, and one it depends on. */
function ChooseScene() {
  const frame = useCurrentFrame();
  const own = said("add-library-1", "own");
  const depend = said("add-library-1", "depend");
  const chosen = said("add-library-1", "on") + 8;
  const { x, y, width, row } = CHOICES;
  return (
    <Guard>
      <SeriesLine station={1} at={-200} out={0} lamp={STATIONS[1]} />
      <Lamp {...STATIONS[1]} opacity={interpolate(frame, [0, 14], [1, 0], clamp)} />
      <Headline name="Headline, line 1" x={120} y={170} size={100} at={16}>
        A library is a git repository
      </Headline>
      <Headline name="Headline, line 2" x={120} y={284} size={100} at={20}>
        you choose.
      </Headline>
      <Drawing title="Two git repositories">
        <g {...rising(frame, 14)}>
          <Plate {...CHOICES}>
            <Rule x={x + 2} y={y + row} width={width - 4} />
            {[
              { name: "acme-shop", what: "your own project", at: own - 22 },
              { name: REPOSITORY.split("/")[1], what: "one you depend on", at: depend - 22 },
            ].map(({ name, what, at }, i) => (
              <g key={name}>
                <circle
                  cx={x + 76}
                  cy={y + (i + 0.5) * row}
                  r={18}
                  fill="none"
                  stroke="#8a8a93"
                  strokeWidth={5}
                />
                <Label x={x + 140} y={y + (i + 0.5) * row + 18} size={52}>
                  {name}
                </Label>
                <Label
                  x={x + width - 60}
                  y={y + (i + 0.5) * row + 16}
                  size={46}
                  words
                  weight={400}
                  anchor="end"
                  color="#c9c9cf"
                  opacity={interpolate(frame, [at, at + 24], [0, 1], enter)}
                >
                  {what}
                </Label>
              </g>
            ))}
            <circle
              cx={x + 76}
              cy={y + 1.5 * row}
              r={13 * interpolate(frame, [chosen, chosen + 14], [0, 1], enter)}
              fill={YELLOW}
            />
          </Plate>
        </g>
      </Drawing>
      <Corner />
      <Sound name="arrive" at={14} line="add-library-1" />
      <Sound name="tick" at={chosen} line="add-library-1" softer={2} />
      <Voice line="add-library-1" />
    </Guard>
  );
}
export const Choose = Interactive.create({ ...scene, Component: ChooseScene, componentName: "Choose" });

const FRONT = { x: 120, y: 330, width: 1680, height: 62 + 446 };

/** The green Code button on GitHub, and the address behind it. */
function CopyScene() {
  const frame = useCurrentFrame();
  const pages = useComponents("demo-repository");
  if (!pages) return null;
  const { front, code, copied } = pages;
  const open = said("add-library-2", "Code") + 4;
  const copy = said("add-library-2", "button") + 58;
  const view = { left: 0, top: 0, scale: FRONT.width / front.width };
  const on = (part: string, along = 0.5) => {
    const box = partOf(code, part, FRONT.x, FRONT.y + BAR, view.scale);
    return { x: box.x + box.width * along, y: box.y + box.height * 0.55 };
  };
  return (
    <Guard>
      <Headline name="Headline" x={120} y={158} size={96} at={0}>
        Copy the repository's address.
      </Headline>
      <Enter name="GitHub" at={4}>
        <Browser
          box={FRONT}
          address={`github.com/${REPOSITORY}`}
          page={frame < open + 2 ? front : frame < copy + 4 ? code : copied}
          view={view}
        />
      </Enter>
      <Pointer
        path={[
          { ...on("code"), at: open },
          { ...on("copy", 0.4), at: copy },
        ]}
        line="add-library-2"
      />
      <Corner />
      <Sound name="arrive" at={6} line="add-library-2" />
      <Voice line="add-library-2" />
    </Guard>
  );
}
export const Copy = Interactive.create({ ...scene, Component: CopyScene, componentName: "Copy" });

const FORM = { x: 120, y: 316, width: 1680, height: 576 };
const FORM_SCALE = 2.1;
/** Between the parts of the form: address, private, and what comes under it. */
const FORM_CUTS = [102, 148, 256];
/** Where the Check button is, in the form. */
const BUTTON = { x: 4, y: 190 };

/** The address is pasted and checked, and then the way into a private repository. */
function CheckScene() {
  const frame = useCurrentFrame();
  const form = useComponents("add-library");
  if (!form) return null;
  const paste = 62;
  const check = said("add-library-3", "find") - 4;
  const found = said("add-library-3", "here");
  const tick = said("add-library-3", "works");
  const token = said("add-library-3", "access");
  const picture =
    frame < paste
      ? form["address-empty"]
      : frame < found
        ? form["address-pasted"]
        : frame < tick + 2
          ? form["address-found"]
          : form["address-private"];
  const place = { x: FORM.x + 40, y: FORM.y + 34, scale: FORM_SCALE };
  const part = (from: number, to: number) => ({
    x: place.x,
    y: place.y + from * FORM_SCALE,
    width: picture.width * FORM_SCALE,
    height: (to - from) * FORM_SCALE,
  });
  const at = (x: number, y: number) => ({ x: place.x + x * FORM_SCALE, y: place.y + y * FORM_SCALE });
  const button = form.check;
  const shown = interpolate(frame, [found - 4, found + 8], [1, 0], clamp);
  return (
    <Guard>
      <Headline name="Headline" x={120} y={164} size={96} at={0}>
        ExactDocs checks the address.
      </Headline>
      <Enter name="Address" at={4}>
        <LitPiece
          component={picture}
          {...place}
          panel={FORM}
          cuts={FORM_CUTS}
          stops={[
            { ...part(0, 102), at: 6 },
            { ...part(148, 189), at: found + 6 },
            { ...part(102, 148), at: tick - 4 },
            { ...part(148, 256), at: token },
          ]}
        />
        {frame < found + 8 && (
          <div style={{ position: "absolute", inset: 0, opacity: shown }}>
            <LitPiece
              component={button}
              x={at(BUTTON.x, 0).x}
              y={at(0, BUTTON.y).y}
              scale={FORM_SCALE}
              round={6 * FORM_SCALE}
              stops={[{ x: 0, y: 0, width: 1920, height: 1080, at: 0 }]}
            />
          </div>
        )}
      </Enter>
      <Pointer
        path={[
          { ...at(210, 52), at: 40 },
          { ...at(BUTTON.x + 90, BUTTON.y + 20), at: check },
          { ...at(13, 130), at: tick },
        ]}
        line="add-library-3"
      />
      <Corner />
      <Sound name="arrive" at={6} line="add-library-3" />
      <Sound name="key-2" at={paste} line="add-library-3" />
      <Sound name="tick" at={found} line="add-library-3" softer={2} />
      <Voice line="add-library-3" />
    </Guard>
  );
}
export const Check = Interactive.create({ ...scene, Component: CheckScene, componentName: "Check" });

const TAGS = { x: 120, y: 296, width: 1680, height: 62 + 560 };
const PICKER = { x: 120, y: 420, width: 1680, height: 340 };

/** The tags on GitHub, and the same tag in the form. */
function VersionScene() {
  const frame = useCurrentFrame();
  const pages = useComponents("demo-repository");
  const form = useComponents("add-library");
  if (!pages || !form) return null;
  const view = { left: 0, top: 0, scale: TAGS.width / pages.tags.width };
  const row = partOf(pages.tags, "v1.4.0", TAGS.x, TAGS.y + BAR, view.scale);
  const leave = said("add-library-4", "runs") + 34;
  const choose = leave + 66;
  const scale = 2.66;
  const picture = frame < choose + 4 ? form["version-main"] : form["version-v1.4.0"];
  const place = { x: PICKER.x + 48, y: PICKER.y + 42, scale };
  const select = partOf(form["version-v1.4.0"], "version", place.x, place.y, scale);
  const mark = interpolate(frame, [said("add-library-4", "version") - 30, said("add-library-4", "version") + 12], [0, 1], move);
  return (
    <Guard>
      <Headline name="Headline" x={120} y={158} size={94} at={0}>
        Choose a branch, a tag or a commit.
      </Headline>
      {frame < leave + 14 && (
        <Enter name="Tags on GitHub" at={4} out={leave}>
          <Browser box={TAGS} address={`github.com/${REPOSITORY}/tags`} page={pages.tags} view={view} />
          <div
            style={{
              position: "absolute",
              left: row.x + 2,
              top: row.y + 2,
              width: 8,
              height: row.height * mark,
              background: YELLOW,
            }}
          />
        </Enter>
      )}
      {frame >= leave + 6 && (
        <Enter name="Version" at={leave + 6}>
          <LitPiece
            component={picture}
            {...place}
            panel={PICKER}
            stops={[{ ...PICKER, at: leave + 6 }]}
          />
        </Enter>
      )}
      <Pointer path={[{ x: select.x + 260, y: select.y + 60, at: choose }]} line="add-library-4" />
      <Corner />
      <Sound name="arrive" at={6} line="add-library-4" />
      <Sound name="arrive" at={leave + 8} line="add-library-4" />
      <Voice line="add-library-4" />
    </Guard>
  );
}
export const Version = Interactive.create({ ...scene, Component: VersionScene, componentName: "Version" });

const FILE = { x: 120, y: 350, width: 1680, height: 62 + 380 };
const PATHS = { x: 120, y: 300, width: 1680, height: 610 };

/** The repository's context7.json, and the fields of the form it fills in. */
function PathsScene() {
  const frame = useCurrentFrame();
  const pages = useComponents("demo-repository");
  const form = useComponents("add-library");
  if (!pages || !form) return null;
  const file = pages.context7;
  const view = { left: 0, top: -8, scale: FILE.width / file.width };
  const paths = partOf(file, "paths", FILE.x, FILE.y + BAR + 8 * view.scale, view.scale);
  const mark = said("add-library-5", "this");
  const leave = said("add-library-5", "It") - 26;
  const filled = leave + 44;
  const scale = 2.08;
  return (
    <Guard>
      <Headline name="Headline" x={120} y={158} size={96} at={0}>
        context7.json fills in the paths.
      </Headline>
      {frame < leave + 14 && (
        <Enter name="File on GitHub" at={4} out={leave}>
          <Browser box={FILE} address={`github.com/${REPOSITORY}/blob/v1.4.0/context7.json`} page={file} view={view} />
          <div
            style={{
              position: "absolute",
              left: paths.x,
              top: paths.y + paths.height + 5,
              width: paths.width * interpolate(frame, [mark - 20, mark + 40], [0, 1], move),
              height: 5,
              background: YELLOW,
            }}
          />
        </Enter>
      )}
      {frame >= leave + 6 && (
        <Enter name="Paths" at={leave + 6}>
          <LitPiece
            component={form[frame < filled ? "paths-empty" : "paths-filled"]}
            x={PATHS.x + 48}
            y={PATHS.y + 26}
            scale={scale}
            panel={PATHS}
            stops={[{ ...PATHS, at: leave + 6 }]}
          />
        </Enter>
      )}
      <Corner />
      <Sound name="arrive" at={6} line="add-library-5" />
      <Sound name="arrive" at={leave + 8} line="add-library-5" />
      <Sound name="tick" at={filled} line="add-library-5" />
      <Voice line="add-library-5" />
    </Guard>
  );
}
export const Paths = Interactive.create({ ...scene, Component: PathsScene, componentName: "Paths" });

const CARD = { x: 120, y: 306, width: 1680, height: 366 };
const NOTES = { x: 120, y: 712, width: 1680, height: 200, row: 100 };

/** What else comes with the file: the title, the description, and the rules themselves. */
function RulesScene() {
  const frame = useCurrentFrame();
  const form = useComponents("add-library");
  if (!form) return null;
  const card = form.context7;
  const scale = 2.34;
  const line = (from: number, to: number) => ({
    ...CARD,
    y: CARD.y + 14 + from * scale,
    height: (to - from) * scale,
  });
  const notes = said("add-library-6", "notes");
  return (
    <Guard>
      <Headline name="Headline" x={120} y={158} size={96} at={0}>
        The title and rules come along too.
      </Headline>
      <Enter name="context7.json" at={4}>
        <LitPiece
          component={card}
          x={CARD.x + 10}
          y={CARD.y + 14}
          scale={scale}
          panel={CARD}
          cuts={[32, 82, 107]}
          stops={[
            { ...line(0, 82), at: 6 },
            { ...line(107, 139), at: said("add-library-6", "short") },
          ]}
        />
      </Enter>
      <Drawing title="The rules of Acme Payments">
        <g {...rising(frame, notes - 14)}>
          <Plate {...NOTES}>
            {RULES.map((rule, i) => (
              <g key={rule}>
                {i > 0 && <Rule x={NOTES.x + 2} y={NOTES.y + i * NOTES.row} width={NOTES.width - 4} />}
                <Label x={NOTES.x + 40} y={NOTES.y + i * NOTES.row + 64} size={42} words weight={400}>
                  {rule}
                </Label>
              </g>
            ))}
          </Plate>
        </g>
      </Drawing>
      <Corner />
      <Sound name="arrive" at={6} line="add-library-6" />
      <Sound name="arrive" at={notes - 10} line="add-library-6" />
      <Voice line="add-library-6" />
    </Guard>
  );
}
export const Rules = Interactive.create({ ...scene, Component: RulesScene, componentName: "Rules" });

const LEAVE_OUT = { x: 120, y: 320, width: 800, height: 420 };
const TREE = { x: 1000, y: 320, width: 800, height: 580, row: 97 };

/** A folder is left out, and its files with it. */
function LeaveOutScene() {
  const frame = useCurrentFrame();
  const form = useComponents("add-library");
  if (!form) return null;
  const old = said("add-library-7", "Old");
  const typed = [0, 1, 2].map((i) => said("add-library-7", "keeps") + 14 * i);
  const gone = said("add-library-7", "folder") - 2;
  const without = interpolate(frame, [gone, gone + 22], [0, 1], enter);
  const all = FOLDERS.reduce((sum, { files }) => sum + files, 0);
  const [legacy] = FOLDERS.filter(({ folder }) => folder.includes("legacy"));
  const count = frame < gone + 6 ? all : all - legacy.files;
  const lit = interpolate(frame, [old - 10, old + 18], [0, 1], clamp);
  return (
    <Guard>
      <Headline name="Headline" x={120} y={158} size={96} at={0}>
        Leave old pages out.
      </Headline>
      <Enter name="Leave out" at={4}>
        <LitPiece
          component={form[`leave-${typed.filter((at) => at <= frame).length}`]}
          x={LEAVE_OUT.x + 34}
          y={LEAVE_OUT.y + 62}
          scale={2.18}
          panel={LEAVE_OUT}
          stops={[
            { ...TREE, at: 6 },
            { ...LEAVE_OUT, at: typed[0] - 6 },
          ]}
        />
      </Enter>
      <Drawing title="The folders of version 1.4.0 and their files">
        <g {...rising(frame, 8)}>
          <Plate {...TREE}>
            <Label x={TREE.x + 40} y={TREE.y + 63} size={40} words weight={400} color="#c9c9cf">
              {`${count} files match`}
            </Label>
            {FOLDERS.map(({ folder, files }, i) => {
              const here = folder === legacy.folder;
              const y = TREE.y + (i + 1) * TREE.row;
              const dim = here ? 1 - 0.66 * without : 1 - 0.35 * lit;
              return (
                <g key={folder}>
                  <Rule x={TREE.x + 2} y={y - 2} width={TREE.width - 4} />
                  <Label x={TREE.x + 40} y={y + 61} size={42} opacity={dim}>
                    {folder}
                  </Label>
                  <Label x={TREE.x + TREE.width - 40} y={y + 61} size={42} anchor="end" opacity={dim}>
                    {String(files)}
                  </Label>
                  {here && (
                    <path
                      d={`M${TREE.x + 36} ${y + 47}h${folder.length * 25.2 + 8}`}
                      pathLength={1}
                      stroke="#c9c9cf"
                      strokeWidth={4}
                      strokeDasharray="1 1"
                      strokeDashoffset={1 - without}
                      opacity={without > 0 ? 1 : 0}
                    />
                  )}
                </g>
              );
            })}
          </Plate>
        </g>
      </Drawing>
      <Corner />
      <Sound name="arrive" at={6} line="add-library-7" />
      {typed.map((at, i) => (
        <Sound key={at} name={`key-${i * 3 + 1}` as SoundName} at={at} line="add-library-7" softer={i} />
      ))}
      <Sound name="tick" at={gone} line="add-library-7" softer={2} />
      <Voice line="add-library-7" />
    </Guard>
  );
}
export const LeaveOut = Interactive.create({ ...scene, Component: LeaveOutScene, componentName: "LeaveOut" });

const IMPORT = { x: 120, y: 296, width: 1680, height: 392 };
const JOB = { x: 120, y: 708, width: 1680, height: 230 };

/** The import with its progress, and the same import on the Jobs page. */
function ImportScene() {
  const frame = useCurrentFrame();
  const form = useComponents("add-library");
  if (!form) return null;
  const running = said("add-library-8", "small");
  const done = said("add-library-8", "seconds") + 6;
  const back = said("add-library-8", "back");
  const jobs = said("add-library-8", "Jobs");
  const state = frame < running ? "import-queued" : frame < done ? "import-running" : "imported";
  const stops: Stop[] = [
    { ...IMPORT, at: 6 },
    { ...JOB, at: jobs - 2 },
  ];
  return (
    <Guard>
      <Headline name="Headline" x={120} y={158} size={94} at={0}>
        The import runs in the background.
      </Headline>
      {/* In the middle of the picture until the job needs the room below it. */}
      <AbsoluteFill style={{ translate: `0 ${interpolate(frame, [back - 24, back + 6], [100, 0], move)}px` }}>
        <Enter name="Import" at={4}>
          <LitPiece component={form[state]} x={IMPORT.x + 48} y={IMPORT.y + 26} scale={2.5} panel={IMPORT} stops={stops} />
        </Enter>
      </AbsoluteFill>
      {frame >= back && (
        <Enter name="Job" at={back}>
          <LitPiece component={form.job} x={JOB.x + 40} y={JOB.y + 8} scale={2.28} panel={JOB} stops={stops} />
        </Enter>
      )}
      <Corner />
      <Sound name="arrive" at={6} line="add-library-8" />
      <Sound name="tick" at={done} line="add-library-8" />
      <Sound name="arrive" at={back + 2} line="add-library-8" />
      <Voice line="add-library-8" />
    </Guard>
  );
}
export const Import = Interactive.create({ ...scene, Component: ImportScene, componentName: "Import" });

const OLDER = { x: 120, y: 316, width: 1680, height: 594 };

function OlderScene() {
  const frame = useCurrentFrame();
  const form = useComponents("add-library");
  if (!form) return null;
  const component = form["add-version"];
  const place = { x: OLDER.x + 54, y: OLDER.y + 52, scale: 2.62 };
  const add = partOf(component, "add", place.x, place.y, place.scale);
  const band = (from: number, to: number) => ({
    ...OLDER,
    y: place.y + from * place.scale,
    height: (to - from) * place.scale,
  });
  const click = said("add-library-9", "ones") + 40;
  return (
    <Guard>
      <Headline name="Headline" x={120} y={164} size={96} at={0}>
        Add an older version next to it.
      </Headline>
      <Enter name="Add a version" at={4}>
        <LitPiece
          component={component}
          {...place}
          panel={OLDER}
          cuts={[98, 138]}
          stops={[
            { ...band(0, 98), at: 6 },
            { ...band(98, 138), at: said("add-library-9", "docs") + 10 },
            { ...band(138, 184), at: click - 14 },
          ]}
        />
      </Enter>
      <Pointer path={[{ x: add.x + add.width * 0.6, y: add.y + add.height * 0.6, at: click }]} line="add-library-9" />
      <Corner />
      <Sound name="arrive" at={6} line="add-library-9" />
      <Voice line="add-library-9" />
    </Guard>
  );
}
export const Older = Interactive.create({ ...scene, Component: OlderScene, componentName: "Older" });

const VERSIONS = { x: 120, y: 310, scale: 1680 / 638 };
const ASK = { x: 120, y: 730, width: 1680, height: 160 };

/** The two versions, and how an agent names one of them, or none. */
function BothScene() {
  const frame = useCurrentFrame();
  const form = useComponents("add-library");
  if (!form) return null;
  const table = form["versions-two"];
  const { scale } = VERSIONS;
  const row = (part: string) => ({
    ...partOf(table, part, VERSIONS.x, VERSIONS.y, scale),
    width: table.width * scale,
  });
  const older = row("older");
  const newer = row("newer");
  const ask = said("add-library-10", "ask");
  const none = said("add-library-10", "say");
  const version = interpolate(frame, [none, none + 18], [1, 0], clamp);
  return (
    <Guard>
      <Headline name="Headline" x={120} y={158} size={96} at={0}>
        Both versions are ready.
      </Headline>
      <Enter name="Versions" at={4}>
        <LitPiece
          component={table}
          x={VERSIONS.x}
          y={VERSIONS.y}
          scale={scale}
          round={8 * scale}
          cuts={[40, 88]}
          stops={[
            { x: older.x, y: older.y, width: older.width, height: older.height + newer.height, at: 6 },
            { ...older, at: ask + 40 },
            { ...newer, at: said("add-library-10", "default") },
          ]}
        />
      </Enter>
      <Drawing title="What an agent asks for">
        <g {...rising(frame, ask - 20)}>
          <Plate {...ASK}>
            <Label x={ASK.x + 40} y={ASK.y + 97} size={40} words weight={400} color="#a6a6ae">
              agent asks for
            </Label>
            <Label x={ASK.x + 380} y={ASK.y + 97} size={48}>
              {PAYMENTS}
            </Label>
            <Label x={ASK.x + 380 + PAYMENTS.length * 28.8} y={ASK.y + 97} size={48} opacity={version}>
              /v1.3.0
            </Label>
          </Plate>
        </g>
      </Drawing>
      <Corner />
      <Sound name="arrive" at={6} line="add-library-10" />
      <Sound name="arrive" at={ask - 16} line="add-library-10" />
      <Voice line="add-library-10" />
    </Guard>
  );
}
export const Both = Interactive.create({ ...scene, Component: BothScene, componentName: "Both" });

const GIT = { x: 120, y: 420, width: 760, height: 442, head: 100, row: 114 };
const COPY = { x: 1060, y: 420, width: 740, height: 442 };
const TRACK = GIT.x + GIT.width - 64;
const rowOf = (i: number) => GIT.y + GIT.head + (i + 0.5) * GIT.row;
export const PINNED = { x: COPY.x, y: rowOf(1) };

/** The tag moves to another commit in the repository. The imported version stays where it is. */
function PinnedScene() {
  const frame = useCurrentFrame();
  const moves = said("add-library-11", "moves");
  const moved = interpolate(frame, [moves, moves + 52], [0, 1], move);
  const stays = said("add-library-11", "stays");
  const tag = rowOf(1) - moved * GIT.row;
  return (
    <Guard>
      <Headline name="Headline" x={120} y={190} size={96} at={0}>
        Each version stays on its commit.
      </Headline>
      <Drawing title="A tag moves in the repository, and the library keeps its commit">
        <g {...rising(frame, 6)}>
          <Plate {...GIT}>
            <Label x={GIT.x + 40} y={GIT.y + 64} size={40} words weight={400} color="#c9c9cf">
              git repository
            </Label>
            <path d={`M${TRACK} ${rowOf(0)}V${rowOf(2)}`} stroke="#6f6f78" strokeWidth={5} />
            {["ddf57d9", "4d22cd3", "4c950dc"].map((commit, i) => (
              <g key={commit}>
                <Rule x={GIT.x + 2} y={GIT.y + GIT.head + i * GIT.row} width={GIT.width - 4} />
                <Label x={GIT.x + 330} y={rowOf(i) + 15} size={44} color="#c9c9cf">
                  {commit}
                </Label>
                <circle cx={TRACK} cy={rowOf(i)} r={13} fill="#232328" stroke="#c9c9cf" strokeWidth={5} />
              </g>
            ))}
            <Label x={GIT.x + 40} y={tag + 15} size={44}>
              v1.4.0
            </Label>
            <Label x={GIT.x + 40} y={rowOf(2) + 15} size={44}>
              v1.3.0
            </Label>
          </Plate>
        </g>
        <g {...rising(frame, 16)}>
          <path
            d={`M${TRACK + 15} ${rowOf(1)}H${COPY.x}M${TRACK + 15} ${rowOf(2)}H${COPY.x}`}
            stroke="#c9c9cf"
            strokeWidth={5}
          />
          <Plate {...COPY}>
            <Label x={COPY.x + 60} y={COPY.y + 64} size={40} words weight={400} color="#c9c9cf">
              your copy
            </Label>
            {[
              ["v1.4.0", "4d22cd3"],
              ["v1.3.0", "4c950dc"],
            ].map(([ref, commit], i) => (
              <g key={ref}>
                <Label x={COPY.x + 60} y={rowOf(i + 1) + 15} size={44}>
                  {ref}
                </Label>
                <Label x={COPY.x + 350} y={rowOf(i + 1) + 15} size={44} color="#c9c9cf">
                  {commit}
                </Label>
              </g>
            ))}
            <Rule x={COPY.x + 2} y={GIT.y + GIT.head + GIT.row} width={COPY.width - 4} />
            <Rule x={COPY.x + 2} y={GIT.y + GIT.head + 2 * GIT.row} width={COPY.width - 4} />
          </Plate>
        </g>
        <circle {...{ cx: PINNED.x, cy: PINNED.y }} r={13 * interpolate(frame, [stays - 8, stays + 10], [0, 1], enter)} fill={YELLOW} />
      </Drawing>
      <Corner />
      <Sound name="arrive" at={8} line="add-library-11" />
      <Sound name="tick" at={moves + 40} line="add-library-11" softer={2} />
      <Sound name="lamp" at={stays - 6} line="add-library-11" softer={4} />
      <Voice line="add-library-11" />
    </Guard>
  );
}
export const Pinned = Interactive.create({ ...scene, Component: PinnedScene, componentName: "Pinned" });

/** The scenes in their order, with their names in Studio. */
export const ADD_LIBRARY = [
  { name: "1 Choose", Scene: Choose },
  { name: "2 Copy the address", Scene: Copy },
  { name: "3 Check", Scene: Check },
  { name: "4 The version", Scene: Version },
  { name: "5 The paths", Scene: Paths },
  { name: "6 Title and rules", Scene: Rules },
  { name: "7 Leave out", Scene: LeaveOut },
  { name: "8 The import", Scene: Import },
  { name: "9 An older version", Scene: Older },
  { name: "10 Both versions", Scene: Both },
  { name: "11 Pinned", Scene: Pinned },
];

function AddLibraryVideo({ music }: { music: boolean }) {
  const video = videoOf("add-library");
  const from = (index: number) => frames(sceneStart(video, index));
  const end = from(ADD_LIBRARY.length);
  return (
    <>
      <Intro name="Intro" durationInFrames={frames(INTRO)} station={1} />
      {ADD_LIBRARY.map(({ name, Scene }, i) => (
        <Scene key={name} name={name} from={from(i)} durationInFrames={length(`add-library-${i + 1}`)} />
      ))}
      <Outro name="Outro" from={end} durationInFrames={frames(OUTRO)} station={1} {...PINNED} />
      {music && <Music spoken={spokenAt(video)} end={end + OFF + 5} />}
    </>
  );
}
export const AddLibrary = Interactive.create({
  Component: AddLibraryVideo,
  componentName: "AddLibrary",
  layout: "absolute-fill",
  schema: { music: { type: "boolean", default: true, description: "Music" } },
});
