import { useWorkspace } from '../context/WorkspaceContext';
import { ResourceState } from './ui';

export default function UpcomingVisitClinic() {
  const { clinicOptions, upcomingClinicId, selectUpcomingClinic } = useWorkspace();
  if (clinicOptions?.error) return <ResourceState resource={clinicOptions} />;
  if (!clinicOptions?.data?.length) return null;
  return (
    <div className="field clinic-scope">
      <label htmlFor="upcoming-visit-clinic">Upcoming Visit Clinic</label>
      <select
        id="upcoming-visit-clinic"
        value={upcomingClinicId}
        onChange={(event) => selectUpcomingClinic(event.target.value)}
      >
        <option value="">All Clinics</option>
        {clinicOptions.data.map((clinic) => (
          <option key={clinic.id} value={clinic.id}>{clinic.name}</option>
        ))}
      </select>
    </div>
  );
}
