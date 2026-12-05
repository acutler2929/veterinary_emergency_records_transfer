import { useEffect, useRef, useState } from 'react';
import { lookupText } from '../utils/labels';

export default function PetCombobox({ inputAttributes, pets, value, onSelect }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState(null);
  const [activeIndex, setActiveIndex] = useState(-1);
  const activeOption = useRef(null);
  const listId = `${inputAttributes.id}-options`;
  const selected = pets.find((pet) => String(pet.id) === String(value));
  const term = query?.trim().toLowerCase() ?? '';
  const matches = pets.filter((pet) => lookupText(pet).includes(term));
  const active = open ? matches[activeIndex] : undefined;

  useEffect(() => {
    activeOption.current?.scrollIntoView?.({ block: 'nearest' });
  }, [active]);

  function close() {
    setOpen(false);
    setActiveIndex(-1);
  }

  function select(pet) {
    onSelect(String(pet.id));
    setQuery(null);
    close();
  }

  function handleKeyDown(event) {
    if (event.nativeEvent.isComposing) return;
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      const next = event.key === 'ArrowDown' ? activeIndex + 1
        : activeIndex === -1 ? matches.length - 1 : activeIndex - 1;
      setActiveIndex(matches.length ? Math.min(matches.length - 1, Math.max(0, next)) : -1);
      setOpen(true);
    } else if (open && event.key === 'Enter') {
      event.preventDefault();
      if (active) select(active);
      else close();
    } else if (open && event.key === 'Escape') {
      event.preventDefault();
      close();
    }
  }

  return (
    <div className="record-combobox">
      <input
        {...inputAttributes}
        type="text"
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={open}
        aria-controls={open ? listId : undefined}
        aria-activedescendant={active ? `${listId}-${active.id}` : undefined}
        autoComplete="off"
        placeholder="Search pets"
        value={query ?? selected?.label ?? ''}
        onFocus={(event) => {
          event.currentTarget.select();
          setOpen(true);
        }}
        onClick={(event) => {
          if (query === null) event.currentTarget.select();
          setOpen(true);
        }}
        onChange={(event) => {
          setQuery(event.target.value);
          setActiveIndex(0);
          setOpen(true);
          onSelect('');
        }}
        onKeyDown={handleKeyDown}
        onBlur={close}
      />
      <svg className="record-combobox-chevron" width="16" height="16" viewBox="0 0 24 24" aria-hidden="true">
        <path d="m6 9 6 6 6-6" fill="none" stroke="currentColor" strokeWidth="2" />
      </svg>
      {open && (
        <div className="record-combobox-options">
          {/* Keep focus in the input until the selected row is saved to the form. */}
          <ul id={listId} role="listbox" aria-label="Pets" onMouseDown={(event) => event.preventDefault()}>
            {matches.map((pet) => (
              <li
                id={`${listId}-${pet.id}`}
                key={pet.id}
                ref={active?.id === pet.id ? activeOption : null}
                role="option"
                aria-selected={active ? active.id === pet.id : selected?.id === pet.id}
                onClick={() => select(pet)}
              >
                {pet.label} <small>Patient ID {pet.id}</small>
              </li>
            ))}
          </ul>
          {!matches.length && <p role="status">No pets found</p>}
        </div>
      )}
    </div>
  );
}
