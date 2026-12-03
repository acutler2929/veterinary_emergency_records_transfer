import { useId, useRef, useState } from 'react';

export default function AttachmentPicker({ label }) {
  const picker = useRef(null);
  const nextId = useRef(0);
  const hintId = useId();
  const [attachments, setAttachments] = useState([]);

  function addAttachments(event) {
    const added = Array.from(event.target.files, (file) => ({ id: nextId.current++, file }));
    setAttachments((current) => [...current, ...added]);
    event.target.value = '';
  }

  return (
    <div className="field-attachments">
      <input
        ref={picker}
        type="file"
        aria-label={`${label} attachments`}
        multiple
        hidden
        onChange={addAttachments}
      />
      <button
        type="button"
        className="button small secondary"
        aria-describedby={hintId}
        onClick={() => picker.current.click()}
      >
        Add attachment
      </button>
      <small id={hintId}>Selected files stay in this form. Uploads are pending.</small>
      {attachments.length > 0 && (
        <ul aria-label={`Files selected for ${label}`}>
          {attachments.map(({ id, file }) => (
            <li key={id}>
              <span>{file.name}</span>
              <button
                type="button"
                className="button small secondary"
                aria-label={`Remove ${file.name}`}
                onClick={() => setAttachments((current) => current.filter((item) => item.id !== id))}
              >
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
