import { useLocation } from "@tanstack/react-router";
import {
  Activity,
  Cpu,
  FlaskConical,
  LayoutDashboard,
  LibraryBig,
  type LucideIcon,
  Plug,
  ScrollText,
  Search,
  ShieldCheck,
  Trophy,
  Users,
  Wrench,
} from "lucide-react";
import type { messages } from "../../messages";

/* Where the shell's navigation leads: the daily places, the panels, and which one is current. */

type To =
  | "/"
  | "/jobs"
  | "/search"
  | "/playground"
  | "/leaderboard"
  | "/overview"
  | "/ai"
  | "/github-app"
  | "/users"
  | "/access-log";

type Nav = (typeof messages)["en"]["nav"];

/** `motion`: the icon's reaction when its row is hovered or focused (app/icon-motion.css). */
type Motion = "tilt" | "pop" | "down";

export type Entry = {
  to: To;
  label: string;
  description: string;
  icon: LucideIcon;
  motion: Motion;
};

export type Group = {
  id: string;
  label: string;
  icon: LucideIcon;
  admin?: boolean;
  items: Entry[];
};

/** Where people work every day: one click away. */
export const primary = (t: Nav): Entry[] => [
  { to: "/", label: t.libraries, description: t.librariesHint, icon: LibraryBig, motion: "tilt" },
  { to: "/search", label: t.search, description: t.searchHint, icon: Search, motion: "tilt" },
];

/** Everything else, in panels. Admin pages are for operators; the API refuses anyone else. */
export const groups = (t: Nav): Group[] => [
  {
    id: "tools",
    label: t.tools,
    icon: Wrench,
    items: [
      {
        to: "/playground",
        label: t.playground,
        description: t.playgroundHint,
        icon: FlaskConical,
        motion: "tilt",
      },
      { to: "/jobs", label: t.jobs, description: t.jobsHint, icon: Activity, motion: "pop" },
      {
        to: "/leaderboard",
        label: t.leaderboard,
        description: t.leaderboardHint,
        icon: Trophy,
        motion: "pop",
      },
    ],
  },
  {
    id: "admin",
    label: t.admin,
    icon: ShieldCheck,
    admin: true,
    items: [
      {
        to: "/overview",
        label: t.overview,
        description: t.overviewHint,
        icon: LayoutDashboard,
        motion: "pop",
      },
      { to: "/ai", label: t.ai, description: t.aiHint, icon: Cpu, motion: "pop" },
      {
        to: "/github-app",
        label: t.githubApp,
        description: t.githubAppHint,
        icon: Plug,
        motion: "pop",
      },
      { to: "/users", label: t.users, description: t.usersHint, icon: Users, motion: "pop" },
      {
        to: "/access-log",
        label: t.accessLog,
        description: t.accessLogHint,
        icon: ScrollText,
        motion: "down",
      },
    ],
  },
];

export function useCurrent() {
  const pathname = useLocation({ select: (l) => l.pathname });
  // Libraries owns `/` and everything under `/libraries`, so it stays lit on the add screen.
  return (to: To) =>
    to === "/" ? pathname === "/" || pathname.startsWith("/libraries") : pathname === to;
}
