import { useState } from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { Field } from '../components/ui';
import { formDefinitions } from '../forms/fields';
import { formatPhone } from '../utils/phone';

function PhoneInput({ kind = 'owner', name = 'phone', initialValue = '' }) {
  const field = formDefinitions[kind].fields.find((item) => item.name === name);
  const [value, setValue] = useState(initialValue);
  return <Field field={field} value={value} onChange={(_name, next) => setValue(next)} />;
}

describe('telephone formatting', () => {
  it('MR9 formats equivalent national inputs identically and idempotently', () => {
    const source = formatPhone('2695550100');
    expect(source).toBe('(269) 555-0100');
    for (const variant of ['269.555.0100', '  (269) 555-0100  ', '269-555 0100', source]) {
      expect(formatPhone(variant)).toBe(source);
    }
  });

  it('MR10 typing then backspacing one digit restores the value across separator boundaries', async () => {
    const user = userEvent.setup();
    render(<PhoneInput />);
    const phone = screen.getByRole('textbox', { name: 'Phone' });

    for (const [digits, before, after] of [
      ['269', '(269', '(269) 5'],
      ['269555', '(269) 555', '(269) 555-5'],
    ]) {
      await user.clear(phone);
      await user.type(phone, digits);
      expect(phone).toHaveValue(before);
      await user.keyboard('5');
      expect(phone).toHaveValue(after);
      await user.keyboard('{Backspace}');
      expect(phone).toHaveValue(before);
    }
  });

  it('moves the caret past generated punctuation on Backspace and can clear the whole number', async () => {
    const user = userEvent.setup();
    render(<PhoneInput initialValue="2695550100" />);
    const phone = screen.getByRole('textbox');
    await user.click(phone);
    phone.setSelectionRange(6, 6);
    await user.keyboard('{Backspace}');
    expect(phone).toHaveValue('(269) 555-0100');
    expect(phone.selectionStart).toBe(4);
    await user.keyboard('{Backspace}');
    expect(phone).toHaveValue('(265) 550-100');
    expect(phone.selectionStart).toBe(3);
    await user.keyboard('{End}{Backspace>9/}');
    expect(phone).toHaveValue('');
  });

  it.each([
    ['+12695550100', '+1 (269) 555-0100'],
    ['12695550100', '1 (269) 555-0100'],
    ['+1', '+1'],
    ['+39 02 123456', '+39 02 123456'],
    ['+44 20 7946 0958', '+44 20 7946 0958'],
    ['26955501009', '26955501009'],
    ['2695550100x', '2695550100x'],
    ['2695550100 ext 2', '2695550100 ext 2'],
  ])('formats or preserves %s as %s', (input, expected) => {
    expect(formatPhone(input)).toBe(expected);
  });

  it.each([
    ['owner', 'emergency_contact_phone', '+44 20 7946 0958', '+44 20 7946 0958'],
    ['clinic', 'phone', '2695550100', '(269) 555-0100'],
  ])('applies the telephone input behavior to %s %s', async (kind, name, input, expected) => {
    const user = userEvent.setup();
    render(<PhoneInput kind={kind} name={name} />);
    const phone = screen.getByRole('textbox');
    await user.click(phone);
    await user.paste(input);
    expect(phone).toHaveValue(expected);
  });
});
