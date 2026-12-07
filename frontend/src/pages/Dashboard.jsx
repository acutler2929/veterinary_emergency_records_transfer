import { useState } from 'react';
import { useAuth } from '../context/AuthContext';
import { useWorkspace } from '../context/WorkspaceContext';
import UpcomingVisitClinic from '../components/UpcomingVisitClinic';
import useDashboard from '../hooks/useDashboard';
import useResource from '../hooks/useResource';
import { lookupText, ownerLabel, petLabel, petOwner } from '../utils/labels';
import { formatPhone } from '../utils/phone';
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

function Banner() {
  return (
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
  );
}

// Signed in: "Welcome, <name>" with the person's clinic under it. The sample preview keeps the generic heading.
function welcomeTitle(user) {
  return user?.name ? `Welcome, ${user.name}` : 'Dashboard';
}

function welcomeClinic(user) {
  if (!user) return 'Welcome to VERT';
  if (user.clinic_name) return user.clinic_name;
  return user.role === 'admin' ? 'All clinics' : undefined;
}

export default function Dashboard() {
  const auth = useAuth();
  const { preview } = useWorkspace();
  if (!preview && auth?.enrollmentStatus === 'pending') {
    return (
      <>
        <PageHeading className="dashboard-heading" title={welcomeTitle(auth?.user)} />
        <Notice>Your provider request is awaiting approval. Contact your clinic administrator about your access.</Notice>
      </>
    );
  }
  // Pet owners get their own page: their pets and those pets' upcoming visits.
  if (!preview && auth?.user?.role === 'pet_owner') return <OwnerDashboard key={auth.user.id} />;
  return <RecordsDashboard key={preview ? 'preview' : auth?.user?.id} />;
}

// The owner's own contact details, with Edit (they may change them).
function MyInformation({ ownerId }) {
  const { api } = useWorkspace();
  const resource = useResource(api.owner, ownerId);
  const me = resource.data;
  const rows = me
    ? [
        ['Name', [me.first_name, me.last_name].filter(Boolean).join(' ')],
        ['Phone', me.phone && formatPhone(me.phone)],
        ['Email', me.email],
        ['Address', me.address],
        ['Emergency contact', [me.emergency_contact_name, me.emergency_contact_phone && formatPhone(me.emergency_contact_phone)].filter(Boolean).join(' · ')],
      ]
    : [];
  return (
    <Card
      title="My Information"
      className="owner-info"
      action={me?.permissions?.update && (
        <RecordLink to={`/owners/${ownerId}/edit`} className="text-link">
          Edit
        </RecordLink>
      )}
    >
      {resource.error ? (
        <p className="muted">Your details could not be loaded. Refresh to try again.</p>
      ) : me && (
        <dl className="owner-info-list">
          {rows.map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value || 'Not recorded'}</dd>
            </div>
          ))}
        </dl>
      )}
    </Card>
  );
}

function familyLine(pets) {
  const names = pets.map((pet) => pet.name).filter(Boolean);
  if (!names.length) return undefined;
  return `Care for the whole family, ${new Intl.ListFormat('en', { type: 'conjunction' }).format(names)}`;
}

function OwnerDashboard() {
  const auth = useAuth();
  const { api } = useWorkspace();
  const resource = useResource(api.dashboard);
  const data = resource.data;
  const pets = data?.patients || [];
  // Two columns: the banner above their pets, and their own details above their pets' upcoming visits.
  return (
    <>
      <PageHeading className="dashboard-heading" title={welcomeTitle(auth?.user)} description={familyLine(pets)} />
      <ResourceState resource={resource} />
      <div className="dashboard-grid owner-dashboard">
        <Banner />
        {auth?.user?.owner_id ? <MyInformation ownerId={auth.user.owner_id} /> : <div />}
        <div className="stack">
          <Card
            title="My Pets"
            action={
              <RecordLink to="/pets" className="text-link">
                All Records <Icon name="arrow" size={16} />
              </RecordLink>
            }
          >
            {!data ? null : pets.length ? (
              <div className="owner-pets">
                {pets.map((pet) => (
                  <RecordLink key={pet.id} to={`/pets/${pet.id}`} className="owner-pet-card">
                    <span className="owner-pet-photo">
                      {pet.photo_url ? (
                        <img src={pet.photo_url} alt="" />
                      ) : (
                        <Icon name="paw" size={40} />
                      )}
                    </span>
                    <span className="owner-pet-text">
                      <strong>{pet.name}</strong>
                      <span>{[pet.species_label || pet.species, pet.breed].filter(Boolean).join(' · ')}</span>
                      <span>{[pet.age_label, pet.sex_label !== 'Unknown' && pet.sex_label].filter(Boolean).join(' · ')}</span>
                      <span className="text-link">
                        View record <Icon name="arrow" size={16} />
                      </span>
                    </span>
                  </RecordLink>
                ))}
              </div>
            ) : (
              <EmptyState title="No pets on your account yet">
                Your clinic adds your pets to your account. Contact them if a pet is missing.
              </EmptyState>
            )}
          </Card>
        </div>
        <div className="stack">
          <Card
            title="Upcoming Visits"
            action={
              <RecordLink to="/visits" className="text-link">
                View All
              </RecordLink>
            }
          >
            {!data ? null : data.upcoming_visits?.length ? (
              data.upcoming_visits.slice(0, 5).map((visit) => (
                <RecordLink to={`/visits/${visit.id}`} className="visit-card" key={visit.id}>
                  <span className="badge">{visit.status_label || visit.status}</span>
                  <h3>{visit.pet_name}</h3>
                  <p>
                    <DateValue value={visit.occurred_at} />
                  </p>
                  <small>{[visit.clinician_name, visit.clinic_name].filter(Boolean).join(' · ')}</small>
                </RecordLink>
              ))
            ) : (
              <EmptyState title="No upcoming visits">Your pets have no visits scheduled.</EmptyState>
            )}
          </Card>
        </div>
      </div>
    </>
  );
}

function RecordsDashboard() {
  const auth = useAuth();
  const { can, preview } = useWorkspace();
  const user = preview ? null : auth?.user;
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
      <PageHeading className="dashboard-heading" title={welcomeTitle(user)} description={welcomeClinic(user)}>
        <UpcomingVisitClinic />
        {can('visits_create') && (
          <RecordLink className="button" to="/visits/new">
            <Icon name="plus" />
            Create Visit
          </RecordLink>
        )}
      </PageHeading>
      <Banner />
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
