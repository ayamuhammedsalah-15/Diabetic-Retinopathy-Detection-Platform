namespace EyeDiseaseAPI.Dtos
{
    public class AiPredictionRequestDto
    {
        public int ImageId { get; set; }
        public string ImageData { get; set; } = string.Empty; // Base64 encoded image
    }
    
    public class AiPredictionResponseDto
    {
        public string DrGrade { get; set; } = string.Empty;
        public decimal Confidence { get; set; }
        public int AiGradingId { get; set; }
        public DateTime GradingDate { get; set; }
    }
    
    public class AiServiceRequestDto
    {
        public string ImageData { get; set; } = string.Empty;
    }
    
    public class AiServiceResponseDto
    {
        public string DR_grade { get; set; } = string.Empty;
        public decimal confidence { get; set; }
    }
}
