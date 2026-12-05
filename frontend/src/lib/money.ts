// Decimal fractions and integer paise match PostgreSQL numeric HALF_UP rounding.
function fraction(value: number): [bigint, bigint] {
  if (!Number.isFinite(value)) throw new Error("Money must be finite");
  const [coefficient, exponent = "0"] = String(value).toLowerCase().split("e");
  const negative = coefficient.startsWith("-");
  const [whole, digits = ""] = coefficient.replace(/^[+-]/, "").split(".");
  const scale = digits.length - Number(exponent);
  const numerator = BigInt(whole + digits) * (negative ? -1n : 1n);
  return scale < 0 ? [numerator * 10n ** BigInt(-scale), 1n] : [numerator, 10n ** BigInt(scale)];
}

function divide(numerator: bigint, denominator: bigint): bigint {
  const sign = numerator < 0n ? -1n : 1n;
  const positive = numerator * sign;
  return sign * ((positive * 2n + denominator) / (denominator * 2n));
}

export function linePaise(price: number, quantity: number): bigint {
  if (!Number.isSafeInteger(quantity) || quantity < 0) throw new Error("Quantity must be a non-negative integer");
  const [value, scale] = fraction(price);
  return divide(value * BigInt(quantity) * 100n, scale);
}

export function invoiceTotals(lines: { price: number; qty: number }[], taxPercent: number) {
  const subtotalPaise = lines.reduce((total, line) => total + linePaise(line.price, line.qty), 0n);
  const [rate, scale] = fraction(taxPercent);
  const taxPaise = divide(subtotalPaise * rate, scale * 100n);
  return { subtotal: Number(subtotalPaise) / 100, tax: Number(taxPaise) / 100, total: Number(subtotalPaise + taxPaise) / 100 };
}
