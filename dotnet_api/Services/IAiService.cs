using EyeDiseaseAPI.Dtos;

namespace EyeDiseaseAPI.Services
{
    public interface IAiService
    {
        Task<AiPredictionResponseDto?> GetPredictionAsync(AiPredictionRequestDto request);
        Task<AiServiceResponseDto?> CallAiModelAsync(AiServiceRequestDto request);
    }
}
