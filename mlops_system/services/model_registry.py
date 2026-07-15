"""
Model Registry Service
Central service for managing model versions, metadata, and lifecycle
"""

from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from sqlalchemy import create_engine, Column, Integer, String, DateTime, Text, Boolean, DECIMAL, BigInteger, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.dialects.postgresql import UUID, ARRAY
from sqlalchemy.sql import func
import uuid
import hashlib
import os
import json
from pathlib import Path
import logging

logger = logging.getLogger(__name__)

Base = declarative_base()

class ModelRegistry(Base):
    __tablename__ = 'model_registry'
    
    id = Column(Integer, primary_key=True)
    model_name = Column(String(255), nullable=False)
    model_version = Column(String(50), nullable=False)
    model_type = Column(String(100), nullable=False)
    framework = Column(String(50), nullable=False)
    file_path = Column(String(500))
    file_size = Column(BigInteger)
    checksum = Column(String(64))
    status = Column(String(20), default='staging')
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
    created_by = Column(String(255))
    description = Column(Text)
    tags = Column(ARRAY(String))

class ModelTrainingMetadata(Base):
    __tablename__ = 'model_training_metadata'
    
    id = Column(Integer, primary_key=True)
    model_registry_id = Column(Integer, nullable=False)
    training_run_id = Column(String(100), unique=True, nullable=False)
    dataset_version = Column(String(50))
    training_start_time = Column(DateTime(timezone=True))
    training_end_time = Column(DateTime(timezone=True))
    training_duration_seconds = Column(Integer)
    hyperparameters = Column(JSON)
    training_config = Column(JSON)
    environment_info = Column(JSON)
    git_commit_hash = Column(String(40))
    code_version = Column(String(50))

class ModelPerformanceMetrics(Base):
    __tablename__ = 'model_performance_metrics'
    
    id = Column(Integer, primary_key=True)
    model_registry_id = Column(Integer, nullable=False)
    metric_type = Column(String(50), nullable=False)
    metric_name = Column(String(100), nullable=False)
    metric_value = Column(DECIMAL(10, 6))
    metric_unit = Column(String(20))
    dataset_split = Column(String(20))
    recorded_at = Column(DateTime(timezone=True), server_default=func.now())
    notes = Column(Text)

