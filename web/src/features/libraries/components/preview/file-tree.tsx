import { FileText, Folder } from "lucide-react";
import { fileCount } from "../../constants";
import type { PreviewFolder } from "../../model/preview";

function FolderRow({ folder }: { folder: PreviewFolder }) {
  return (
    <li>
      <span className="inline-flex items-start gap-1.5">
        <Folder aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
        <span className="[overflow-wrap:anywhere]">
          {folder.name}/ <span className={fileCount}>({folder.count})</span>
        </span>
      </span>
      <Entries folder={folder} />
    </li>
  );
}

/** A folder's content: subfolders first, then files. Paths are repository text: shown, never linked. */
export function Entries({ folder, root = false }: { folder: PreviewFolder; root?: boolean }) {
  return (
    <ul className={root ? "space-y-1" : "mt-1 space-y-1 border-l border-border pl-4 ml-2"}>
      {folder.folders.map((f) => (
        <FolderRow key={f.path} folder={f} />
      ))}
      {folder.files.map((name) => (
        <li key={`${folder.path}/${name}`} className="inline-flex w-full items-start gap-1.5">
          <FileText aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
          <span className="[overflow-wrap:anywhere]">{name}</span>
        </li>
      ))}
    </ul>
  );
}
