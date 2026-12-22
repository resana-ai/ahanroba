import {
  BarChart3,
  Bot,
  CheckCheck,
  FolderInput,
  Home,
  Inbox,
  ListChecks,
  type LucideIcon,
  Megaphone,
  Search,
  Settings,
  ShieldCheck,
  Users,
  UsersRound,
} from "lucide-react";

export type NavItem = {
  href: string;
  key: string;
  icon: LucideIcon;
  minRole?: "recruiter" | "admin";
};
export type NavGroup = { key: string; items: NavItem[] };

export const NAV: NavGroup[] = [
  {
    key: "work",
    items: [
      { href: "/", key: "home", icon: Home },
      { href: "/search", key: "search", icon: Search, minRole: "recruiter" },
      { href: "/talent", key: "talent", icon: Users },
      { href: "/pools", key: "pools", icon: UsersRound },
      { href: "/tasks", key: "tasks", icon: ListChecks },
    ],
  },
  {
    key: "outreach",
    items: [
      { href: "/campaigns", key: "campaigns", icon: Megaphone, minRole: "recruiter" },
      { href: "/inbox", key: "inbox", icon: Inbox, minRole: "recruiter" },
      { href: "/missions", key: "missions", icon: Bot, minRole: "recruiter" },
      { href: "/approvals", key: "approvals", icon: CheckCheck },
    ],
  },
  {
    key: "data",
    items: [
      { href: "/imports", key: "imports", icon: FolderInput, minRole: "recruiter" },
      { href: "/compliance", key: "compliance", icon: ShieldCheck, minRole: "recruiter" },
      { href: "/reports", key: "reports", icon: BarChart3 },
      { href: "/settings/team", key: "settings", icon: Settings },
    ],
  },
];

export function isActive(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/" || pathname === "/fa";
  const base = href.startsWith("/settings") ? "/settings" : href;
  return pathname === base || pathname.startsWith(`${base}/`) || pathname.startsWith(`/fa${base}`);
}
