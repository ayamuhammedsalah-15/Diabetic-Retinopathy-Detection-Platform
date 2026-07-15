using System.ComponentModel.DataAnnotations;
using System.ComponentModel.DataAnnotations.Schema;

namespace EyeDiseaseAPI.Models
{
    public class AiGrading
    {
        [Key]
        public int AiGradingId { get; set; }
        
        [Required]
        [StringLength(50)]
        public string DrGrade { get; set; } = string.Empty;
        
        [Range(0, 1)]
        public decimal ConfidenceScore { get; set; }
        
        public DateTime GradingDate { get; set; } = DateTime.UtcNow;
        
        [Required]
        public int ImageId { get; set; }
        
        [Required]
        public int ModelId { get; set; }
        
        public string? AdditionalInfo { get; set; }
        
        public DateTime CreatedAt { get; set; } = DateTime.UtcNow;
        public DateTime UpdatedAt { get; set; } = DateTime.UtcNow;
        
        // Navigation properties
        [ForeignKey("ImageId")]
        public virtual RetinalImage RetinalImage { get; set; } = null!;
        
        [ForeignKey("ModelId")]
        public virtual AiModel AiModel { get; set; } = null!;
    }
}
