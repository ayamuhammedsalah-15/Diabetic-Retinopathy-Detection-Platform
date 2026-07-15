using Microsoft.EntityFrameworkCore;
using Microsoft.IdentityModel.Tokens;
using System.IdentityModel.Tokens.Jwt;
using System.Security.Claims;
using System.Text;
using EyeDiseaseAPI.Data;
using EyeDiseaseAPI.Dtos;
using EyeDiseaseAPI.Models;

namespace EyeDiseaseAPI.Services
{
    public class AuthService : IAuthService
    {
        private readonly EyeDiseaseDbContext _context;
        private readonly IConfiguration _configuration;

        public AuthService(EyeDiseaseDbContext context, IConfiguration configuration)
        {
            _context = context;
            _configuration = configuration;
        }

        public async Task<AuthResponseDto?> RegisterAsync(RegisterRequestDto request)
        {
            // Check if patient already exists
            var existingPatient = await _context.Patients
                .FirstOrDefaultAsync(p => p.Email == request.Email);
            
            if (existingPatient != null)
                return null;

            // Hash password (in production, use proper password hashing)
            var hashedPassword = BCrypt.Net.BCrypt.HashPassword(request.Password);

            var patient = new Patient
            {
                FirstName = request.FirstName,
                LastName = request.LastName,
                Email = request.Email,
                Password = hashedPassword,
                Gender = request.Gender,
                DateOfBirth = request.DateOfBirth,
                ContactInfo = request.ContactInfo,
                MedicalHistory = request.MedicalHistory,
                EyeCenter = request.EyeCenter,
                CreatedAt = DateTime.UtcNow,
                UpdatedAt = DateTime.UtcNow
            };

            _context.Patients.Add(patient);
            await _context.SaveChangesAsync();

            var token = GenerateJwtToken(patient);
            
            return new AuthResponseDto
            {
                Token = token,
                Patient = new PatientDto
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
                }
            };
        }

        public async Task<AuthResponseDto?> LoginAsync(LoginRequestDto request)
        {
            var patient = await _context.Patients
                .FirstOrDefaultAsync(p => p.Email == request.Email);

            if (patient == null || !BCrypt.Net.BCrypt.Verify(request.Password, patient.Password))
                return null;

            var token = GenerateJwtToken(patient);
            
            return new AuthResponseDto
            {
                Token = token,
                Patient = new PatientDto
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
                }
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
                Notes = patient.Notes
            };
        }

        public string GenerateJwtToken(Patient patient)
        {
            var jwtSettings = _configuration.GetSection("JwtSettings");
            var key = Encoding.ASCII.GetBytes(jwtSettings["Key"]!);

            var claims = new[]
            {
                new Claim(ClaimTypes.NameIdentifier, patient.PatientId.ToString()),
                new Claim(ClaimTypes.Email, patient.Email),
                new Claim(ClaimTypes.Name, $"{patient.FirstName} {patient.LastName}"),
                new Claim("patient_id", patient.PatientId.ToString())
            };

            var tokenDescriptor = new SecurityTokenDescriptor
            {
                Subject = new ClaimsIdentity(claims),
                Expires = DateTime.UtcNow.AddDays(7),
                Issuer = jwtSettings["Issuer"],
                Audience = jwtSettings["Audience"],
                SigningCredentials = new SigningCredentials(new SymmetricSecurityKey(key), SecurityAlgorithms.HmacSha256Signature)
            };

            var tokenHandler = new JwtSecurityTokenHandler();
            var token = tokenHandler.CreateToken(tokenDescriptor);

            return tokenHandler.WriteToken(token);
        }
    }
}
