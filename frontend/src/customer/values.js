export function toPaise(value) {
  const text = String(value ?? '').trim();
  if (!text) return null;
  if (!/^\d+(\.\d{1,2})?$/.test(text)) throw new Error('Enter INR amounts with at most two decimal places.');
  const [rupees, fraction = ''] = text.split('.');
  const amount = BigInt(rupees) * 100n + BigInt(fraction.padEnd(2, '0'));
  if (amount > 2147483647n) throw new Error('The INR amount exceeds the supported range.');
  return Number(amount);
}

export function optionalNumber(value) {
  return value == null || String(value).trim() === '' ? null : Number(value);
}

export function optionalBoolean(value) {
  return value === '' || value == null ? null : value === 'true';
}

export function usageReset(value) {
  return new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'UTC' }).format(new Date(value));
}
