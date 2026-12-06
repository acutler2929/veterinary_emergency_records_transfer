import { useState } from 'react';
import { useLocation } from 'react-router-dom';
import UpcomingVisitClinic from '../components/UpcomingVisitClinic';
import { useWorkspace } from '../context/WorkspaceContext';
import useDashboard from '../hooks/useDashboard';
import useResource from '../hooks/useResource';
import { lookupText, ownerLabel, petLabel } from '../utils/labels';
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
    title: 'Pet owners',
    description: 'Contact profiles maintained by your veterinary team.',
    singular: 'Owner',
    create: '/owners/new',
    headers: ['Owner', 'Contact', 'Owner ID', ''],
    empty: 'No owner profiles available',
    searchFirst: 'Type an owner name, email, phone or address.',
  },
  pets: {
    title: 'Pet records',
    description: 'Find an authorized patient and open the medical record.',
    singular: 'Pet',
    create: '/pets/new',
    headers: ['Patient', 'Owner', 'Species / breed', ''],
    empty: 'No pet records available',
    searchFirst: 'Type a pet name, owner name or microchip ID.',
  },
  visits: {
    title: 'Visits',
    description: 'Upcoming encounters and clinical documentation.',
    singular: 'Visit',
    create: '/visits/new',
    headers: ['Patient', 'Date / time', 'Status', ''],
    empty: 'No visits available',
    searchFirst: 'Type a pet name or visit number.',
  },
  clinics: {
    title: 'Veterinary Clinics',
    description: 'Authorized clinic information and contact details.',
    headers: ['Clinic', 'Address', 'Phone', ''],
    empty: 'No clinics available',
  },
};

export default function Directory({ kind }) {
  const { api, can, hasClinicScope } = useWorkspace();
  const location = useLocation();
  const definition = directories[kind];
  const [query, setQuery] = useState('');
  const search = query.trim().toLowerCase();
  const petDirectory = kind === 'owners' || kind === 'pets';
  const hasUpcomingDefault = petDirectory && hasClinicScope;
  const showUpcoming = hasUpcomingDefault && !search;
  const waiting = !showUpcoming && !search && Boolean(definition.searchFirst);
  const dashboard = useDashboard(hasUpcomingDefault);
  const directory = useResource(showUpcoming ? null : api[kind]);
  const resource = showUpcoming ? dashboard : directory;
  const rows = showUpcoming
    ? dashboard.data?.[`upcoming_${kind}`] || []
    : (waiting ? [] : directory.data || []).filter((item) => !search || lookupText(item).includes(search));
  function cells(item) {
    if (kind === 'owners')
      return (
        <>
          <td>
            <strong>{item.name}</strong>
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
            <strong>{item.name}</strong>
          </td>
          <td>
            <Value>{item.owner_name}</Value>
          </td>
          <td>
            <Value>{item.species}</Value>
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
              <Value>{item.status}</Value>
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
        {petDirectory && <UpcomingVisitClinic />}
        {definition.create && can(`${kind}_create`) && (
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
          label={`Search ${definition.title.toLowerCase()}`}
        />
        {waiting && resource.data ? (
          <EmptyState title={`Search ${definition.title.toLowerCase()}`}>
            {definition.searchFirst}
          </EmptyState>
        ) : rows.length ? (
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
          <EmptyState title={showUpcoming && !dashboard.data?.upcoming_visits?.length
            ? 'No upcoming visits'
            : search ? 'No matching records' : definition.empty}
          >
            {showUpcoming
              ? 'Search to find an existing record.'
              : 'Try another search, or return when authorized records are available.'}
          </EmptyState>
        )}
        <p className="table-note">
          Search covers loaded authorized records. The backend must provide
          filtering and pagination for larger lists.
        </p>
      </Card>
    </>
  );
}
