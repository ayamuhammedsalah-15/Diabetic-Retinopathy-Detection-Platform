namespace EyeDiseaseAPI.Dtos
{
    public class ImageUploadResponseDto
    {
        public int ImageId { get; set; }
        public string ImagePath { get; set; } = string.Empty;
        public string Message { get; set; } = string.Empty;
        public bool Success { get; set; }
        public DateTime DateCaptured { get; set; }
        public string? CaptureDevice { get; set; }
        public int PatientId { get; set; }
    }
}
