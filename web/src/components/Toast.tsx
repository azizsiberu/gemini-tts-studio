import { AlertCircle, Check } from "lucide-react";

export type ToastItem = { id: number; message: string; tone: "ok" | "danger" };

export function Toasts({ items }: { items: ToastItem[] }) {
  return (
    <div
      className="pointer-events-none fixed bottom-5 right-5 z-50 flex w-[min(360px,calc(100%-2.5rem))] flex-col gap-2"
      aria-live="polite"
    >
      {items.map((item) => (
        <div
          key={item.id}
          className="f-card-glass pointer-events-auto flex items-start gap-2.5 rounded-xl px-4 py-3 shadow-lift"
        >
          {item.tone === "ok" ? (
            <span className="mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full bg-ok/15 text-ok">
              <Check size={12} strokeWidth={2.5} />
            </span>
          ) : (
            <span className="mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full bg-danger/15 text-danger">
              <AlertCircle size={12} strokeWidth={2.5} />
            </span>
          )}
          <p className="small text-ink">{item.message}</p>
        </div>
      ))}
    </div>
  );
}
