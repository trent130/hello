import * as React from "react";
import { cn } from "@/app/libs/utils";

export interface SectionHeadingProps extends React.HTMLAttributes<HTMLHeadingElement> {
  /** The number or code the sheet assigns this section, e.g. "A-02". */
  reference?: string;
  /** Supporting line under the title. */
  description?: React.ReactNode;
  /** Action or link rendered against the rule on the right. */
  action?: React.ReactNode;
  /** Heading level. Use `h1` for the page's primary heading. */
  as?: "h1" | "h2" | "h3";
}

/**
 * A section heading drawn as a sheet reference: a rule with the section's
 * designation at the left and its title beneath.
 *
 * The reference is always a real identifier (a sheet number, a count, a
 * status) - never a decorative label. If a page has no true reference, it
 * should not use this component.
 */
export function SectionHeading({
  reference,
  description,
  action,
  as: Tag = "h2",
  className,
  children,
  ...props
}: SectionHeadingProps) {
  return (
    <div className="border-b border-border pb-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
        <div className="flex min-w-0 flex-wrap items-baseline gap-x-4 gap-y-1">
          {reference ? (
            <span className="shrink-0 font-mono text-2xs uppercase tracking-stamp text-brand">
              {reference}
            </span>
          ) : null}
          <Tag
            className={cn(
              "font-display text-2xl font-semibold leading-tight tracking-tight text-foreground sm:text-3xl",
              className
            )}
            {...props}
          >
            {children}
          </Tag>
        </div>
        {action ? <div className="shrink-0 text-sm">{action}</div> : null}
      </div>
      {description ? (
        <p className="mt-2 max-w-measure text-muted-foreground">{description}</p>
      ) : null}
    </div>
  );
}
