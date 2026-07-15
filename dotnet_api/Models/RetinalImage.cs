using System.ComponentModel.DataAnnotations;
using System.ComponentModel.DataAnnotations.Schema;

namespace EyeDiseaseAPI.Models
{
    public class RetinalImage
    {
        [Key]
        public int ImageId { get; set; }
        
        [Required]
        [StringLength(255)]
        public string ImagePath { get; set; } = string.Empty;
        
        public DateTime DateCaptured { get; set; } = DateTime.UtcNow;
        
        [Required]
        public int PatientId { get; set; }
        
        [StringLength(255)]
        public string? CaptureDevice { get; set; }
        
        public string? ImageData { get; set; } // Base64 encoded image data
        
        public DateTime CreatedAt { get; set; } = DateTime.UtcNow;
        public DateTime UpdatedAt { get; set; } = DateTime.UtcNow;
        
        // Navigation properties
        [ForeignKey("PatientId")]
        public virtual Patient Patient { get; set; } = null!;
        
        public virtual ICollection<AiGrading> AiGrades { get; set; } = new List<AiGrading>();
    }
}
