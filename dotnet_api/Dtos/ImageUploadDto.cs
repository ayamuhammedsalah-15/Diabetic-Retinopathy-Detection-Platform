using System.ComponentModel.DataAnnotations;

namespace EyeDiseaseAPI.Dtos
{
    public class ImageUploadDto
    {
        [Required]
        public string ImageData { get; set; } = string.Empty; // Base64 encoded image
        
        [Required]
        public string FileName { get; set; } = string.Empty;
        
        public string? CaptureDevice { get; set; }
        
        public DateTime? DateCaptured { get; set; }
    }
    
    public class ImageResponseDto
    {
        public int ImageId { get; set; }
        public string ImagePath { get; set; } = string.Empty;
        public DateTime DateCaptured { get; set; }
        public string? CaptureDevice { get; set; }
        public int PatientId { get; set; }
    }
}
