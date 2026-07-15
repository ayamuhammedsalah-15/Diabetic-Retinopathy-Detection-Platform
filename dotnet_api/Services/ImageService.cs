using Microsoft.EntityFrameworkCore;
using EyeDiseaseAPI.Data;
using EyeDiseaseAPI.Dtos;
using EyeDiseaseAPI.Models;
using System.Text;

namespace EyeDiseaseAPI.Services
{
    public class ImageService : IImageService
    {
        private readonly EyeDiseaseDbContext _context;
        private readonly IWebHostEnvironment _environment;

        public ImageService(EyeDiseaseDbContext context, IWebHostEnvironment environment)
        {
            _context = context;
            _environment = environment;
        }

        public async Task<ImageResponseDto?> UploadImageAsync(int patientId, ImageUploadDto request)
        {
            // Verify patient exists
            var patient = await _context.Patients.FindAsync(patientId);
            if (patient == null)
                return null;

            // Create uploads directory if it doesn't exist
            var uploadsFolder = Path.Combine(_environment.ContentRootPath, "uploads", "images");
            Directory.CreateDirectory(uploadsFolder);

            // Generate unique filename
            var fileExtension = Path.GetExtension(request.FileName);
            var uniqueFileName = $"{Guid.NewGuid()}{fileExtension}";
            var filePath = Path.Combine(uploadsFolder, uniqueFileName);

            // Save base64 image to file
            try
            {
                var imageBytes = Convert.FromBase64String(request.ImageData);
                await File.WriteAllBytesAsync(filePath, imageBytes);
            }
            catch
            {
                return null;
            }

            // Create database record
            var retinalImage = new RetinalImage
            {
                ImagePath = filePath,
                DateCaptured = request.DateCaptured ?? DateTime.UtcNow,
                PatientId = patientId,
                CaptureDevice = request.CaptureDevice,
                ImageData = request.ImageData, // Store base64 for AI service
                CreatedAt = DateTime.UtcNow,
                UpdatedAt = DateTime.UtcNow
            };

            _context.RetinalImages.Add(retinalImage);
            await _context.SaveChangesAsync();

            return new ImageResponseDto
            {
                ImageId = retinalImage.ImageId,
                ImagePath = retinalImage.ImagePath,
                DateCaptured = retinalImage.DateCaptured,
                CaptureDevice = retinalImage.CaptureDevice,
                PatientId = retinalImage.PatientId
            };
        }

        public async Task<List<ImageResponseDto>> GetPatientImagesAsync(int patientId)
        {
            var images = await _context.RetinalImages
                .Where(i => i.PatientId == patientId)
                .OrderByDescending(i => i.DateCaptured)
                .ToListAsync();

            return images.Select(i => new ImageResponseDto
            {
                ImageId = i.ImageId,
                ImagePath = i.ImagePath,
                DateCaptured = i.DateCaptured,
                CaptureDevice = i.CaptureDevice,
                PatientId = i.PatientId
            }).ToList();
        }

        public async Task<ImageResponseDto?> GetImageByIdAsync(int imageId)
        {
            var image = await _context.RetinalImages
                .FirstOrDefaultAsync(i => i.ImageId == imageId);

            if (image == null)
                return null;

            return new ImageResponseDto
            {
                ImageId = image.ImageId,
                ImagePath = image.ImagePath,
                DateCaptured = image.DateCaptured,
                CaptureDevice = image.CaptureDevice,
                PatientId = image.PatientId
            };
        }

        public async Task<bool> DeleteImageAsync(int imageId)
        {
            var image = await _context.RetinalImages.FindAsync(imageId);
            if (image == null)
                return false;

            // Delete physical file
            try
            {
                if (File.Exists(image.ImagePath))
                {
                    File.Delete(image.ImagePath);
                }
            }
            catch
            {
                // Continue even if file deletion fails
            }

            _context.RetinalImages.Remove(image);
            await _context.SaveChangesAsync();

            return true;
        }
    }
}
