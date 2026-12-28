import * as React from "react";
import { cn } from "@/lib/utils";

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary" | "ghost" | "danger" | "accent";
  size?: "sm" | "md" | "lg";
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant = "primary", size = "md", ...props }, ref) => {
    const variants = {
      primary: "bg-[#171717] text-white hover:bg-[#2a2a2a] border border-[#171717]",
      secondary: "bg-white text-[#171717] hover:bg-[#f5f5f5] border border-[#e5e5e5]",
      ghost: "bg-transparent text-[#525252] hover:bg-[#f5f5f5] hover:text-[#171717] border border-transparent",
      danger: "bg-white text-red-700 hover:bg-red-50 border border-red-200",
      accent: "bg-[#2563eb] text-white hover:bg-[#1d4ed8] border border-[#2563eb]",
    };
    const sizes = {
      sm: "h-8 px-2.5 text-xs",
      md: "h-9 px-3.5 text-sm",
      lg: "h-10 px-4 text-sm",
    };

    return (
      <button
        ref={ref}
        className={cn(
          "inline-flex items-center justify-center gap-1.5 rounded-md font-medium transition-colors disabled:pointer-events-none disabled:opacity-50 cursor-pointer",
          variants[variant],
          sizes[size],
          className
        )}
        {...props}
      />
    );
  }
);
Button.displayName = "Button";
