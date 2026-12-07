import { Link, useLocation } from "react-router-dom";
import { Archive, Building2, FileSpreadsheet, Plus, Search } from "lucide-react";

export function AppHeader() {
  const location = useLocation();
  const isHome = location.pathname === "/";
  const isNew = location.pathname === "/conferences/new";
  const isLookup = location.pathname === "/lookup";
  const isCommercial = location.pathname === "/commercial-knowledge";
  const isOperationalMemory = location.pathname === "/operational-memory";

  return (
    <header className="sticky top-0 z-40 border-b border-outline-variant/40 bg-surface/95 backdrop-blur-md">
      <div className="mx-auto flex h-14 max-w-4xl items-center justify-between gap-4 px-4 md:px-6">
        <div className="flex items-center gap-2.5">
          <Link
            to="/"
            className="text-base font-semibold tracking-tight text-primary hover:text-primary-container"
          >
            MSLookup
          </Link>
          <span className="hidden rounded bg-surface-low px-2 py-0.5 text-[11px] font-semibold tracking-wider text-outline uppercase sm:inline-block">
            Conferência Sanitária
          </span>
        </div>

        <nav aria-label="Navegação principal" className="flex items-center gap-1.5 sm:gap-2">
          <Link
            to="/"
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[13px] font-medium transition-colors ${
              isHome
                ? "bg-surface-high text-on-surface"
                : "text-on-surface-variant hover:bg-surface-low hover:text-on-surface"
            }`}
          >
            <FileSpreadsheet className="h-4 w-4" />
            <span>Conferências</span>
          </Link>
          <Link
            to="/conferences/new"
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[13px] font-medium transition-colors ${
              isNew
                ? "bg-surface-high text-on-surface"
                : "text-on-surface-variant hover:bg-surface-low hover:text-on-surface"
            }`}
          >
            <Plus className="h-4 w-4" />
            <span>Nova conferência</span>
          </Link>
          <Link
            to="/lookup"
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[13px] font-medium transition-colors ${
              isLookup
                ? "bg-surface-high text-on-surface"
                : "text-on-surface-variant hover:bg-surface-low hover:text-on-surface"
            }`}
          >
            <Search className="h-4 w-4" />
            <span>Consulta individual</span>
          </Link>
          <Link
            to="/commercial-knowledge"
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[13px] font-medium transition-colors ${
              isCommercial
                ? "bg-surface-high text-on-surface"
                : "text-on-surface-variant hover:bg-surface-low hover:text-on-surface"
            }`}
          >
            <Building2 className="h-4 w-4" />
            <span>Conhecimento comercial</span>
          </Link>
          <Link
            to="/operational-memory"
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[13px] font-medium transition-colors ${
              isOperationalMemory
                ? "bg-surface-high text-on-surface"
                : "text-on-surface-variant hover:bg-surface-low hover:text-on-surface"
            }`}
          >
            <Archive className="h-4 w-4" />
            <span>Memória operacional</span>
          </Link>
        </nav>
      </div>
    </header>
  );
}
