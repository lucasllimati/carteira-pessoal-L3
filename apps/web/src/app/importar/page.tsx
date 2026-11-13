import type { Metadata } from "next";

import { ImportView } from "./import-view";

export const metadata: Metadata = { title: "Importar" };

export default function ImportarPage() {
  return <ImportView />;
}
