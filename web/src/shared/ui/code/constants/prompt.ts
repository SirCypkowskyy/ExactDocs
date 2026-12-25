const HOST = String.raw`(?:\[[^\]\n]*\]|(?=[\w.:-]*[@~/])[\w.@:~/-]+)`;

/**
 * A shell prompt at the start of a line: `$ `, also after a virtual environment, a host or a folder
 * (`(venv) user@host:~$ `), and `# ` only right after a host or folder, since alone it is a comment.
 */
export const PROMPT = new RegExp(
  String.raw`^[ \t]*(?:\([\w.-]+\) ?)?(?:${HOST}[$#]|(?:${HOST} )?\$) `,
  "m",
);
