using Microsoft.EntityFrameworkCore;
using EyeDiseaseAPI.Models;

namespace EyeDiseaseAPI.Data
{
    public class EyeDiseaseDbContext : DbContext
    {
        public EyeDiseaseDbContext(DbContextOptions<EyeDiseaseDbContext> options) : base(options)
        {
        }

        public DbSet<Patient> Patients { get; set; }
        public DbSet<RetinalImage> RetinalImages { get; set; }
        public DbSet<AiModel> AiModels { get; set; }
        public DbSet<AiGrading> AiGrades { get; set; }

        protected override void OnModelCreating(ModelBuilder modelBuilder)
        {
            base.OnModelCreating(modelBuilder);

            // Configure Patient
            modelBuilder.Entity<Patient>(entity =>
            {
                entity.HasKey(e => e.PatientId);
                entity.Property(e => e.Email).IsRequired().HasMaxLength(100);
                entity.Property(e => e.FirstName).IsRequired().HasMaxLength(100);
                entity.Property(e => e.LastName).IsRequired().HasMaxLength(100);
                entity.HasIndex(e => e.Email).IsUnique();
            });

            // Configure RetinalImage
            modelBuilder.Entity<RetinalImage>(entity =>
            {
                entity.HasKey(e => e.ImageId);
                entity.Property(e => e.ImagePath).IsRequired().HasMaxLength(255);
                entity.HasOne(e => e.Patient)
                      .WithMany(p => p.RetinalImages)
                      .HasForeignKey(e => e.PatientId)
                      .OnDelete(DeleteBehavior.Cascade);
            });

            // Configure AiModel
            modelBuilder.Entity<AiModel>(entity =>
            {
                entity.HasKey(e => e.ModelId);
                entity.Property(e => e.ModelName).IsRequired().HasMaxLength(255);
                entity.Property(e => e.Version).IsRequired().HasMaxLength(50);
            });

            // Configure AiGrading
            modelBuilder.Entity<AiGrading>(entity =>
            {
                entity.HasKey(e => e.AiGradingId);
                entity.Property(e => e.DrGrade).IsRequired().HasMaxLength(50);
                entity.Property(e => e.ConfidenceScore).HasPrecision(5, 2);
                entity.HasOne(e => e.RetinalImage)
                      .WithMany(i => i.AiGrades)
                      .HasForeignKey(e => e.ImageId)
                      .OnDelete(DeleteBehavior.Cascade);
                entity.HasOne(e => e.AiModel)
                      .WithMany(m => m.AiGrades)
                      .HasForeignKey(e => e.ModelId)
                      .OnDelete(DeleteBehavior.Restrict);
            });

            // Seed initial AI model
            modelBuilder.Entity<AiModel>().HasData(
                new AiModel
                {
                    ModelId = 1,
                    ModelName = "Retinal DR Detection Model",
                    Version = "1.0.0",
                    Developer = "Eye Disease AI Team",
                    TrainingDataSource = "Kaggle Diabetic Retinopathy Dataset",
                    Accuracy = 93.8m,
                    LastUpdated = DateTime.UtcNow,
                    Algorithm = "Convolutional Neural Network (CNN)",
                    IsActive = true
                });
        }
    }
}
