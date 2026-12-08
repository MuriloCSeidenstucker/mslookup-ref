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
    <header className="sticky top-0 z-40 border-b border-nav bg-nav text-on-nav">
      <div className="mx-auto flex h-14 max-w-7xl items-center justify-between gap-3 px-4 md:px-6">
        <div className="flex shrink-0 items-center gap-2.5">
          <Link
            to="/"
            className="whitespace-nowrap text-base font-semibold tracking-tight text-on-nav hover:text-primary-fixed"
          >
            MSLookup
          </Link>
          <span className="hidden rounded bg-white/15 px-2 py-0.5 text-[11px] font-semibold tracking-wider text-on-nav uppercase xl:inline-block">
            Conferência Sanitária
          </span>
        </div>

        <nav aria-label="Navegação principal" className="flex shrink-0 items-center gap-1 sm:gap-1.5">
          <Link
            to="/"
            className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg px-2.5 py-1.5 text-[12.5px] font-medium transition-colors ${
              isHome
                ? "bg-surface-lowest text-nav"
                : "text-white/85 hover:bg-white/15 hover:text-on-nav"
            }`}
          >
            <FileSpreadsheet className="h-4 w-4 shrink-0" />
            <span>Conferências</span>
          </Link>
          <Link
            to="/conferences/new"
            className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg px-2.5 py-1.5 text-[12.5px] font-medium transition-colors ${
              isNew
                ? "bg-surface-lowest text-nav"
                : "text-white/85 hover:bg-white/15 hover:text-on-nav"
            }`}
          >
            <Plus className="h-4 w-4 shrink-0" />
            <span>Nova conferência</span>
          </Link>
          <Link
            to="/lookup"
            className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg px-2.5 py-1.5 text-[12.5px] font-medium transition-colors ${
              isLookup
                ? "bg-surface-lowest text-nav"
                : "text-white/85 hover:bg-white/15 hover:text-on-nav"
            }`}
          >
            <Search className="h-4 w-4 shrink-0" />
            <span>Consulta individual</span>
          </Link>
          <Link
            to="/commercial-knowledge"
            className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg px-2.5 py-1.5 text-[12.5px] font-medium transition-colors ${
              isCommercial
                ? "bg-surface-lowest text-nav"
                : "text-white/85 hover:bg-white/15 hover:text-on-nav"
            }`}
          >
            <Building2 className="h-4 w-4 shrink-0" />
            <span>Conhecimento comercial</span>
          </Link>
          <Link
            to="/operational-memory"
            className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg px-2.5 py-1.5 text-[12.5px] font-medium transition-colors ${
              isOperationalMemory
                ? "bg-surface-lowest text-nav"
                : "text-white/85 hover:bg-white/15 hover:text-on-nav"
            }`}
          >
            <Archive className="h-4 w-4 shrink-0" />
            <span>Memória operacional</span>
          </Link>
        </nav>
      </div>
    </header>
  );
}
