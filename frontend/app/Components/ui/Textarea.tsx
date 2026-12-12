import * as React from "react";
import { cn } from "@/app/libs/utils";
import { controlClasses } from "./Input";

export type TextareaProps = React.TextareaHTMLAttributes<HTMLTextAreaElement>;

const Textarea = React.forwardRef<HTMLTextAreaElement, TextareaProps>(
  ({ className, rows = 4, ...props }, ref) => (
    <textarea
      rows={rows}
      className={cn(controlClasses, "min-h-24 resize-y py-2.5", className)}
      ref={ref}
      {...props}
    />
  )
);
Textarea.displayName = "Textarea";

export { Textarea };
