import { describe, expect, it } from "vitest";
import cases from "../../../tests/fixtures/money-cases.json";
import { invoiceTotals } from "./money";
import { inr } from "./types";

describe("invoice values agree with backend/database rounding", () => {
  for (const sample of cases) it(sample.name, () => {
    expect(invoiceTotals(sample.items, sample.tax_percent)).toEqual({ subtotal: sample.subtotal, tax: sample.tax, total: sample.total });
  });
  it("formats signed amounts and rejects non-finite display values", () => {
    expect(inr(1.005)).toBe("₹1.01");
    expect(inr(-1.005)).toBe("-₹1.01");
    expect(inr(123456.78)).toBe("₹1,23,456.78");
    expect(inr(NaN)).toBe("Unavailable");
  });
});
