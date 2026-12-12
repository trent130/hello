import Image, { type StaticImageData } from "next/image";
import Spot1 from "../../Public/Image/spot1.webp";
import Spot2 from "../../Public/Image/spot2.webp";
import Spot3 from "../../Public/Image/spot3.webp";
import { Button } from "./Button";

const images: Record<number, StaticImageData> = {
  1: Spot1,
  2: Spot2,
  3: Spot3,
};

export interface ServiceCardProps {
  title: string;
  description: string;
  buttonText: string;
  onClick: () => void;
  imageNumber: number;
  /** Sheet designation for this pathway, e.g. "A-01". */
  reference: string;
}

/**
 * A pathway tile drawn as a numbered sheet of the same drawing set, so the
 * three paths read as parts of one document.
 */
export function ServiceCard({
  title,
  description,
  buttonText,
  onClick,
  imageNumber,
  reference,
}: ServiceCardProps) {
  return (
    <article className="flex h-full flex-col overflow-hidden rounded-sheet border border-border bg-surface">
      <div className="relative h-40 w-full border-b border-border bg-surface-muted">
        <Image
          src={images[imageNumber] ?? Spot1}
          alt=""
          width={320}
          height={320}
          className="h-full w-full object-cover"
        />
        <span className="absolute left-3 top-3 rounded-control bg-surface px-2 py-0.5 font-mono text-2xs uppercase tracking-stamp text-brand">
          {reference}
        </span>
      </div>
      <div className="flex flex-1 flex-col p-5">
        <h2 className="font-display text-xl font-semibold text-foreground">{title}</h2>
        <p className="mt-2 flex-1 text-sm leading-relaxed text-muted-foreground">
          {description}
        </p>
        <Button variant="link" onClick={onClick} className="mt-4 self-start px-0">
          {buttonText}
        </Button>
      </div>
    </article>
  );
}
