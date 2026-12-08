import { useEffect, useRef, useState } from "react";
import { AlertCircle, Check, Copy } from "lucide-react";
import { copyTextToClipboard } from "../utils/clipboard";

interface CopyRegistrationButtonProps {
  value: string;
  label?: string;
  ariaLabel?: string;
  compact?: boolean;
}

export function CopyRegistrationButton({
  value,
  label = "Copiar registro",
  ariaLabel,
  compact = false,
}: CopyRegistrationButtonProps) {
  const [status, setStatus] = useState<"idle" | "copied" | "failed">("idle");
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
      }
    };
  }, []);

  async function handleCopy() {
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
    }
    const ok = await copyTextToClipboard(value);
    setStatus(ok ? "copied" : "failed");
    timerRef.current = window.setTimeout(() => {
      setStatus("idle");
    }, 2000);
  }

  const stateStyle =
    status === "copied"
      ? "border-success/40 bg-success-container text-on-success-container"
      : status === "failed"
        ? "border-error/40 bg-error-container text-on-error-container"
        : "border-copy-border bg-copy-surface text-copy-text hover:bg-primary-fixed";

  const sizeStyle = compact
    ? "px-2 py-0.5 text-[11px] gap-1"
    : "px-2.5 py-1 text-[12px] gap-1.5";

  return (
    <button
      type="button"
      onClick={(e) => {
        e.stopPropagation();
        void handleCopy();
      }}
      aria-label={ariaLabel || `Copiar número ${value}`}
      title={
        status === "failed"
          ? "Não foi possível copiar automaticamente. Copie manualmente o número."
          : `Copiar ${value} para a área de transferência`
      }
      className={`inline-flex shrink-0 items-center rounded border font-semibold transition-colors ${sizeStyle} ${stateStyle}`}
    >
      {status === "copied" ? (
        <Check className={compact ? "h-3 w-3" : "h-3.5 w-3.5"} />
      ) : status === "failed" ? (
        <AlertCircle className={compact ? "h-3 w-3" : "h-3.5 w-3.5"} />
      ) : (
        <Copy className={compact ? "h-3 w-3" : "h-3.5 w-3.5"} />
      )}
      <span>
        {status === "copied"
          ? "Copiado"
          : status === "failed"
            ? "Falha ao copiar"
            : label}
      </span>
    </button>
  );
}
