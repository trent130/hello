import type { NextRequest } from "next/server";
import { proxyToBackend } from "@/app/libs/backendProxy";

const handler = (request: NextRequest) => proxyToBackend(request);

export {
  handler as GET,
  handler as POST,
  handler as PUT,
  handler as PATCH,
  handler as DELETE,
  handler as OPTIONS,
  handler as HEAD,
};
