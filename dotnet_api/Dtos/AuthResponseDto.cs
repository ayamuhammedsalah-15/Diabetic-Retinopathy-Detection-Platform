namespace EyeDiseaseAPI.Dtos
{
    public class AuthResponseDto
    {
        public string Token { get; set; } = string.Empty;
        public PatientDto Patient { get; set; } = null!;
    }
}
