import * as React from "react";
import { cn } from "@/app/libs/utils";

const controlClasses =
  "flex w-full rounded-control border border-input bg-surface px-3 text-base text-foreground shadow-sm transition placeholder:text-subtle focus-visible:border-brand focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring/30 disabled:cursor-not-allowed disabled:opacity-50 aria-[invalid=true]:border-destructive aria-[invalid=true]:focus-visible:ring-destructive/30";

export type InputProps = React.InputHTMLAttributes<HTMLInputElement>;

const Input = React.forwardRef<HTMLInputElement, InputProps>(
  ({ className, type = "text", ...props }, ref) => (
    <input
      type={type}
      className={cn(controlClasses, "h-11 py-2 file:border-0 file:bg-transparent file:text-sm file:font-medium", className)}
      ref={ref}
      {...props}
    />
  )
);
Input.displayName = "Input";

export { Input, controlClasses };
