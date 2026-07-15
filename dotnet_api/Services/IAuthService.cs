using EyeDiseaseAPI.Dtos;
using EyeDiseaseAPI.Models;

namespace EyeDiseaseAPI.Services
{
    public interface IAuthService
    {
        Task<AuthResponseDto?> RegisterAsync(RegisterRequestDto request);
        Task<AuthResponseDto?> LoginAsync(LoginRequestDto request);
        Task<PatientDto?> GetPatientByEmailAsync(string email);
        string GenerateJwtToken(Patient patient);
    }
}
