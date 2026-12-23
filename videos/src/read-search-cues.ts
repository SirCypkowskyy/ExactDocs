// What happens in the film of the third video, and when: frames of the film, places in its window.
import { Timeline } from "./camera.ts";
import { timesOf } from "./scenes.ts";

const { at, scene } = timesOf("read-search");
export const film = new Timeline();

// 1: the version you get
film.show("libraries", 0).rest(0, 700, 470);
film.rest(at(1, "version"), 250, 392);
film.hover("default", at(1, "default"), 1.3, 0.8);

// 2: the folders of the repository
film.click("library", scene(2) + 14);
film.scroll("to-tree", scene(2) + 48);
film.click("docs", at(2, "repository") + 14, 0.2);
film.click("guide", at(2, "already"), 0.24);
film.click("article", at(2, "where"), 0.4);

// 3: a section, and its address
film.click("sections", scene(3) + 8, 0.12);
film.click("docker", scene(3) + 70, 0.1);
film.address(scene(3) + 92, at(3, "Copy"), scene(4) - 6);
film.rest(at(3, "section"), 640, 78);

// 4: the same page in the version before
film.click("picker", scene(4) + 34, 0.5);
film.click("older", at(4, "moved") - 16);
film.rest(at(4, "between"), 646, 176);
film.scroll("command", at(4, "Look") + 6);
film.rest(at(4, "command") + 10, 566, 366);
film.rest(at(4, "tag") + 20, 806, 372);

// 5: one search over all libraries
film.click("to-search", scene(5) + 16);
film.type("retry", scene(5) + 62, 5);
film.sounds.push(["enter", at(5, "when") + 2]);
film.show("searching", at(5, "when") + 4);
film.show("found", at(5, "can't") + 14);
film.rest(at(5, "project"), 250, 210);
film.rest(at(5, "versions") + 10, 604, 314);

// 6: two ways to search, next to each other
film.hover("tools", scene(6) + 4);
film.click("playground", scene(6) + 50, 0.4);
film.scroll("to-form", scene(6) + 92);
film.click("compare", at(6, "words") + 14);
film.hover("bm25", at(6, "type") + 40, 0.6, 0.7);
film.hover("hybrid", at(6, "looks") + 30, 0.7, 0.7);
film.rest(at(6, "embedding"), 330, 372);
film.click("query", at(6, "We'll"), 0.4);
film.type("question", at(6, "ask") + 6, 20);
film.click("filter", at(6, "Acme") + 6, 0.5);
film.click("only", at(6, "Payments") + 30, 0.4);
film.show("filtered", at(6, "Payments") + 58);

// 7: what each of them finds
film.click("asking", scene(7) + 14);
film.show("answers", scene(7) + 42);
film.scroll("ranks", scene(7) + 62);
film.rest(at(7, "docs") + 30, 300, 262);
film.rest(at(7, "questions"), 800, 480);
