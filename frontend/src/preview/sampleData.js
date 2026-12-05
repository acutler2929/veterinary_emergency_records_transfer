// Fictional read-only UI fixtures. These never authenticate a user or reach Django.
const owner = {
  id: 'sample-owner',
  name: 'Alex Morgan',
  first_name: 'Alex',
  last_name: 'Morgan',
  email: 'alex@example.test',
  phone: '555-0104',
  address: 'Sample address',
  emergency_contact_name: '',
  emergency_contact_phone: '',
  notes: '',
  permissions: {},
};
const medication = {
  id: 'sample-medication',
  pet_id: 'sample-pet',
  visit_id: 'sample-visit',
  name: 'Sample prescription',
  directions: 'Demonstration directions only',
  status: 'Sample active',
  active: true,
  permissions: {},
};
// The read-only preview uses its own list so it works without signing in.
const sampleMedications = [
  'Rimadyl', 'Apoquel', 'Cerenia', 'Clavamox', 'Phenobarbital', 'Simparica', 'Galliprant',
].map((name) => ({ id: name.toLowerCase(), name, clinical_attention: 'NOT_REVIEWED' }));
const visit = {
  id: 'sample-visit',
  pet_id: 'sample-pet',
  pet_name: 'Mochi',
  clinic_id: 'sample-clinic',
  clinician_id: 'sample-clinician',
  clinic_name: 'Sample Veterinary Clinic',
  clinician_name: 'Sample provider',
  occurred_at: '2026-10-12T09:30:00-04:00',
  status: 'Sample scheduled',
  presenting_concern: 'Demonstration encounter',
  examination_findings: '',
  diagnostic_results: '',
  assessment: '',
  treatment: '',
  follow_up: '',
  notes: '',
  author: 'Sample provider',
  updated_at: '2026-10-09T12:00:00-04:00',
  permissions: {},
};
const pet = {
  id: 'sample-pet',
  name: 'Mochi',
  species: 'Dog',
  adopted: true,
  breed: 'Corgi',
  date_of_birth: '2022-05-14',
  weight_lbs: 24.5,
  owner_id: owner.id,
  owner_name: owner.name,
  owner_first_name: owner.first_name,
  owner_last_name: owner.last_name,
  owner_phone: owner.phone,
  sex: 'female',
  sex_label: 'Female',
  reproductive_status: 'spayed',
  reproductive_status_label: 'Spayed',
  color_markings: 'Tan and white',
  microchip_id: null,
  notes: 'Fictional record for interface review. Do not use for treatment.',
  permissions: {},
  critical: {
    allergies: { state: 'recorded', text: 'Sample allergy entry' },
    chronic_conditions: { state: 'unknown', text: '' },
    procedures: { state: 'absent', text: '' },
    medications: { state: 'recorded', text: '' },
  },
  visits: [visit],
  medications: [medication],
};
const clinic = {
  id: 'sample-clinic',
  name: 'Sample Veterinary Clinic',
  address: '120 Example Avenue, Kalamazoo, MI',
  phone: '555-0100',
  permissions: {},
};
const secondPet = {
  id: 'sample-cat',
  name: 'Juniper',
  species: 'Cat',
  owner_id: owner.id,
  owner_name: owner.name,
  owner_first_name: owner.first_name,
  owner_last_name: owner.last_name,
  owner_phone: owner.phone,
  notes: 'Another fictional pet associated with the same owner.',
  permissions: {},
};
const pets = [pet, secondPet];
const upcomingVisits = [visit];
const recentRecords = [pet];
owner.pets = pets;
function detail(item, id) {
  if (!item || item.id !== id)
    return Promise.reject(new Error('This sample record was not found.'));
  return Promise.resolve(item);
}
function readOnly() {
  return Promise.reject(
    new Error('Sample preview is read-only. Nothing was saved.'),
  );
}
export const sampleApi = {
  dashboard: async () => ({
    patients: pets,
    upcoming_visits: upcomingVisits,
    upcoming_visit_count: upcomingVisits.length,
    recent_records: recentRecords,
    recent_record_count: recentRecords.length,
    owners: [owner],
  }),
  owners: async () => [owner],
  owner: (id) => detail(owner, id),
  pets: async () => pets,
  pet: (id) => detail(pets.find((item) => item.id === id), id),
  clinics: async () => [clinic],
  clinic: (id) => detail(clinic, id),
  visits: async () => [visit],
  visit: (id) => detail(visit, id),
  medication: (id) => detail(medication, id),
  searchMedications: async (query, { exact = false } = {}) => {
    const term = query.toLowerCase();
    return sampleMedications.filter(({ id }) => exact ? id === term : id.includes(term));
  },
  options: async () => ({
    owners: [owner],
    pets,
    clinics: [clinic],
    visit_assignment: {
      clinic_id: clinic.id, clinic_name: clinic.name,
      clinician_id: visit.clinician_id, clinician_name: visit.clinician_name,
    },
    visits: [{ id: visit.id, name: 'Sample encounter' }],
    clinicians: [],
    visit_statuses: [],
    medication_statuses: [],
    // Fictional preview choices only; live choices still require the backend.
    species: [{ value: 'Dog', label: 'Dog' }, { value: 'Cat', label: 'Cat' }],
    sex: [{ value: 'male', label: 'Male' }, { value: 'female', label: 'Female' }, { value: 'unknown', label: 'Unknown' }],
    reproductive_statuses: [
      { value: 'intact', label: 'Intact' }, { value: 'neutered', label: 'Neutered' },
      { value: 'spayed', label: 'Spayed' }, { value: 'unknown', label: 'Unknown' },
    ],
  }),
  saveOwner: readOnly,
  savePet: readOnly,
  saveVisit: readOnly,
  saveClinic: readOnly,
  saveMedication: readOnly,
};
