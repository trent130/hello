import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/app/libs/utils";

const badgeVariants = cva(
  "inline-flex items-center rounded-control px-2 py-0.5 font-mono text-2xs font-medium uppercase tracking-stamp",
  {
    variants: {
      variant: {
        neutral: "bg-surface-muted text-muted-foreground",
        brand: "bg-brand-soft text-brand-strong",
        success: "bg-success-soft text-success",
        warning: "bg-warning-soft text-warning",
        destructive: "bg-destructive-soft text-destructive",
      },
    },
    defaultVariants: {
      variant: "neutral",
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

export function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}

export { badgeVariants };
