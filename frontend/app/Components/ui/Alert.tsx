import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/app/libs/utils";

const alertVariants = cva("flex flex-col gap-1 rounded-control border p-4 text-sm", {
  variants: {
    variant: {
      info: "border-border bg-surface-muted text-foreground",
      success: "border-success/30 bg-success-soft text-success",
      warning: "border-warning/30 bg-warning-soft text-warning",
      destructive: "border-destructive/30 bg-destructive-soft text-destructive",
    },
  },
  defaultVariants: {
    variant: "info",
  },
});

export interface AlertProps
  extends React.HTMLAttributes<HTMLDivElement>,
    VariantProps<typeof alertVariants> {
  title?: string;
}

export function Alert({ className, variant, title, children, ...props }: AlertProps) {
  return (
    <div
      role={variant === "destructive" ? "alert" : "status"}
      className={cn(alertVariants({ variant }), className)}
      {...props}
    >
      {title ? <p className="font-semibold">{title}</p> : null}
      {children ? <div className="leading-relaxed">{children}</div> : null}
    </div>
  );
}

export { alertVariants };
