using EyeDiseaseAPI.Dtos;

namespace EyeDiseaseAPI.Services
{
    public interface IPatientService
    {
        Task<PatientDto?> GetPatientByIdAsync(int patientId);
        Task<PatientDto?> GetPatientByEmailAsync(string email);
        Task<PatientDto?> UpdatePatientAsync(int patientId, RegisterRequestDto request);
        Task<bool> DeletePatientAsync(int patientId);
    }
}
