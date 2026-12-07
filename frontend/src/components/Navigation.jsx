import { useRef, useState } from 'react';
import { NavLink } from 'react-router-dom';
import { Icon } from './ui';

const navigation = [
  { id: 'dashboard', to: '/', icon: 'dashboard', label: 'Dashboard' },
  { id: 'owners', to: '/owners', icon: 'owners', label: 'Pet Owners' },
  { id: 'pets', to: '/pets', icon: 'paw', label: 'Pet Records' },
  { id: 'visits', to: '/visits', icon: 'visits', label: 'Visits' },
  { id: 'clinics', to: '/clinics', icon: 'clinics', label: 'Veterinary Clinics' },
];

function loadOrder(key) {
  const defaults = navigation.map((item) => item.id);
  try {
    const saved = key ? JSON.parse(localStorage.getItem(key)) : null;
    if (Array.isArray(saved)) {
      const known = saved.filter((id) => defaults.includes(id));
      return [...new Set([...known, ...defaults])];
    }
  } catch {
    // Browser storage may be blocked or contain an invalid preference.
  }
  return defaults;
}

// `overrides` changes an item for this person, e.g. a pet owner's "Pet Owners" becomes "My account".
export default function Navigation({ prefix, storageKey, permissions, onNavigate, overrides = {} }) {
  const item = (id) => ({ ...navigation.find((entry) => entry.id === id), ...overrides[id] });
  const [order, setOrder] = useState(() => loadOrder(storageKey));
  const [announcement, setAnnouncement] = useState('');
  const dragged = useRef(null);
  const visibleOrder = order.filter((id) => id === 'dashboard' || permissions[`${id}_read`] !== false);

  function move(id, targetId) {
    const next = order.filter((item) => item !== id);
    next.splice(order.indexOf(targetId), 0, id);
    setOrder(next);
    const { label } = item(id);
    let message = `${label} moved to position ${visibleOrder.indexOf(targetId) + 1} of ${visibleOrder.length}.`;
    try {
      // Only stable menu IDs are stored, under this browser's user preference.
      if (storageKey) localStorage.setItem(storageKey, JSON.stringify(next));
    } catch {
      message += ' Browser storage is unavailable; this order will last until reload.';
    }
    setAnnouncement(message);
  }

  return (
    <>
      <nav aria-label="Main navigation">
        {visibleOrder.map((id) => {
          const { to, icon, label } = item(id);
          return (
            <div
              className="nav-item"
              key={id}
              onDragOver={(event) => {
                if (dragged.current) {
                  event.preventDefault();
                  event.dataTransfer.dropEffect = 'move';
                }
              }}
              onDrop={(event) => {
                event.preventDefault();
                if (dragged.current && dragged.current !== id)
                  move(dragged.current, id);
                dragged.current = null;
              }}
            >
              <button
                type="button"
                className="nav-drag"
                draggable
                aria-label={`Drag ${label} to reorder`}
                title={`Drag ${label} to reorder`}
                onDragStart={(event) => {
                  dragged.current = id;
                  event.dataTransfer.effectAllowed = 'move';
                  event.dataTransfer.setData('text/plain', id);
                }}
                onDragEnd={() => {
                  dragged.current = null;
                }}
              >
                <span aria-hidden="true">⠿</span>
              </button>
              <NavLink
                to={`${prefix}${to}`}
                end={to === '/'}
                draggable={false}
                onClick={(event) => {
                  if (dragged.current) event.preventDefault();
                  else onNavigate();
                }}
              >
                <Icon name={icon} />
                {label}
              </NavLink>
            </div>
          );
        })}
      </nav>
      <p role="status" className="sr-only">{announcement}</p>
    </>
  );
}
