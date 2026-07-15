using System.ComponentModel.DataAnnotations;

namespace EyeDiseaseAPI.Models
{
    public class AiModel
    {
        [Key]
        public int ModelId { get; set; }
        
        [Required]
        [StringLength(255)]
        public string ModelName { get; set; } = string.Empty;
        
        [Required]
        [StringLength(50)]
        public string Version { get; set; } = string.Empty;
        
        [StringLength(255)]
        public string? Developer { get; set; }
        
        public string? TrainingDataSource { get; set; }
        
        public decimal? Accuracy { get; set; }
        
        public DateTime? LastUpdated { get; set; }
        
        public string? Algorithm { get; set; }
        
        public bool IsActive { get; set; } = true;
        
        public DateTime CreatedAt { get; set; } = DateTime.UtcNow;
        public DateTime UpdatedAt { get; set; } = DateTime.UtcNow;
        
        // Navigation properties
        public virtual ICollection<AiGrading> AiGrades { get; set; } = new List<AiGrading>();
    }
}
