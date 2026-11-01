import { NavLink, Outlet } from "react-router-dom";
import {
  Activity, BarChart3, Database, Dna, FileText, LayoutDashboard, Layers, Microscope, Search, Settings, Target,
} from "lucide-react";

export const NAV = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/tumourspot", label: "TumourSpot", icon: Target },
  { to: "/spatial", label: "Spatial Transcriptomics", icon: Dna },
  { to: "/histopathology", label: "Histopathology", icon: Microscope },
  { to: "/multimodal", label: "Multimodal", icon: Layers },
  { to: "/genes", label: "Gene Explorer", icon: Search },
  { to: "/models", label: "Model Performance", icon: BarChart3 },
  { to: "/reports", label: "Research Reports", icon: FileText },
  { to: "/datasets", label: "Datasets", icon: Database },
  { to: "/settings", label: "Settings", icon: Settings },
];

export default function AppLayout() {
  return (
    <div className="flex h-full">
      <aside className="flex w-64 shrink-0 flex-col bg-ink-900 text-slate-300">
        <div className="flex items-center gap-3 px-5 py-5">
          <div className="grid h-9 w-9 place-items-center rounded-lg bg-brand-600 text-white">
            <Activity size={20} />
          </div>
          <div>
            <div className="text-base font-semibold text-white">TumorSpot 2.0</div>
            <div className="text-[11px] text-slate-400">Breast cancer research platform</div>
          </div>
        </div>
        <nav className="flex-1 space-y-0.5 px-3">
          {NAV.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors ${
                  isActive ? "bg-ink-700 text-white" : "hover:bg-ink-800 hover:text-white"
                }`
              }
            >
              <Icon size={17} />
              {label}
            </NavLink>
          ))}
        </nav>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <main className="flex-1 overflow-y-auto px-8 py-7">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
