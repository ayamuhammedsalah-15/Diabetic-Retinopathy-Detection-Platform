using System.ComponentModel.DataAnnotations;
using System.ComponentModel.DataAnnotations.Schema;
using Microsoft.EntityFrameworkCore;

namespace EyeDiseaseAPI.Models
{
    public class RefreshToken
    {
        [Key]
        public int Id { get; set; }
        
        [Required]
        [StringLength(1000)]
        public string Token { get; set; } = string.Empty;
        
        [Required]
        public int PatientId { get; set; }
        
        [Required]
        public DateTime ExpiresAt { get; set; }
        
        [Required]
        public DateTime CreatedAt { get; set; }
        
        [Required]
        public bool IsRevoked { get; set; }
        
        public DateTime? RevokedAt { get; set; }
        
        public string? RevokedByIp { get; set; }
        
        // Navigation property
        [ForeignKey("PatientId")]
        public virtual Patient Patient { get; set; } = null!;
    }

    // Extended Patient model with security fields
    public partial class Patient
    {
        [StringLength(50)]
        public string? Role { get; set; } = "Patient";
        
        [Required]
        public bool IsActive { get; set; } = true;
        
        public bool IsLocked { get; set; } = false;
        
        public DateTime? LockUntil { get; set; }
        
        public int FailedLoginAttempts { get; set; } = 0;
        
        public DateTime? LastLoginAt { get; set; }
        
        public string? LastLoginIp { get; set; }
        
        public bool EmailVerified { get; set; } = false;
        
        public DateTime? EmailVerifiedAt { get; set; }
        
        public string? TwoFactorSecret { get; set; }
        
        public bool TwoFactorEnabled { get; set; } = false;
        
        [StringLength(16)]
        public string? EmailVerificationToken { get; set; }
        
        public DateTime? EmailVerificationTokenExpires { get; set; }
    }

    // Security audit log
    public class SecurityAuditLog
    {
        [Key]
        public int Id { get; set; }
        
        [Required]
        public int PatientId { get; set; }
        
        [Required]
        [StringLength(50)]
        public string Action { get; set; } = string.Empty;
        
        [StringLength(100)]
        public string? IpAddress { get; set; }
        
        [StringLength(500)]
        public string? UserAgent { get; set; }
        
        [Required]
        public DateTime Timestamp { get; set; }
        
        public bool Success { get; set; }
        
        [StringLength(1000)]
        public string? Details { get; set; }
        
        // Navigation property
        [ForeignKey("PatientId")]
        public virtual Patient Patient { get; set; } = null!;
    }
}
