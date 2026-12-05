import { useEffect, useRef, useState } from 'react';
import { useWorkspace } from '../context/WorkspaceContext';

const attentionIcons = {
  HIGH_ATTENTION: {
    label: 'High Clinical Attention',
    path: 'M12 3 2 21h20L12 3ZM12 9v5m0 3v.1',
  },
  ADDITIONAL_REVIEW: {
    label: 'Additional Review',
    path: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM12 7v6m0 4v.1',
  },
  ROUTINE: {
    label: 'Routine',
    path: 'm5 12 4 4L19 6',
  },
  NOT_REVIEWED: {
    label: 'Not Reviewed',
    path: 'M8.5 8a3.5 3.5 0 1 1 5.5 2.9c-1.4 1-2 1.6-2 3.1m0 4v.1',
  },
};

function ClinicalAttention({ attention }) {
  if (!attention) return <span className="clinical-attention" aria-hidden="true" />;
  const { label, path } = attentionIcons[attention];
  return (
    <span
      className="clinical-attention"
      data-attention={attention}
      role="img"
      aria-label={label}
      title={label}
    >
      <svg
        width="22"
        height="22"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        <path d={path} />
      </svg>
    </span>
  );
}

export default function MedicationCombobox({ inputAttributes, value, onSelect, recordedAttention }) {
  const { api: { searchMedications } } = useWorkspace();
  const [popup, setPopup] = useState(null);
  const [response, setResponse] = useState(null);
  const [selection, setSelection] = useState(null);
  const activeOption = useRef(null);
  const listId = `${inputAttributes.id}-options`;
  const open = popup !== null;
  const query = popup?.query?.trim() ?? '';
  const currentResponse = response?.query === query ? response : null;
  const matches = currentResponse?.results ?? [];
  const active = popup ? matches[popup.activeIndex] : undefined;
  const chosen = selection?.name === value ? selection : null;
  // Use Not Reviewed if the catalog has no classification we recognize.
  const classification = chosen?.clinical_attention || recordedAttention;
  const attention = value && (Object.hasOwn(attentionIcons, classification) ? classification : 'NOT_REVIEWED');

  // Wait for a pause in typing and cancel the old search when the query changes.
  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const result = await searchMedications(query, {
          signal: controller.signal,
          includeStatus: true,
        });
        if (!controller.signal.aborted) {
          const { results, warning } = Array.isArray(result) ? { results: result } : result;
          setResponse({ query, results, warning });
        }
      } catch (error) {
        if (!controller.signal.aborted) setResponse({ query, error: error.message });
      }
    }, query ? 180 : 0);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [open, query, searchMedications]);

  useEffect(() => {
    activeOption.current?.scrollIntoView?.({ block: 'nearest' });
  }, [active]);

  function close() {
    setPopup(null);
    setResponse(null);
  }

  function select(medication) {
    setSelection(medication);
    onSelect(medication.name, medication.id);
    close();
  }

  function newSearch() {
    return { initialName: value, initialSelection: chosen, query: null, activeIndex: -1 };
  }

  function handleKeyDown(event) {
    if (event.nativeEvent.isComposing) return;
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault();
      const direction = event.key === 'ArrowDown' ? 1 : -1;
      const index = popup?.activeIndex ?? -1;
      const nextIndex = index === -1 && direction === -1 ? matches.length - 1 : index + direction;
      setPopup({
        ...(popup ?? newSearch()),
        activeIndex: matches.length ? Math.min(matches.length - 1, Math.max(0, nextIndex)) : 0,
      });
    } else if (popup && event.key === 'Enter') {
      event.preventDefault();
      if (active) select(active);
      else close();
    } else if (popup && event.key === 'Escape') {
      event.preventDefault();
      setSelection(popup.initialSelection);
      onSelect(popup.initialName, popup.initialSelection?.id);
      close();
    }
  }

  return (
    <div className="medication-control">
      <div className="record-combobox">
        <input
          {...inputAttributes}
          type="text"
          role="combobox"
          aria-autocomplete="list"
          aria-expanded={open}
          aria-controls={popup ? listId : undefined}
          aria-activedescendant={active ? `${listId}-${active.id}` : undefined}
          autoComplete="off"
          spellCheck={false}
          maxLength={150}
          placeholder="Search medications"
          value={popup?.query ?? value}
          onFocus={(event) => event.currentTarget.select()}
          onClick={(event) => {
            if (!popup) {
              event.currentTarget.select();
              setPopup(newSearch());
            }
          }}
          onChange={(event) => {
            if (event.target.value.trim() !== query) setResponse(null);
            setPopup({ ...(popup ?? newSearch()), query: event.target.value, activeIndex: 0 });
            setSelection(null);
            onSelect(event.target.value, null);
          }}
          onKeyDown={handleKeyDown}
          onBlur={close}
        />
        <svg className="record-combobox-chevron" width="16" height="16" viewBox="0 0 24 24" aria-hidden="true">
          <path d="m6 9 6 6 6-6" fill="none" stroke="currentColor" strokeWidth="2" />
        </svg>
        {popup && (
          <div className="record-combobox-options">
            {/* Keep focus in the input so clicking a result can finish before the list closes. */}
            <ul
              id={listId}
              role="listbox"
              aria-label="Medications"
              aria-busy={!currentResponse}
              onMouseDown={(event) => event.preventDefault()}
            >
              {matches.map((medication) => (
                <li
                  id={`${listId}-${medication.id}`}
                  key={medication.id}
                  ref={active === medication ? activeOption : null}
                  role="option"
                  aria-selected={active ? active === medication : chosen?.id === medication.id}
                  onClick={() => select(medication)}
                >
                  {medication.name}
                  {/* Show the application number when two results have the same name. */}
                  {medication.fda_application_number &&
                    matches.some((other) => other.id !== medication.id && other.name === medication.name) && (
                      <small>FDA application {medication.fda_application_number}</small>
                    )}
                </li>
              ))}
            </ul>
            {!currentResponse && <p role="status">Loading medications…</p>}
            {currentResponse?.error && (
              <p role="status">Could not load medications. {currentResponse.error}</p>
            )}
            {currentResponse?.warning && <p role="status">{currentResponse.warning}</p>}
            {currentResponse?.results?.length === 0 && (
              <p role="status">
                {query.length < 2 ? 'Type at least two characters to search medications.' : 'No medications found'}
              </p>
            )}
          </div>
        )}
      </div>
      <ClinicalAttention attention={attention} />
    </div>
  );
}
