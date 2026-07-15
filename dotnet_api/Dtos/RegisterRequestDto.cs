using System.ComponentModel.DataAnnotations;

namespace EyeDiseaseAPI.Dtos
{
    public class RegisterRequestDto
    {
        [Required]
        [StringLength(100)]
        public string FirstName { get; set; } = string.Empty;
        
        [Required]
        [StringLength(100)]
        public string LastName { get; set; } = string.Empty;
        
        [Required]
        [EmailAddress]
        [StringLength(100)]
        public string Email { get; set; } = string.Empty;
        
        [Required]
        [StringLength(255, MinimumLength = 6)]
        public string Password { get; set; } = string.Empty;
        
        [StringLength(10)]
        public string? Gender { get; set; }
        
        public DateTime? DateOfBirth { get; set; }
        
        [StringLength(255)]
        public string? ContactInfo { get; set; }
        
        public string? MedicalHistory { get; set; }
        
        [StringLength(255)]
        public string? EyeCenter { get; set; }
    }
}
