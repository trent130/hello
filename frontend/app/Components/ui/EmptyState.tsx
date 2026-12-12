import * as React from "react";
import { cn } from "@/app/libs/utils";

export interface EmptyStateProps extends React.HTMLAttributes<HTMLDivElement> {
  icon?: React.ReactNode;
  title: string;
  description?: string;
  action?: React.ReactNode;
}

/**
 * An empty panel drawn as a blank sheet: dashed boundary, a short title, and
 * the one action that fills it.
 */
export function EmptyState({
  icon,
  title,
  description,
  action,
  className,
  ...props
}: EmptyStateProps) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center rounded-sheet border border-dashed border-border-strong bg-surface p-10 text-center",
        className
      )}
      {...props}
    >
      {icon ? <div className="mb-3 text-subtle">{icon}</div> : null}
      <p className="font-display text-lg font-semibold text-foreground">{title}</p>
      {description ? (
        <p className="mt-2 max-w-sm text-sm text-muted-foreground">{description}</p>
      ) : null}
      {action ? <div className="mt-5">{action}</div> : null}
    </div>
  );
}
