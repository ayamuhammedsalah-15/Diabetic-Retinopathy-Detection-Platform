using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Configuration;
using EyeDiseaseAPI.Data;
using EyeDiseaseAPI.Dtos;
using EyeDiseaseAPI.Models;
using System.Text;
using System.Text.Json;

namespace EyeDiseaseAPI.Services
{
    public class AiService : IAiService
    {
        private readonly EyeDiseaseDbContext _context;
        private readonly HttpClient _httpClient;
        private readonly IConfiguration _configuration;

        public AiService(EyeDiseaseDbContext context, HttpClient httpClient, IConfiguration configuration)
        {
            _context = context;
            _httpClient = httpClient;
            _configuration = configuration;
        }

        public async Task<AiPredictionResponseDto?> GetPredictionAsync(AiPredictionRequestDto request)
        {
            // Get the image
            var image = await _context.RetinalImages
                .FirstOrDefaultAsync(i => i.ImageId == request.ImageId);

            if (image == null)
                return null;

            // Call AI service
            var aiRequest = new AiServiceRequestDto
            {
                ImageData = request.ImageData
            };

            var aiResponse = await CallAiModelAsync(aiRequest);
            if (aiResponse == null)
                return null;

            // Get active AI model
            var aiModel = await _context.AiModels
                .FirstOrDefaultAsync(m => m.IsActive);

            if (aiModel == null)
                return null;

            // Save AI grading result
            var aiGrading = new AiGrading
            {
                DrGrade = aiResponse.DR_grade,
                ConfidenceScore = aiResponse.confidence,
                GradingDate = DateTime.UtcNow,
                ImageId = request.ImageId,
                ModelId = aiModel.ModelId,
                CreatedAt = DateTime.UtcNow,
                UpdatedAt = DateTime.UtcNow
            };

            _context.AiGrades.Add(aiGrading);
            await _context.SaveChangesAsync();

            return new AiPredictionResponseDto
            {
                DrGrade = aiGrading.DrGrade,
                Confidence = aiGrading.ConfidenceScore,
                AiGradingId = aiGrading.AiGradingId,
                GradingDate = aiGrading.GradingDate
            };
        }

        public async Task<AiServiceResponseDto?> CallAiModelAsync(AiServiceRequestDto request)
        {
            try
            {
                var aiServiceUrl = _configuration["AiServiceUrl"] ?? "http://localhost:8000";
                
                var content = new StringContent(
                    JsonSerializer.Serialize(request), 
                    Encoding.UTF8, 
                    "application/json");

                var response = await _httpClient.PostAsync($"{aiServiceUrl}/predict", content);
                
                if (!response.IsSuccessStatusCode)
                    return null;

                var responseContent = await response.Content.ReadAsStringAsync();
                var aiResponse = JsonSerializer.Deserialize<AiServiceResponseDto>(responseContent);
                
                return aiResponse;
            }
            catch
            {
                return null;
            }
        }
    }
}
