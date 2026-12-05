export function formatPhone(raw) {
  const text = String(raw ?? '');
  const start = text.trimStart();
  // Leave foreign numbers and invalid input available for server validation.
  if (start.startsWith('+') && !start.startsWith('+1')) return text;
  if (!/^\+?[0-9\s().-]*$/.test(start)) return text;

  const digits = start.replace(/\D/g, '');
  const prefix = start.startsWith('+1') ? '+1' : digits.startsWith('1') ? '1' : '';
  const national = prefix ? digits.slice(1) : digits;
  if (national.length > 10) return text;
  if (!national) return prefix;

  let formatted;
  if (national.length <= 3) formatted = `(${national}`;
  else if (national.length <= 6) formatted = `(${national.slice(0, 3)}) ${national.slice(3)}`;
  else formatted = `(${national.slice(0, 3)}) ${national.slice(3, 6)}-${national.slice(6)}`;
  return prefix ? `${prefix} ${formatted}` : formatted;
}
