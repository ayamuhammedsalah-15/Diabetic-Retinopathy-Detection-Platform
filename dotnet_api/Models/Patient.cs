using System.ComponentModel.DataAnnotations;

namespace EyeDiseaseAPI.Models
{
    public partial class Patient
    {
        [Key]
        public int PatientId { get; set; }
        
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
        [StringLength(255)]
        public string Password { get; set; } = string.Empty;
        
        [StringLength(10)]
        public string? Gender { get; set; }
        
        public DateTime? DateOfBirth { get; set; }
        
        [StringLength(255)]
        public string? ContactInfo { get; set; }
        
        public string? MedicalHistory { get; set; }
        
        [StringLength(255)]
        public string? EyeCenter { get; set; }
        
        public string? Notes { get; set; }
        
        public DateTime CreatedAt { get; set; } = DateTime.UtcNow;
        public DateTime UpdatedAt { get; set; } = DateTime.UtcNow;
        
        // Navigation properties
        public virtual ICollection<RetinalImage> RetinalImages { get; set; } = new List<RetinalImage>();
        public virtual ICollection<AiGrading> AiGrades { get; set; } = new List<AiGrading>();
    }
}
