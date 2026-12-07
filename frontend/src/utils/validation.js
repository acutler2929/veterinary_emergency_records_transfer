// The server refuses larger photos too (ADR-0048).
export const MAX_PHOTO_BYTES = 10 * 1024 * 1024;

export function isDog(species) {
  return typeof species === 'string' && species.trim().toLowerCase() === 'dog';
}

export function validReproductiveStatus(sex, status) {
  return !status || status === 'intact' || status === 'unknown' ||
    (sex === 'male' && status === 'neutered') ||
    (sex === 'female' && status === 'spayed');
}

export function validate(fields, values) {
  const errors = {};
  for (const field of fields) {
    if (field.when && !field.when(values)) continue;
    const value = values[field.name];
    if (field.type === 'checkbox') {
      if (field.required && value !== true)
        errors[field.name] = `${field.label} is required.`;
      else if (value !== undefined && value !== null && typeof value !== 'boolean')
        errors[field.name] = 'Choose a checkbox value.';
      continue;
    }
    const text = typeof value === 'string' ? value.trim() : value;
    if (
      field.required &&
      (text === '' || text === null || text === undefined)
    ) {
      errors[field.name] = `${field.label} is required.`;
      continue;
    }
    if (text === '' || text === null || text === undefined) continue;
    if (field.type === 'email' && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(text))
      errors[field.name] = 'Enter a valid email address.';
    if (field.type === 'number') {
      const number = Number(text);
      const minimum = field.min ?? 0;
      if (!Number.isFinite(number) || number < minimum)
        errors[field.name] = `Enter a number of ${minimum} or greater.`;
      else if (field.max !== undefined && number > field.max)
        errors[field.name] = `Enter a number of ${field.max} or less.`;
    }
    if (field.name === 'confirm_password' && value !== values.password)
      errors[field.name] = 'Passwords must match.';
    if (field.type === 'date' || field.type === 'datetime-local') {
      const date = new Date(field.type === 'date' ? `${text}T12:00:00` : text);
      const parts = text.slice(0, 10).split('-').map(Number);
      if (
        Number.isNaN(date.getTime()) ||
        date.getFullYear() !== parts[0] ||
        date.getMonth() + 1 !== parts[1] ||
        date.getDate() !== parts[2]
      )
        errors[field.name] = 'Enter a valid date.';
      else if (field.name === 'date_of_birth') {
        const endOfToday = new Date();
        endOfToday.setHours(23, 59, 59, 999);
        if (date > endOfToday) errors[field.name] = 'Date of birth cannot be in the future.';
      }
    }
    if (
      field.type === 'file' &&
      !['image/jpeg', 'image/png', 'image/webp'].includes(value.type)
    )
      errors[field.name] = 'Choose a JPEG, PNG, or WebP image.';
    else if (field.type === 'file' && value.size > MAX_PHOTO_BYTES)
      errors[field.name] = 'Choose a photo of 10 MB or less.';
  }
  for (const key of ['allergies', 'chronic_conditions', 'procedures']) {
    if (values[`${key}_state`] === 'recorded' && !values[key]?.trim())
      errors[key] = 'Describe the recorded finding.';
  }
  return errors;
}

export function normalizeValues(values, fields) {
  const result = {};
  for (const field of fields) {
    let value = values[field.name];
    if (field.type === 'checkbox') {
      result[field.name] = (!field.when || field.when(values)) && value === true;
      continue;
    }
    if (typeof value === 'string' && field.type !== 'password')
      value = value.trim();
    if (value === '' || value === undefined) value = null;
    if (field.type === 'number' && value !== null) value = Number(value);
    result[field.name] = value;
  }
  if (result.occurred_at)
    result.occurred_at = new Date(result.occurred_at).toISOString();
  if (fields.some((field) => field.name === 'allergies_state')) {
    result.critical = {};
    for (const key of ['allergies', 'chronic_conditions', 'procedures']) {
      result.critical[key] = {
        state: values[`${key}_state`] || 'unknown',
        text: values[`${key}_state`] === 'recorded' ? values[key].trim() : null,
      };
      delete result[key];
      delete result[`${key}_state`];
    }
  }
  return result;
}
