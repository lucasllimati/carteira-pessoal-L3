import { describe, expect, it } from "vitest";

import { formatBytes, MAX_RECEIPT_BYTES, receiptError } from "./receipts";

describe("receiptError", () => {
  it("recusa vazio e acima de 2 MB e aceita o resto", () => {
    expect(receiptError({ size: 0 })).toBe("O arquivo está vazio.");
    expect(receiptError({ size: MAX_RECEIPT_BYTES + 1 })).toMatch(/2 MB/);
    expect(receiptError({ size: MAX_RECEIPT_BYTES })).toBeNull();
  });
});

describe("formatBytes", () => {
  it("mostra bytes, KB e MB com uma casa", () => {
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(1536)).toBe("1,5 KB");
    expect(formatBytes(MAX_RECEIPT_BYTES)).toBe("2,0 MB");
  });
});