class ModelRegistryService:
    """Service for managing model registry operations"""
    
    def __init__(self, database_url: str, model_storage_path: str):
        self.engine = create_engine(database_url)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        self.model_storage_path = Path(model_storage_path)
        self.model_storage_path.mkdir(parents=True, exist_ok=True)
        
    def get_db(self) -> Session:
        """Get database session"""
        return self.SessionLocal()
    
    def calculate_file_checksum(self, file_path: str) -> str:
        """Calculate SHA256 checksum of model file"""
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                sha256_hash.update(chunk)
        return sha256_hash.hexdigest()
    
    def register_model(
        self,
        model_name: str,
        model_version: str,
        model_type: str,
        framework: str,
        model_file_path: str,
        description: Optional[str] = None,
        tags: Optional[List[str]] = None,
        created_by: Optional[str] = None,
        training_metadata: Optional[Dict[str, Any]] = None,
        performance_metrics: Optional[Dict[str, Any]] = None
    ) -> int:
        """Register a new model in the registry"""
        
        db = self.get_db()
        try:
            # Check if model version already exists
            existing = db.query(ModelRegistry).filter(
                ModelRegistry.model_name == model_name,
                ModelRegistry.model_version == model_version
            ).first()
            
            if existing:
                raise ValueError(f"Model {model_name} version {model_version} already exists")
            
            # Copy model file to registry storage
            model_filename = f"{model_name}_{model_version}.h5"
            registry_file_path = self.model_storage_path / model_filename
            
            if os.path.exists(model_file_path):
                import shutil
                shutil.copy2(model_file_path, registry_file_path)
            else:
                raise FileNotFoundError(f"Model file not found: {model_file_path}")
            
            # Calculate checksum
            checksum = self.calculate_file_checksum(str(registry_file_path))
            file_size = os.path.getsize(registry_file_path)
            
            # Create model registry entry
            model_registry = ModelRegistry(
                model_name=model_name,
                model_version=model_version,
                model_type=model_type,
                framework=framework,
                file_path=str(registry_file_path),
                file_size=file_size,
                checksum=checksum,
                description=description,
                tags=tags or [],
                created_by=created_by
            )
            
            db.add(model_registry)
            db.flush()  # Get the ID without committing
            
            # Add training metadata if provided
            if training_metadata:
                training_meta = ModelTrainingMetadata(
                    model_registry_id=model_registry.id,
                    training_run_id=training_metadata.get('run_id', str(uuid.uuid4())),
                    dataset_version=training_metadata.get('dataset_version'),
                    training_start_time=training_metadata.get('training_start_time'),
                    training_end_time=training_metadata.get('training_end_time'),
                    training_duration_seconds=training_metadata.get('training_duration_seconds'),
                    hyperparameters=training_metadata.get('hyperparameters'),
                    training_config=training_metadata.get('training_config'),
                    environment_info=training_metadata.get('environment_info'),
                    git_commit_hash=training_metadata.get('git_commit_hash'),
                    code_version=training_metadata.get('code_version')
                )
                db.add(training_meta)
            
            # Add performance metrics if provided
            if performance_metrics:
                for metric_name, metric_data in performance_metrics.items():
                    if isinstance(metric_data, dict):
                        for split, value in metric_data.items():
                            metric = ModelPerformanceMetrics(
                                model_registry_id=model_registry.id,
                                metric_type='performance',
                                metric_name=metric_name,
                                metric_value=float(value),
                                dataset_split=split
                            )
                            db.add(metric)
                    else:
                        metric = ModelPerformanceMetrics(
                            model_registry_id=model_registry.id,
                            metric_type='performance',
                            metric_name=metric_name,
                            metric_value=float(metric_data),
                            dataset_split='test'
                        )
                        db.add(metric)
            
            db.commit()
            logger.info(f"Successfully registered model {model_name} version {model_version}")
            return model_registry.id
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error registering model: {e}")
            raise
        finally:
            db.close()
    
    def get_model(self, model_id: int) -> Optional[Dict[str, Any]]:
        """Get model details by ID"""
        db = self.get_db()
        try:
            model = db.query(ModelRegistry).filter(ModelRegistry.id == model_id).first()
            if not model:
                return None
            
            return {
                'id': model.id,
                'model_name': model.model_name,
                'model_version': model.model_version,
                'model_type': model.model_type,
                'framework': model.framework,
                'file_path': model.file_path,
                'file_size': model.file_size,
                'checksum': model.checksum,
                'status': model.status,
                'created_at': model.created_at,
                'updated_at': model.updated_at,
                'created_by': model.created_by,
                'description': model.description,
                'tags': model.tags
            }
        finally:
            db.close()
    
    def list_models(
        self,
        model_name: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """List models with optional filtering"""
        db = self.get_db()
        try:
            query = db.query(ModelRegistry)
            
            if model_name:
                query = query.filter(ModelRegistry.model_name == model_name)
            
            if status:
                query = query.filter(ModelRegistry.status == status)
            
            models = query.order_by(ModelRegistry.created_at.desc()).offset(offset).limit(limit).all()
            
            return [
                {
                    'id': model.id,
                    'model_name': model.model_name,
                    'model_version': model.model_version,
                    'model_type': model.model_type,
                    'framework': model.framework,
                    'status': model.status,
                    'created_at': model.created_at,
                    'created_by': model.created_by,
                    'description': model.description,
                    'tags': model.tags
                }
                for model in models
            ]
        finally:
            db.close()
    
    def promote_model(self, model_id: int, target_status: str, promoted_by: str) -> bool:
        """Promote model to different status (staging -> production -> archived)"""
        db = self.get_db()
        try:
            model = db.query(ModelRegistry).filter(ModelRegistry.id == model_id).first()
            if not model:
                raise ValueError(f"Model with ID {model_id} not found")
            
            # Validate status transition
            valid_transitions = {
                'staging': ['production', 'archived'],
                'production': ['archived', 'deprecated'],
                'archived': [],
                'deprecated': ['archived']
            }
            
            if target_status not in valid_transitions.get(model.status, []):
                raise ValueError(f"Invalid status transition from {model.status} to {target_status}")
            
            # If promoting to production, demote current production model
            if target_status == 'production':
                current_production = db.query(ModelRegistry).filter(
                    ModelRegistry.model_name == model.model_name,
                    ModelRegistry.status == 'production'
                ).first()
                
                if current_production:
                    current_production.status = 'staging'
                    logger.info(f"Demoted previous production model: {current_production.model_name} v{current_production.model_version}")
            
            model.status = target_status
            model.updated_at = datetime.now(timezone.utc)
            
            db.commit()
            logger.info(f"Promoted model {model.model_name} v{model.model_version} to {target_status} by {promoted_by}")
            return True
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error promoting model: {e}")
            raise
        finally:
            db.close()
    
    def get_production_model(self, model_name: str) -> Optional[Dict[str, Any]]:
        """Get the current production model for a given model name"""
        db = self.get_db()
        try:
            model = db.query(ModelRegistry).filter(
                ModelRegistry.model_name == model_name,
                ModelRegistry.status == 'production'
            ).first()
            
            if not model:
                return None
            
            return {
                'id': model.id,
                'model_name': model.model_name,
                'model_version': model.model_version,
                'model_type': model.model_type,
                'framework': model.framework,
                'file_path': model.file_path,
                'checksum': model.checksum,
                'created_at': model.created_at,
                'created_by': model.created_by,
                'description': model.description
            }
        finally:
            db.close()
    
    def get_model_metrics(self, model_id: int) -> List[Dict[str, Any]]:
        """Get performance metrics for a model"""
        db = self.get_db()
        try:
            metrics = db.query(ModelPerformanceMetrics).filter(
                ModelPerformanceMetrics.model_registry_id == model_id
            ).all()
            
            return [
                {
                    'metric_type': metric.metric_type,
                    'metric_name': metric.metric_name,
                    'metric_value': float(metric.metric_value),
                    'metric_unit': metric.metric_unit,
                    'dataset_split': metric.dataset_split,
                    'recorded_at': metric.recorded_at,
                    'notes': metric.notes
                }
                for metric in metrics
            ]
        finally:
            db.close()
    
    def rollback_model(self, model_name: str, target_version: str, rolled_back_by: str) -> bool:
        """Rollback to a specific model version"""
        db = self.get_db()
        try:
            # Find target model
            target_model = db.query(ModelRegistry).filter(
                ModelRegistry.model_name == model_name,
                ModelRegistry.model_version == target_version
            ).first()
            
            if not target_model:
                raise ValueError(f"Model {model_name} version {target_version} not found")
            
            # Find current production model
            current_production = db.query(ModelRegistry).filter(
                ModelRegistry.model_name == model_name,
                ModelRegistry.status == 'production'
            ).first()
            
            # Demote current production model
            if current_production:
                current_production.status = 'staging'
            
            # Promote target model to production
            target_model.status = 'production'
            target_model.updated_at = datetime.now(timezone.utc)
            
            db.commit()
            logger.info(f"Rolled back {model_name} to version {target_version} by {rolled_back_by}")
            return True
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error rolling back model: {e}")
            raise
        finally:
            db.close()
    
    def delete_model(self, model_id: int, deleted_by: str) -> bool:
        """Delete a model (only if not in production)"""
        db = self.get_db()
        try:
            model = db.query(ModelRegistry).filter(ModelRegistry.id == model_id).first()
            if not model:
                raise ValueError(f"Model with ID {model_id} not found")
            
            if model.status == 'production':
                raise ValueError("Cannot delete production model. Archive it first.")
            
            # Delete model file
            if os.path.exists(model.file_path):
                os.remove(model.file_path)
                logger.info(f"Deleted model file: {model.file_path}")
            
            # Delete database record (cascade will handle related records)
            db.delete(model)
            db.commit()
            
            logger.info(f"Deleted model {model.model_name} v{model.model_version} by {deleted_by}")
            return True
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error deleting model: {e}")
            raise
        finally:
            db.close()
