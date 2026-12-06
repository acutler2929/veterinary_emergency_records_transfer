import { useState } from 'react';
import { useAuth } from '../context/AuthContext';
import { useWorkspace } from '../context/WorkspaceContext';
import UpcomingVisitClinic from '../components/UpcomingVisitClinic';
import useDashboard from '../hooks/useDashboard';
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
} from '../components/ui';

const actions = [
  ['owners_create', '/owners/new', 'owners', 'Create Owner', 'Start with a contact profile'],
  ['pets_create', '/pets/new', 'paw', 'Create Pet', 'Associate a pet with an owner'],
  ['visits_create', '/visits/new', 'visits', 'Create Visit', 'Open a clinical encounter'],
  ['clinics_read', '/clinics', 'clinics', 'Veterinary Clinics', 'Find clinic contact details'],
];

export default function Dashboard() {
  const auth = useAuth();
  const { preview } = useWorkspace();
  if (!preview && auth?.enrollmentStatus === 'pending') {
    return (
      <>
        <PageHeading title="Dashboard" description="Welcome to VERT" />
        <Notice>Your provider request is awaiting approval. Contact your clinic administrator about your access.</Notice>
      </>
    );
  }
  return <RecordsDashboard key={preview ? 'preview' : auth?.user?.id} />;
}

function RecordsDashboard() {
  const { can, preview } = useWorkspace();
  const resource = useDashboard();
  const [query, setQuery] = useState('');
  const data = resource.data;
  const patients = data?.patients || [];
  const quickActions = actions.filter(([permission]) => can(permission));
  // Nothing is listed until someone types; then pets and owners that match.
  const search = query.trim().toLowerCase();
  const showOwners = Boolean(search);
  const matches = search
    ? patients.filter((pet) =>
        lookupText(pet, petOwner(pet, data?.owners)).includes(search),
      )
    : [];
  const owners = (data?.owners || []).filter((owner) =>
    lookupText({
      ...owner,
      pets: [
        ...(owner.pets || []),
        ...patients.filter((pet) => String(pet.owner_id) === String(owner.id)),
      ],
    }).includes(query.trim().toLowerCase()),
  );
  return (
    <>
      <PageHeading title="Dashboard" description="Welcome to VERT">
        <UpcomingVisitClinic />
        {can('visits_create') && (
          <RecordLink className="button" to="/visits/new">
            <Icon name="plus" />
            Create Visit
          </RecordLink>
        )}
      </PageHeading>
      <section className="dashboard-banner">
        <div>
          <h2>
            Patients of all species
            <br />
            and all sizes.
          </h2>
          <p>
            Find owner profiles and critical medical information
            <br className="desktop-break" /> from one consistent workspace.
          </p>
        </div>
        <div className="banner-art" aria-hidden="true">
          <span>
            <Icon name="paw" size={64} />
          </span>
          <i className="art-cross">+</i>
        </div>
      </section>
      <ResourceState resource={resource} />
      <div className="stat-grid">
        {[
          ['Current patients', patients.length, 'paw'],
          ['Upcoming visits', data?.upcoming_visit_count, 'visits'],
        ].map(([label, count, icon]) => (
          <div className="stat-card" key={label}>
            <span className="stat-icon">
              <Icon name={icon} />
            </span>
            <div>
              <span className="stat-value">{data ? (count ?? '—') : '—'}</span>
              <p>{label}</p>
              <small>
                {data
                  ? preview
                    ? 'Sample data'
                    : 'Authorized records'
                  : resource.error ? 'Records unavailable' : 'Loading records'}
              </small>
            </div>
          </div>
        ))}
        {quickActions.length > 0 && (
          <nav className="quick-actions-bar" aria-label="Quick actions">
            {quickActions.map(([, to, icon, title]) => (
              <RecordLink to={to} key={to}>
                <Icon name={icon} size={17} />
                <span>{title}</span>
              </RecordLink>
            ))}
          </nav>
        )}
      </div>
      <div className="dashboard-grid">
        <div className="stack">
          <Card
            title="Patient & owner lookup"
            action={
              <RecordLink to="/pets" className="text-link">
                All Records <Icon name="arrow" size={16} />
              </RecordLink>
            }
          >
            <Search
              value={query}
              onChange={setQuery}
              label="Search loaded pets, owners, phone numbers, or microchip IDs"
            />
            {!data ? null : !search ? (
              <EmptyState title="Search for a patient or owner">
                Type a pet name, owner name, phone number or microchip ID.
              </EmptyState>
            ) : matches.length === 0 && owners.length === 0 ? (
              <EmptyState title="No matching profiles">
                {query.trim() ? 'Try a different name or search term.' : 'No authorized profiles are available.'}
              </EmptyState>
            ) : (
              <div className="record-list">
                {matches.map((pet) => (
                  <RecordLink
                    key={pet.id}
                    to={`/pets/${pet.id}`}
                    className="patient-row"
                  >
                    <span className="patient-avatar">
                      <Icon name="paw" size={23} />
                    </span>
                    <div>
                      <strong>{petLabel(pet, petOwner(pet, data?.owners))}</strong>
                      <p>
                        {pet.species_label || pet.species} · {pet.breed || 'Breed not recorded'}
                      </p>
                    </div>
                    <Icon name="arrow" size={16} />
                  </RecordLink>
                ))}
                {showOwners &&
                  owners.map((owner) => (
                    <RecordLink
                      key={owner.id}
                      to={`/owners/${owner.id}`}
                      className="patient-row"
                    >
                      <Icon name="owners" />
                      <div>
                        <strong>{ownerLabel(owner)}</strong>
                        <p>Owner profile</p>
                      </div>
                      <Icon name="arrow" size={16} />
                    </RecordLink>
                  ))}
              </div>
            )}
          </Card>
        </div>
        <div className="stack">
          <Card
            title="Upcoming visits"
            action={
              <RecordLink to="/visits" className="text-link">
                View All
              </RecordLink>
            }
          >
            {data?.upcoming_visits?.length ? (
              data.upcoming_visits.slice(0, 5).map((visit) => (
                <RecordLink
                  to={`/visits/${visit.id}`}
                  className="visit-card"
                  key={visit.id}
                >
                  <span className="badge">{visit.status_label || visit.status}</span>
                  <h3>{visit.pet_name}</h3>
                  <p>
                    <DateValue value={visit.occurred_at} />
                  </p>
                  <small>{visit.clinician_name}</small>
                </RecordLink>
              ))
            ) : data && (
              <EmptyState title="No upcoming visits available">
                No future visits are scheduled.
              </EmptyState>
            )}
          </Card>
        </div>
      </div>
    </>
  );
}
