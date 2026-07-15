using EyeDiseaseAPI.Dtos;

namespace EyeDiseaseAPI.Services
{
    public interface IImageService
    {
        Task<ImageResponseDto?> UploadImageAsync(int patientId, ImageUploadDto request);
        Task<List<ImageResponseDto>> GetPatientImagesAsync(int patientId);
        Task<ImageResponseDto?> GetImageByIdAsync(int imageId);
        Task<bool> DeleteImageAsync(int imageId);
    }
}
