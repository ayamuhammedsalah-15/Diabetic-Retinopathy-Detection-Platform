"""
MLOps Core Service
Central service for model management, monitoring, and operations
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import logging
import os
from pathlib import Path

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="MLOps Core Service",
    description="MLOps service for model management and monitoring",
    version="1.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
async def root():
    """Root endpoint"""
    return {"message": "MLOps Core Service is running"}

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "service": "MLOps Core Service",
        "version": "1.0.0"
    }

@app.get("/services")
async def get_services():
    """Get available MLOps services"""
    services_dir = Path(__file__).parent / "services"
    available_services = []
    
    if services_dir.exists():
        for service_file in services_dir.glob("*.py"):
            if service_file.name != "__init__.py":
                available_services.append({
                    "name": service_file.stem,
                    "file": str(service_file)
                })
    
    return {
        "services": available_services,
        "total": len(available_services)
    }

@app.get("/info")
async def service_info():
    """Get service information"""
    return {
        "service_name": "MLOps Core Service",
        "version": "1.0.0",
        "description": "Central MLOps service for model management",
        "features": [
            "Model Registry",
            "Prediction Logging", 
            "Model Monitoring",
            "Experiment Tracking",
            "Alert Management",
            "Retraining Pipeline"
        ]
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
