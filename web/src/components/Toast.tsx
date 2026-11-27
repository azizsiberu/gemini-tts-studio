import { AlertCircle, Check } from "lucide-react";

export type ToastItem = { id: number; message: string; tone: "ok" | "danger" };

export function Toasts({ items }: { items: ToastItem[] }) {
  return (
    <div className="pointer-events-none fixed bottom-4 right-4 z-40 flex w-[min(360px,calc(100%-2rem))] flex-col gap-2" aria-live="polite">
      {items.map((item) => (
        <div key={item.id} className="pointer-events-auto flex items-start gap-2 border border-line bg-surface px-3 py-2 shadow-lift">
          {item.tone === "ok" ? (
            <Check size={16} strokeWidth={1.5} className="mt-0.5 text-ok" />
          ) : (
            <AlertCircle size={16} strokeWidth={1.5} className="mt-0.5 text-danger" />
          )}
          <p className="small">{item.message}</p>
        </div>
      ))}
    </div>
  );
}
