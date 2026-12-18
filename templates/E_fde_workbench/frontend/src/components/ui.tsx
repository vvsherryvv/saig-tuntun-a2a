import type { ButtonHTMLAttributes, ReactNode } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { AlertCircle, LoaderCircle, X } from "lucide-react";
import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: Parameters<typeof clsx>) {
  return twMerge(clsx(inputs));
}

export function Button({
  variant = "primary",
  size = "md",
  className,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  size?: "sm" | "md";
}) {
  return (
    <button
      className={cn(
        "inline-flex items-center justify-center gap-1.5 rounded-lg font-medium transition-colors cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed",
        size === "sm" ? "px-2.5 py-1.5 text-xs" : "px-3.5 py-2 text-sm",
        variant === "primary" && "bg-brand text-white shadow-xs",
        variant === "secondary" && "bg-white text-[#344054] border border-[#d0d5dd] hover:bg-[#f9fafb]",
        variant === "ghost" && "text-[#475467] hover:bg-[#f2f4f7] hover:text-[#20242b]",
        variant === "danger" && "bg-[#fef3f2] text-[#b42318] border border-[#fecdca] hover:bg-[#fee4e2]",
        className,
      )}
      {...props}
    />
  );
}

export function Badge({
  tone = "neutral",
  children,
  className,
}: {
  tone?: "neutral" | "brand" | "ok" | "warn" | "danger";
  children: ReactNode;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium whitespace-nowrap",
        tone === "neutral" && "bg-[#f2f4f7] text-[#475467]",
        tone === "brand" && "bg-brand-soft text-brand border border-brand-line",
        tone === "ok" && "bg-[#ecfdf3] text-[#067647] border border-[#abefc6]",
        tone === "warn" && "bg-[#fffaeb] text-[#b54708] border border-[#fedf89]",
        tone === "danger" && "bg-[#fef3f2] text-[#b42318] border border-[#fecdca]",
        className,
      )}
    >
      {children}
    </span>
  );
}

export function Spinner({ label = "正在加载数据…" }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2.5 py-12 text-sm text-[#667085]" role="status">
      <LoaderCircle className="h-4 w-4 animate-spin text-brand" />
      <span>{label}</span>
    </div>
  );
}

export function ErrorBanner({ message }: { message: string | null | undefined }) {
  if (!message) return null;
  return (
    <div className="flex items-start gap-2.5 rounded-lg border border-[#fecdca] bg-[#fef3f2] px-3.5 py-2.5 text-sm text-[#b42318]" role="alert">
      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
      <span>{message}</span>
    </div>
  );
}

export function Modal({
  open,
  onOpenChange,
  title,
  description,
  children,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  children: ReactNode;
}) {
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-[#101828]/40 backdrop-blur-[1px]" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[92vw] max-w-lg -translate-x-1/2 -translate-y-1/2 rounded-xl border border-[#e5e7eb] bg-white p-6 shadow-xl">
          <div className="flex items-start justify-between gap-4">
            <div>
              <Dialog.Title className="text-base font-semibold text-[#20242b]">{title}</Dialog.Title>
              {description && (
                <Dialog.Description className="mt-1 text-sm text-[#667085]">{description}</Dialog.Description>
              )}
            </div>
            <Dialog.Close asChild>
              <button
                aria-label="关闭窗口"
                className="rounded-md p-1 text-[#667085] hover:bg-[#f2f4f7] hover:text-[#20242b] cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </Dialog.Close>
          </div>
          <div className="mt-4">{children}</div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
