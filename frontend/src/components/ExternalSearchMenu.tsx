import { ExternalLink, Search } from "lucide-react";

interface ExternalSearchMenuProps {
  description: string;
  offeredBrand?: string | null;
}

export function buildGoogleSearchQuery(
  description: string,
  offeredBrand?: string | null,
): string {
  const cleanDesc = (description || "").trim();
  const cleanBrand = (offeredBrand || "").trim();
  return cleanBrand
    ? `registro anvisa ${cleanDesc} ${cleanBrand}`
    : `registro anvisa ${cleanDesc}`;
}

export function ExternalSearchMenu({
  description,
  offeredBrand,
}: ExternalSearchMenuProps) {
  const searchQuery = buildGoogleSearchQuery(description, offeredBrand);
  const googleUrl = `https://www.google.com/search?q=${encodeURIComponent(searchQuery)}`;

  return (
    <a
      href={googleUrl}
      target="_blank"
      rel="noopener noreferrer"
      data-testid="external-search-google-link"
      title={`Pesquisar no Google: ${searchQuery}`}
      className="inline-flex items-center gap-1.5 rounded border border-copy-border bg-copy-surface/70 px-2.5 py-1 text-[11.5px] font-semibold text-copy-text transition-colors hover:bg-copy-surface"
    >
      <Search className="h-3.5 w-3.5 shrink-0" />
      <span>Pesquisar no Google</span>
      <ExternalLink className="h-3 w-3 shrink-0 opacity-80" />
    </a>
  );
}
