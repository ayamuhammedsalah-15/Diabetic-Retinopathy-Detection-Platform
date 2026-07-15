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
    public class PatientController : ControllerBase
    {
        private readonly IPatientService _patientService;

        public PatientController(IPatientService patientService)
        {
            _patientService = patientService;
        }

        [HttpGet("{id}")]
        public async Task<IActionResult> GetPatient(int id)
        {
            // Verify user can only access their own data
            var userId = User.FindFirst(ClaimTypes.NameIdentifier)?.Value;
            if (userId != id.ToString())
                return Forbid();

            var patient = await _patientService.GetPatientByIdAsync(id);
            
            if (patient == null)
                return NotFound();

            return Ok(patient);
        }

        [HttpPut("{id}")]
        public async Task<IActionResult> UpdatePatient(int id, [FromBody] RegisterRequestDto request)
        {
            // Verify user can only update their own data
            var userId = User.FindFirst(ClaimTypes.NameIdentifier)?.Value;
            if (userId != id.ToString())
                return Forbid();

            if (!ModelState.IsValid)
                return BadRequest(ModelState);

            var patient = await _patientService.UpdatePatientAsync(id, request);
            
            if (patient == null)
                return NotFound();

            return Ok(patient);
        }

        [HttpDelete("{id}")]
        public async Task<IActionResult> DeletePatient(int id)
        {
            // Verify user can only delete their own data
            var userId = User.FindFirst(ClaimTypes.NameIdentifier)?.Value;
            if (userId != id.ToString())
                return Forbid();

            var result = await _patientService.DeletePatientAsync(id);
            
            if (!result)
                return NotFound();

            return NoContent();
        }
    }
}
