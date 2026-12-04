export function formatPhone(raw) {
  const text = String(raw ?? '');
  const start = text.trimStart();
  if (start === '+' || start === '+1') return text;
  if (start.startsWith('+') && !start.startsWith('+1')) return text;
  let digits = text.replace(/\D/g, '');
  if (digits.startsWith('1')) digits = digits.slice(1);
  digits = digits.slice(0, 10);
  if (digits.length === 0) return '';
  if (digits.length <= 3) return `(${digits}`;
  if (digits.length <= 6) return `(${digits.slice(0, 3)}) ${digits.slice(3)}`;
  return `(${digits.slice(0, 3)}) ${digits.slice(3, 6)}-${digits.slice(6)}`;
}