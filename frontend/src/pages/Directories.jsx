import { useState } from 'react';
import { useLocation } from 'react-router-dom';
import { useWorkspace } from '../context/WorkspaceContext';
import useResource from '../hooks/useResource';
import { lookupText, ownerLabel, petLabel, petOwner } from '../utils/labels';
import {
  Card,
  DateValue,
  EmptyState,
  Icon,
  Notice,
  PageHeading,
  RecordLink,
  ResourceState,
  Search,
  Value,
} from '../components/ui';

const directories = {
  owners: {
    title: 'Pet Owners',
    description: 'Contact profiles maintained by your veterinary team.',
    singular: 'owner',
    create: '/owners/new',
    headers: ['Owner', 'Contact', 'Owner ID', ''],
    empty: 'No owner profiles available',
  },
  pets: {
    title: 'Pet Records',
    description: 'Find an authorized patient and open the medical record.',
    singular: 'pet',
    create: '/pets/new',
    headers: ['Patient', 'Owner', 'Species / breed', ''],
    empty: 'No pet records available',
  },
  visits: {
    title: 'Visits',
    description: 'Upcoming encounters and clinical documentation.',
    singular: 'visit',
    create: '/visits/new',
    headers: ['Patient', 'Date / time', 'Status', ''],
    empty: 'No visits available',
  },
  clinics: {
    title: 'Veterinary Clinics',
    description: 'Authorized clinic information and contact details.',
    singular: 'clinic',
    create: '/clinics/new',
    headers: ['Clinic', 'Address', 'Phone', ''],
    empty: 'No clinics available',
  },
};

export default function Directory({ kind }) {
  const { api, can, preview } = useWorkspace();
  const location = useLocation();
  const definition = directories[kind];
  const resource = useResource(api[kind]);
  const [query, setQuery] = useState('');
  const rows = (resource.data || []).filter((item) =>
    lookupText(item).includes(query.trim().toLowerCase()),
  );
  function cells(item) {
    if (kind === 'owners')
      return (
        <>
          <td>
            <strong>{ownerLabel(item)}</strong>
          </td>
          <td>
            <div>
              <Value>{item.email}</Value>
            </div>
            <small>
              <Value>{item.phone}</Value>
            </small>
          </td>
          <td>{item.id}</td>
        </>
      );
    if (kind === 'pets')
      return (
        <>
          <td>
            <strong>{petLabel(item)}</strong>
          </td>
          <td>
            {ownerLabel(petOwner(item))}
          </td>
          <td>
            <Value>{item.species_label || item.species}</Value>
            <small>
              <Value>{item.breed}</Value>
            </small>
          </td>
        </>
      );
    if (kind === 'visits')
      return (
        <>
          <td>
            <strong>
              <Value>{item.pet_name}</Value>
            </strong>
          </td>
          <td>
            <DateValue value={item.occurred_at} />
          </td>
          <td>
            <span className="badge">
              <Value>{item.status_label || item.status}</Value>
            </span>
          </td>
        </>
      );
    return (
      <>
        <td>
          <strong>{item.name}</strong>
          <small>Clinic ID: {item.id}</small>
        </td>
        <td>
          <Value>{item.address}</Value>
        </td>
        <td>
          <Value>{item.phone}</Value>
        </td>
      </>
    );
  }
  return (
    <>
      <PageHeading
        title={definition.title}
        description={definition.description}
      >
        {definition.create && can(`${kind}_create`) && (!preview || kind !== 'clinics') && (
          <RecordLink className="button" to={definition.create}>
            <Icon name="plus" />
            Create {definition.singular}
          </RecordLink>
        )}
      </PageHeading>
      {location.state?.archiveMessage && <Notice>{location.state.archiveMessage}</Notice>}
      <ResourceState resource={resource} />
      <Card>
        <Search
          value={query}
          onChange={setQuery}
          label={`Search loaded ${definition.title.toLowerCase()}`}
        />
        {rows.length ? (
          <div className="table-wrap">
            <table>
              <caption className="sr-only">{definition.title}</caption>
              <thead>
                <tr>
                  {definition.headers.map((name, i) => (
                    <th key={i} scope="col">
                      {name || <span className="sr-only">Actions</span>}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((item) => (
                  <tr key={item.id}>
                    {cells(item)}
                    <td>
                      <RecordLink
                        to={`/${kind}/${item.id}`}
                        className="text-link"
                      >
                        View{' '}
                        <span className="sr-only">
                          {kind === 'owners' ? ownerLabel(item)
                            : kind === 'pets' ? petLabel(item)
                              : item.name || item.pet_name}
                        </span>
                        <Icon name="arrow" size={16} />
                      </RecordLink>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : !resource.loading && !resource.error && (
          <EmptyState title={query ? 'No matching records' : definition.empty}>
            {query ? 'Try a different name or search term.' : 'No authorized records are available.'}
          </EmptyState>
        )}
      </Card>
    </>
  );
}
