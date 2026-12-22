// What happens in the film of the fifth video, and when: frames of the film, places in its window.
import { Timeline } from "./camera.ts";
import { timesOf } from "./scenes.ts";

const { at, scene } = timesOf("team");
export const film = new Timeline();

// 1: everyone with an account
film.show("libraries", 0).rest(0, 700, 470);
film.hover("admin", 34);
film.click("users", 80, 0.4);
film.scroll("to-accounts", 110);
film.hover("sign-in", at(1, "column"), 0.7);
film.hover("local", at(1, "local") + 6, 1.1);

// 2: roles from the groups of the provider
film.click("rules", scene(2) + 10, 0.7);
film.hover("rule", at(2, "once"), 0.75);
film.rest(at(2, "people"), 206, 486);

// 3: one of the people
film.click("accounts", scene(3) + 10, 0.7);
film.scroll("to-lena", scene(3) + 40);
film.rest(at(3, "role"), 446, 404);
film.hover("lena", at(3, "rules"), 0.8, 0.9);

// 4: someone leaves
film.click("menu", at(4, "leaves"));
film.hover("disable", at(4, "disable") + 6, 0.4);
film.show("closed", at(4, "account") + 34);
film.click("tokens", at(4, "All"), 0.7);
film.hover("codex", at(4, "stop") + 10, 1.2, 0.8);

// 5: a library for theo
film.click("home", scene(5) + 14);
film.click("store", scene(5) + 66);
film.click("sharing", scene(5) + 114);
film.click("dialog", scene(5) + 160);
film.click("name", scene(5) + 206, 0.3);
film.type("theo", scene(5) + 218, 4);
film.rest(at(5, "import"), 520, 414);
film.hover("viewer", at(5, "uses"), 0.68, 1);
film.click("shared", at(5, "limits") + 14);

// 6: his own page
film.show("his", scene(6)).rest(scene(6), 1112, 40, true);
film.show("his-new", at(6, "there"));
film.hover("his-store", at(6, "share"), 1.1, 0.8);

// 7: a version that isn't there
film.show("tools", scene(7)).rest(scene(7), 420, 34, true);
film.click("jobs", scene(7) + 46, 0.3);
film.hover("version", at(7, "version"), 0.9, 0.9);
film.hover("failed", at(7, "failed"), 0.9, 0.9);
film.hover("reason", at(7, "reason"), 1.2, -0.3);
