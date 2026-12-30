import { useEffect, useRef, useState } from "react";
import { Check, ChevronDown, Copy, ExternalLink, FileText, Globe } from "lucide-react";

interface ExternalSearchMenuProps {
  description: string;
  offeredBrand?: string | null;
}

function buildGoogleSearchQuery(
  description: string,
  offeredBrand?: string | null,
): string {
  const cleanDesc = (description || "").trim();
  const cleanBrand = (offeredBrand || "").trim();
  return cleanBrand
    ? `registro anvisa ${cleanDesc} ${cleanBrand}`
    : `registro anvisa ${cleanDesc}`;
}

async function copyTextSafe(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // Fallback below
  }
  try {
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    const ok = document.execCommand("copy");
    area.remove();
    return ok;
  } catch {
    return false;
  }
}

export function ExternalSearchMenu({
  description,
  offeredBrand,
}: ExternalSearchMenuProps) {
  const [open, setOpen] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const wrapperRef = useRef<HTMLDivElement | null>(null);

  const searchQuery = buildGoogleSearchQuery(description, offeredBrand);
  const googleUrl = `https://www.google.com/search?q=${encodeURIComponent(searchQuery)}`;

  useEffect(() => {
    if (!open) return;
    function onClickOutside(event: MouseEvent) {
      if (wrapperRef.current && !wrapperRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", onClickOutside);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onClickOutside);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  async function handleCopy(text: string, label: string) {
    const ok = await copyTextSafe(text);
    setFeedback(ok ? `${label} copiada` : "Falha ao copiar");
    window.setTimeout(() => setFeedback(null), 2200);
    if (ok) setOpen(false);
  }

  return (
    <div ref={wrapperRef} className="relative inline-flex items-center gap-1.5">
      {feedback && (
        <span
          role="status"
          className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-[11px] font-semibold ${
            feedback.startsWith("Falha")
              ? "bg-error-container text-on-error-container"
              : "bg-success-container text-on-success-container"
          }`}
        >
          {!feedback.startsWith("Falha") && <Check className="h-3 w-3" />}
          {feedback}
        </span>
      )}
      <button
        type="button"
        data-testid="external-search-menu-btn"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((prev) => !prev)}
        className="inline-flex items-center gap-1.5 rounded border border-copy-border bg-copy-surface/70 px-2.5 py-1 text-[11.5px] font-semibold text-copy-text transition-colors hover:bg-copy-surface"
      >
        <Globe className="h-3.5 w-3.5" />
        <span>Pesquisa externa</span>
        <ChevronDown className="h-3.5 w-3.5" />
      </button>

      {open && (
        <div
          role="menu"
          aria-label="Ações de pesquisa externa"
          className="absolute top-full right-0 z-50 mt-1.5 w-64 rounded-lg border border-outline-variant bg-surface-lowest p-1.5 shadow-lg"
        >
          <button
            type="button"
            role="menuitem"
            onClick={() => handleCopy(searchQuery, "Pesquisa")}
            className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-left text-[12.5px] font-medium text-on-surface hover:bg-surface-low"
          >
            <Copy className="h-4 w-4 shrink-0 text-primary" />
            <span>Copiar pesquisa</span>
          </button>

          <a
            role="menuitem"
            href={googleUrl}
            target="_blank"
            rel="noopener noreferrer"
            onClick={() => setOpen(false)}
            className="flex w-full items-center justify-between gap-2 rounded-md px-3 py-2 text-left text-[12.5px] font-medium text-on-surface hover:bg-surface-low"
          >
            <span className="flex items-center gap-2">
              <Globe className="h-4 w-4 shrink-0 text-primary" />
              <span>Pesquisar no Google</span>
            </span>
            <ExternalLink className="h-3.5 w-3.5 shrink-0 text-on-surface-variant" />
          </a>

          <button
            type="button"
            role="menuitem"
            onClick={() => handleCopy((description || "").trim(), "Descrição")}
            className="flex w-full items-center gap-2 rounded-md px-3 py-2 text-left text-[12.5px] font-medium text-on-surface hover:bg-surface-low"
          >
            <FileText className="h-4 w-4 shrink-0 text-primary" />
            <span>Copiar descrição original</span>
          </button>
        </div>
      )}
    </div>
  );
}
