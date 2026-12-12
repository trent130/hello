import { cn } from "@/app/libs/utils";

export function Spinner({ className, label = "Loading" }: { className?: string; label?: string }) {
  return (
    <span role="status" className="inline-flex items-center gap-2">
      <span
        aria-hidden="true"
        className={cn(
          "h-5 w-5 animate-spin rounded-full border-2 border-current border-t-transparent motion-reduce:animate-none",
          className
        )}
      />
      <span className="sr-only">{label}</span>
    </span>
  );
}

export function Skeleton({
  className,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      aria-hidden="true"
      className={cn(
        "animate-pulse rounded-control bg-surface-muted motion-reduce:animate-none",
        className
      )}
      {...props}
    />
  );
}
