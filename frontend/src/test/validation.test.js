import { describe, expect, it, vi } from 'vitest';
import { formDefinitions } from '../forms/fields';
import { normalizeValues, validate } from '../utils/validation';

describe('record input integrity', () => {
  it('requires identity and validates email without changing input', () => {
    const values = { first_name: '  ', last_name: '', email: 'invalid', phone: '555-0100' };
    expect(validate(formDefinitions.owner.fields, values)).toMatchObject({
      first_name: 'First name is required.',
      last_name: 'Last name is required.',
      email: 'Enter a valid email address.',
    });
    expect(values.phone).toBe('555-0100');
  });
  it.each(['-1', '0', '1000', 'NaN', 'Infinity'])('rejects invalid weight %s', (weight) => {
    expect(
      validate(formDefinitions.pet.fields, { weight_lbs: weight }).weight_lbs,
    ).toBeDefined();
  });
  it('accepts a measured weight and leaves an empty weight unknown', () => {
    expect(
      validate(formDefinitions.pet.fields, { weight_lbs: '12.34' }).weight_lbs,
    ).toBeUndefined();
    expect(
      normalizeValues({ weight_lbs: '' }, [
        { name: 'weight_lbs', type: 'number' },
      ]),
    ).toEqual({ weight_lbs: null });
  });
  it.each(['2026-02-30', '3000-01-01', 'not-a-date'])(
    'rejects impossible or future birth date %s',
    (date) => {
      expect(
        validate(formDefinitions.pet.fields, { date_of_birth: date })
          .date_of_birth,
      ).toBeDefined();
    },
  );
  it('checks confirmation without trimming passwords', () => {
    expect(
      validate(formDefinitions.registration.fields, {
        password: 'abc ',
        confirm_password: 'abc',
      }).confirm_password,
    ).toBe('Passwords must match.');
  });
  it('accepts today as a birth date before local noon', () => {
    vi.useFakeTimers();
    try {
      vi.setSystemTime(new Date(2026, 11, 3, 8));
      expect(validate(formDefinitions.pet.fields, { date_of_birth: '2026-12-03' }).date_of_birth).toBeUndefined();
    } finally {
      vi.useRealTimers();
    }
  });
  it('requires descriptions for recorded medical findings', () => {
    expect(
      validate(formDefinitions.pet.fields, {
        allergies_state: 'recorded',
        allergies: '  ',
      }).allergies,
    ).toBeDefined();
    const result = normalizeValues(
      {
        allergies_state: 'unknown',
        allergies: 'old input',
        chronic_conditions_state: 'absent',
        procedures_state: 'recorded',
        procedures: 'Surgery',
      },
      formDefinitions.pet.fields,
    );
    expect(result.critical).toEqual({
      allergies: { state: 'unknown', text: null },
      chronic_conditions: { state: 'absent', text: null },
      procedures: { state: 'recorded', text: 'Surgery' },
    });
  });
  it('requires visit relationships and rejects unsupported image types', () => {
    const errors = validate(formDefinitions.visit.fields, {});
    expect(errors).toHaveProperty('pet_id');
    expect(errors).toHaveProperty('clinic_id');
    expect(errors).not.toHaveProperty('clinician_id');
    expect(errors).toHaveProperty('status');
    expect(
      validate(formDefinitions.pet.fields, { photo: { type: 'image/svg+xml' } })
        .photo,
    ).toBeDefined();
  });
});
