import { describe, expect, it, vi } from "vitest";

import { ApiError } from "./api";
import { whenFree } from "./when-free";

describe("whenFree", () => {
  it("tenta de novo enquanto a leitura anterior ocupa a vez", async () => {
    const read = vi
      .fn()
      .mockRejectedValueOnce(new ApiError("ocupado", null, 429))
      .mockResolvedValue("pronto");

    await expect(whenFree(read, 0)).resolves.toBe("pronto");
    expect(read).toHaveBeenCalledTimes(2);
  });

  it("desiste depois de quatro tentativas, e na hora com outro erro", async () => {
    const busy = vi.fn().mockRejectedValue(new ApiError("ocupado", null, 429));
    const broken = vi.fn().mockRejectedValue(new ApiError("data inválida", null, 422));

    await expect(whenFree(busy, 0)).rejects.toThrow("ocupado");
    await expect(whenFree(broken, 0)).rejects.toThrow("data inválida");
    expect([busy.mock.calls.length, broken.mock.calls.length]).toEqual([4, 1]);
  });
});
