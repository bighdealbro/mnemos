import * as React from "react";
import { cn } from "@/lib/utils";

export const Input = React.forwardRef<
  HTMLInputElement,
  React.InputHTMLAttributes<HTMLInputElement>
>(({ className, ...props }, ref) => (
  <input
    ref={ref}
    className={cn(
      "h-9 w-full rounded-md border border-[#e5e5e5] bg-white px-3 text-sm text-[#171717] placeholder:text-[#737373] focus:border-[#171717] focus:outline-none",
      className
    )}
    {...props}
  />
));
Input.displayName = "Input";

export const Textarea = React.forwardRef<
  HTMLTextAreaElement,
  React.TextareaHTMLAttributes<HTMLTextAreaElement>
>(({ className, ...props }, ref) => (
  <textarea
    ref={ref}
    className={cn(
      "w-full rounded-md border border-[#e5e5e5] bg-white px-3 py-2 text-sm text-[#171717] placeholder:text-[#737373] focus:border-[#171717] focus:outline-none",
      className
    )}
    {...props}
  />
));
Textarea.displayName = "Textarea";

export function Badge({
  children,
  variant = "default",
  className,
}: {
  children: React.ReactNode;
  variant?: "default" | "accent" | "muted" | "outline";
  className?: string;
}) {
  const styles = {
    default: "bg-[#f5f5f5] text-[#171717] border-[#e5e5e5]",
    accent: "bg-blue-50 text-[#2563eb] border-blue-200",
    muted: "bg-[#fafafa] text-[#737373] border-[#e5e5e5]",
    outline: "bg-white text-[#171717] border-[#d4d4d4]",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center rounded border px-2 py-0.5 text-[11px] font-medium tracking-tight",
        styles[variant],
        className
      )}
    >
      {children}
    </span>
  );
}
