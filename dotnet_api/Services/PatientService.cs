using Microsoft.EntityFrameworkCore;
using EyeDiseaseAPI.Data;
using EyeDiseaseAPI.Dtos;
using EyeDiseaseAPI.Models;

namespace EyeDiseaseAPI.Services
{
    public class PatientService : IPatientService
    {
        private readonly EyeDiseaseDbContext _context;

        public PatientService(EyeDiseaseDbContext context)
        {
            _context = context;
        }

        public async Task<PatientDto?> GetPatientByIdAsync(int patientId)
        {
            var patient = await _context.Patients
                .FirstOrDefaultAsync(p => p.PatientId == patientId);

            if (patient == null)
                return null;

            return new PatientDto
            {
                PatientId = patient.PatientId,
                FirstName = patient.FirstName,
                LastName = patient.LastName,
                Email = patient.Email,
                Gender = patient.Gender,
                DateOfBirth = patient.DateOfBirth,
                ContactInfo = patient.ContactInfo,
                MedicalHistory = patient.MedicalHistory,
                EyeCenter = patient.EyeCenter,
                Notes = patient.Notes
            };
        }

        public async Task<PatientDto?> GetPatientByEmailAsync(string email)
        {
            var patient = await _context.Patients
                .FirstOrDefaultAsync(p => p.Email == email);

            if (patient == null)
                return null;

            return new PatientDto
            {
                PatientId = patient.PatientId,
                FirstName = patient.FirstName,
                LastName = patient.LastName,
                Email = patient.Email,
                Gender = patient.Gender,
                DateOfBirth = patient.DateOfBirth,
                ContactInfo = patient.ContactInfo,
                MedicalHistory = patient.MedicalHistory,
                EyeCenter = patient.EyeCenter,
                Notes = patient.Notes,
                CreatedAt = patient.CreatedAt,
                UpdatedAt = patient.UpdatedAt
            };
        }

        public async Task<PatientDto?> UpdatePatientAsync(int patientId, RegisterRequestDto request)
        {
            var patient = await _context.Patients
                .FirstOrDefaultAsync(p => p.PatientId == patientId);

            if (patient == null)
                return null;

            patient.FirstName = request.FirstName;
            patient.LastName = request.LastName;
            patient.Gender = request.Gender;
            patient.DateOfBirth = request.DateOfBirth;
            patient.ContactInfo = request.ContactInfo;
            patient.MedicalHistory = request.MedicalHistory;
            patient.EyeCenter = request.EyeCenter;
            patient.UpdatedAt = DateTime.UtcNow;

            await _context.SaveChangesAsync();

            return new PatientDto
            {
                PatientId = patient.PatientId,
                FirstName = patient.FirstName,
                LastName = patient.LastName,
                Email = patient.Email,
                Gender = patient.Gender,
                DateOfBirth = patient.DateOfBirth,
                ContactInfo = patient.ContactInfo,
                MedicalHistory = patient.MedicalHistory,
                EyeCenter = patient.EyeCenter,
                Notes = patient.Notes
            };
        }

        public async Task<bool> DeletePatientAsync(int patientId)
        {
            var patient = await _context.Patients
                .FirstOrDefaultAsync(p => p.PatientId == patientId);

            if (patient == null)
                return false;

            _context.Patients.Remove(patient);
            await _context.SaveChangesAsync();

            return true;
        }
    }
}
