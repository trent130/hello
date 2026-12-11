"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import { useSearchParams, usePathname, useRouter } from "next/navigation";
import { useDebounce } from "@uidotdev/usehooks";
import { Search as SearchIcon } from "lucide-react";

function SearchInput() {
  const searchParams = useSearchParams();
  const pathname = usePathname();
  const { replace } = useRouter();
  const [term, setTerm] = useState(searchParams.get("query")?.toString() ?? "");
  const debouncedTerm = useDebounce(term, 300);
  const lastApplied = useRef(term);

  useEffect(() => {
    if (debouncedTerm === lastApplied.current) return;
    lastApplied.current = debouncedTerm;

    const params = new URLSearchParams(searchParams);
    if (debouncedTerm) {
      params.set("query", debouncedTerm);
    } else {
      params.delete("query");
    }
    replace(`${pathname}?${params.toString()}`);
  }, [debouncedTerm, pathname, replace, searchParams]);

  return (
    <div className="relative flex flex-1 flex-shrink-0">
      <label htmlFor="search" className="sr-only">
        Search
      </label>
      <input
        id="search"
        className="peer block w-full rounded-md border border-gray-200 py-[9px] pl-10 text-sm outline-none placeholder:text-gray-500 focus:outline focus:outline-2 focus:outline-gray-400"
        placeholder="Search..."
        value={term}
        onChange={(event) => setTerm(event.target.value)}
      />
      <SearchIcon className="absolute left-3 top-1/2 h-[18px] w-[18px] -translate-y-1/2 text-gray-500 peer-focus:text-gray-900" />
    </div>
  );
}

export default function Search() {
  return (
    <Suspense fallback={<div className="h-10 flex-1 rounded-md bg-gray-100" />}>
      <SearchInput />
    </Suspense>
  );
}
