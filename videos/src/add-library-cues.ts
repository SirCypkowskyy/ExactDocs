// What happens in the film of the second video, and when: frames of the film, places in its window.
import { Timeline } from "./camera.ts";
import { timesOf } from "./scenes.ts";

export const { at, scene } = timesOf("add-library");

export const film = new Timeline();
/** When the graphic is there. */
export const moved = [scene(11), at(11, "until") - 10] as const;

// 1 and 2: the repository, and its address
film.show("hub-docs", 0).rest(0, 640, 470);
film.rest(at(1, "own"), 470, 366);
film.click("hub", at(1, "or"));
film.rest(at(1, "on") + 20, 240, 143);
film.rest(at(2, "first"), 236, 158);
film.click("hub-open", at(2, "Code"));
const copy = at(2, "Code") + 60;
film.click("hub-copied", copy);

// 3: the check
const app = copy + 40;
film.show("libraries", app).rest(app, 620, 470, true);
film.click("add", app + 64);
film.click("field", app + 114);
film.type("pasted", app + 148, 2);
film.hover("check-rest", at(3, "here") - 8);
film.click("private", at(3, "works"));
film.rest(at(3, "access") + 6, 800, 456);
const untick = at(3, "token") + 45;
film.click("public", untick);
film.click("checking", untick + 44).look(untick + 40, 24, 57, 1.2);
const found = untick + 82;
film.show("found", found);

// 4: the version
film.scroll("to-version", found + 24);
film.click("version", at(4, "runs") + 6, 0.87);
film.rest(at(4, "match"), 870, 396);
const preview = at(4, "have") + 10;
film.click("previewing", preview).wide(preview - 6);

// 5: context7.json fills in the paths
film.show("paths", preview + 38).rest(preview + 78, 460, 520);
const note = at(5, "file");
film.scroll("to-note", note - 60, 5).look(note + 40, 24, 57, 1.2);
film.rest(note + 34, 652, 322);
film.rest(at(5, "paths"), 846, 396);

// 6: its rules, for the agents
film.show("config", scene(6)).wide(scene(6), true).rest(scene(6), 860, 400, true);
film.scroll("config-rules", scene(6) + 22);
film.rest(at(6, "notes") + 12, 702, 274);
film.rest(at(6, "coding") + 6, 972, 296);

// 7: the old pages stay out
film.show("tree", scene(7)).rest(scene(7), 640, 384, true);
film.hover("tree", at(7, "pages") + 24, 1.02);
film.rest(at(7, "mislead") + 10, 548, 268);
film.scroll("to-leave-out", at(7, "This") - 34);
film.click("leave-out", at(7, "keeps"), 0.4, 0.7);
film.type("typed", at(7, "its") + 6, 12);
film.click("leaving", at(7, "folder") - 4);
film.show("left", at(7, "folder") + 26);
film.rest(at(7, "folder") + 54, 426, 565);

// 8: the import
film.scroll("to-add", scene(8) - 4);
film.click("import", at(8, "small") + 14);
film.show("import-starts", at(8, "takes") + 22);
film.show("import-files", at(8, "seconds") + 6);
film.show("import-done", at(8, "seconds") + 44);
film.rest(at(8, "big") + 10, 460, 322);
film.hover("tools", at(8, "come") + 8);
film.click("jobs", at(8, "Jobs"));
film.hover("job", at(8, "page") + 26, 0.8, 0.9);

// 9 and 10: an older version next to it
film.show("versions", scene(9));
film.click("another", at(9, "projects"));
film.hover("older-hover", at(9, "runs"), 0.9);
film.show("older", at(9, "v1.3.0") + 10);
film.rest(at(9, "v1.3.0") + 66, 900, 314);
film.click("adding", at(9, "docs"));
film.show("added", at(9, "docs") + 24);
film.show("added-starts", at(9, "new") - 4);
film.show("added-files", at(9, "ones") + 14);
film.show("added-done", at(9, "ones") + 44);
film.click("closed", scene(10));
film.hover("v1.3.0", at(10, "ask"), 0.5, 0.75);
film.hover("v1.4.0", at(10, "one") + 6, 0.35, 0.75);
film.rest(at(10, "default"), 662, 406);

// 11: a tag that moves, and the version that doesn't
film.cover(...moved);
film.show("list", moved[0]).rest(moved[1], 860, 400, true);
film.hover("commit", at(11, "import") + 6, 1.05, 0.7);
