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
    public class ImageController : ControllerBase
    {
        private readonly IImageService _imageService;

        public ImageController(IImageService imageService)
        {
            _imageService = imageService;
        }

        [HttpPost("upload")]
        public async Task<IActionResult> UploadImage([FromBody] ImageUploadDto request)
        {
            if (!ModelState.IsValid)
                return BadRequest(ModelState);

            // Get patient ID from JWT token
            var patientIdClaim = User.FindFirst("patient_id")?.Value;
            if (patientIdClaim == null)
                return Unauthorized();

            var patientId = int.Parse(patientIdClaim);

            var result = await _imageService.UploadImageAsync(patientId, request);
            
            if (result == null)
                return BadRequest(new { message = "Failed to upload image" });

            return Ok(result);
        }

        [HttpGet("patient/{patientId}")]
        public async Task<IActionResult> GetPatientImages(int patientId)
        {
            // Verify user can only access their own images
            var userId = User.FindFirst("patient_id")?.Value;
            if (userId != patientId.ToString())
                return Forbid();

            var images = await _imageService.GetPatientImagesAsync(patientId);
            
            return Ok(images);
        }

        [HttpGet("{imageId}")]
        public async Task<IActionResult> GetImage(int imageId)
        {
            var image = await _imageService.GetImageByIdAsync(imageId);
            
            if (image == null)
                return NotFound();

            // Verify user can only access their own images
            var userId = User.FindFirst("patient_id")?.Value;
            if (userId != image.PatientId.ToString())
                return Forbid();

            return Ok(image);
        }

        [HttpDelete("{imageId}")]
        public async Task<IActionResult> DeleteImage(int imageId)
        {
            var image = await _imageService.GetImageByIdAsync(imageId);
            
            if (image == null)
                return NotFound();

            // Verify user can only delete their own images
            var userId = User.FindFirst("patient_id")?.Value;
            if (userId != image.PatientId.ToString())
                return Forbid();

            var result = await _imageService.DeleteImageAsync(imageId);
            
            if (!result)
                return BadRequest(new { message = "Failed to delete image" });

            return NoContent();
        }
    }
}
