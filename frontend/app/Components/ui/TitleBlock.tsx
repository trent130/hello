import * as React from "react";
import { cn } from "@/app/libs/utils";

export interface TitleBlockField {
  /** Field name, as it would be labelled on a drawing sheet. */
  label: string;
  value: React.ReactNode;
  /** Stretch the cell across two columns of the grid. */
  wide?: boolean;
}

export interface TitleBlockProps extends React.HTMLAttributes<HTMLDListElement> {
  fields: TitleBlockField[];
  /** Grid columns at the widest breakpoint. */
  columns?: 2 | 3 | 4;
}

/**
 * A ruled field grid in the shape of a drawing title block.
 *
 * Every cell carries a name and a value, so the block always states facts
 * about the page it sits on. It replaces decorative section labels: there is
 * nothing to read here that the product does not already know.
 */
export function TitleBlock({ fields, columns = 4, className, ...props }: TitleBlockProps) {
  const columnClass = {
    2: "sm:grid-cols-2",
    3: "sm:grid-cols-2 lg:grid-cols-3",
    4: "sm:grid-cols-2 lg:grid-cols-4",
  }[columns];

  return (
    <dl
      className={cn(
        "grid gap-px overflow-hidden rounded-sheet border border-border bg-border",
        columnClass,
        className
      )}
      {...props}
    >
      {fields.map((field) => (
        <div
          key={field.label}
          className={cn(
            "bg-surface px-4 py-3",
            field.wide && "sm:col-span-2"
          )}
        >
          <dt className="font-mono text-2xs uppercase tracking-stamp text-subtle">
            {field.label}
          </dt>
          <dd className="mt-1 font-medium text-foreground">{field.value}</dd>
        </div>
      ))}
    </dl>
  );
}
