using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Mvc;
using System.Security.Claims;
using EyeDiseaseAPI.Dtos;
using EyeDiseaseAPI.Services;

namespace EyeDiseaseAPI.Controllers
{
    [ApiController]
    [Route("api/[controller]")]
    [Authorize]
    public class AiController : ControllerBase
    {
        private readonly IAiService _aiService;
        private readonly IImageService _imageService;

        public AiController(IAiService aiService, IImageService imageService)
        {
            _aiService = aiService;
            _imageService = imageService;
        }

        [HttpPost("predict")]
        public async Task<IActionResult> Predict([FromBody] AiPredictionRequestDto request)
        {
            if (!ModelState.IsValid)
                return BadRequest(ModelState);

            // Verify user owns the image
            var image = await _imageService.GetImageByIdAsync(request.ImageId);
            if (image == null)
                return NotFound(new { message = "Image not found" });

            var userId = User.FindFirst("patient_id")?.Value;
            if (userId != image.PatientId.ToString())
                return Forbid();

            var result = await _aiService.GetPredictionAsync(request);
            
            if (result == null)
                return BadRequest(new { message = "AI prediction failed" });

            return Ok(result);
        }

        [HttpGet("results/{patientId}")]
        public async Task<IActionResult> GetResults(int patientId)
        {
            // Verify user can only access their own results
            var userId = User.FindFirst("patient_id")?.Value;
            if (userId != patientId.ToString())
                return Forbid();

            // This would typically return all AI grading results for a patient
            // Implementation would depend on specific requirements
            return Ok(new { message = "Results endpoint - to be implemented" });
        }
    }
}
