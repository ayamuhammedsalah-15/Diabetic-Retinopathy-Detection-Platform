"""
Automated Retraining Pipeline
Orchestrates model retraining based on drift detection, performance degradation, or new data
"""

from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional, Callable
from sqlalchemy import create_engine, Column, Integer, String, DateTime, Text, Boolean, JSON, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
import uuid
import asyncio
import logging
from dataclasses import dataclass, asdict
from enum import Enum
import json
import os
from pathlib import Path

logger = logging.getLogger(__name__)

Base = declarative_base()

class RetrainingJob(Base):
    __tablename__ = 'retraining_jobs'
    
    id = Column(Integer, primary_key=True)
    job_id = Column(UUID(as_uuid=True), default=uuid.uuid4, unique=True)
    trigger_type = Column(String(50))
    trigger_reason = Column(Text)
    current_model_registry_id = Column(Integer, ForeignKey('model_registry.id'))
    job_status = Column(String(20), default='pending')
    started_at = Column(DateTime(timezone=True))
    completed_at = Column(DateTime(timezone=True))
    training_config = Column(JSON)
    evaluation_results = Column(JSON)
    deployment_decision = Column(String(20))
    deployment_reason = Column(Text)
    created_by = Column(String(255))
    error_message = Column(Text)

class TriggerType(Enum):
    SCHEDULED = "scheduled"
    DRIFT_DETECTED = "drift_detected"
    PERFORMANCE_DEGRADATION = "performance_degradation"
    MANUAL = "manual"
    NEW_DATA_AVAILABLE = "new_data_available"

class JobStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

class DeploymentDecision(Enum):
    DEPLOY = "deploy"
    HOLD = "hold"
    REJECT = "reject"

@dataclass
class RetrainingConfig:
    """Configuration for retraining pipeline"""
    model_name: str
    training_script_path: str
    data_source_path: str
    evaluation_metrics: List[str]
    deployment_thresholds: Dict[str, float]
    max_training_time_hours: int = 24
    require_human_approval: bool = False
    backup_current_model: bool = True
    test_deployment: bool = True
    
@dataclass
class TrainingConfig:
    """Configuration for individual training run"""
    hyperparameters: Dict[str, Any]
    data_version: str
    validation_split: float = 0.2
    test_split: float = 0.1
    random_seed: int = 42
    epochs: int = 100
    early_stopping_patience: int = 10
    batch_size: int = 32

class RetrainingPipeline:
    """Automated retraining pipeline for ML models"""
    
    def __init__(self, database_url: str, model_registry_service, experiment_tracker):
        self.engine = create_engine(database_url)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        
        # Dependencies
        self.model_registry = model_registry_service
        self.experiment_tracker = experiment_tracker
        
        # Pipeline storage
        self.pipeline_storage = Path("/tmp/mlops/retraining")
        self.pipeline_storage.mkdir(parents=True, exist_ok=True)
        
        # Active jobs tracking
        self.active_jobs = {}
        
        # Training functions registry
        self.training_functions = {}
        
    def get_db(self) -> Session:
        """Get database session"""
        return self.SessionLocal()
    
    def register_training_function(self, model_type: str, training_func: Callable):
        """Register a training function for a model type"""
        self.training_functions[model_type] = training_func
        logger.info(f"Registered training function for model type: {model_type}")
    
    async def trigger_retraining(
        self,
        trigger_type: TriggerType,
        trigger_reason: str,
        current_model_registry_id: int,
        config: Optional[RetrainingConfig] = None,
        created_by: str = "system"
    ) -> str:
        """Trigger a retraining job"""
        
        db = self.get_db()
        try:
            # Verify current model exists
            current_model = self.model_registry.get_model(current_model_registry_id)
            if not current_model:
                raise ValueError(f"Current model {current_model_registry_id} not found")
            
            # Create retraining job
            job = RetrainingJob(
                trigger_type=trigger_type.value,
                trigger_reason=trigger_reason,
                current_model_registry_id=current_model_registry_id,
                job_status=JobStatus.PENDING.value,
                created_by=created_by,
                training_config=asdict(config) if config else {}
            )
            
            db.add(job)
            db.commit()
            db.refresh(job)
            
            # Start job processing
            asyncio.create_task(self._process_retraining_job(str(job.job_id)))
            
            logger.info(f"Triggered retraining job {job.job_id} for model {current_model['model_name']}")
            return str(job.job_id)
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error triggering retraining: {e}")
            raise
        finally:
            db.close()
    
    async def _process_retraining_job(self, job_id: str):
        """Process a retraining job"""
        db = self.get_db()
        try:
            # Get job details
            job = db.query(RetrainingJob).filter(
                RetrainingJob.job_id == uuid.UUID(job_id)
            ).first()
            
            if not job:
                logger.error(f"Job {job_id} not found")
                return
            
            # Update status to running
            job.job_status = JobStatus.RUNNING.value
            job.started_at = datetime.now(timezone.utc)
            db.commit()
            
            # Get current model info
            current_model = self.model_registry.get_model(job.current_model_registry_id)
            
            # Create experiment for retraining
            from .experiment_tracker import ExperimentConfig
            experiment_config = ExperimentConfig(
                project_name="retraining",
                experiment_name=f"retraining_{current_model['model_name']}_{job_id[:8]}",
                description=f"Automated retraining triggered by {job.trigger_type}",
                config={'job_id': job_id, 'trigger_type': job.trigger_type}
            )
            
            experiment_id = self.experiment_tracker.create_experiment(experiment_config, "system")
            
            # Start training run
            from .experiment_tracker import RunConfig
            run_config = RunConfig(
                run_name=f"retraining_run_{job_id[:8]}",
                parameters=job.training_config.get('hyperparameters', {})
            )
            
            run_id = self.experiment_tracker.start_run(experiment_id, run_config)
            
            try:
                # Execute training
                training_result = await self._execute_training(job, current_model, run_id)
                
                # Evaluate new model
                evaluation_result = await self._evaluate_model(job, training_result, run_id)
                
                # Make deployment decision
                deployment_decision = await self._make_deployment_decision(job, evaluation_result)
                
                # Update job with results
                job.evaluation_results = evaluation_result
                job.deployment_decision = deployment_decision['decision']
                job.deployment_reason = deployment_decision['reason']
                job.job_status = JobStatus.COMPLETED.value
                job.completed_at = datetime.now(timezone.utc)
                
                # Deploy if decision is to deploy
                if deployment_decision['decision'] == DeploymentDecision.DEPLOY.value:
                    await self._deploy_new_model(job, training_result)
                
                # End experiment run
                self.experiment_tracker.end_run(run_id, 'completed')
                
                logger.info(f"Successfully completed retraining job {job_id}")
                
            except Exception as e:
                # Handle training failure
                job.job_status = JobStatus.FAILED.value
                job.completed_at = datetime.now(timezone.utc)
                job.error_message = str(e)
                
                # End experiment run with failure
                self.experiment_tracker.end_run(run_id, 'failed')
                
                logger.error(f"Retraining job {job_id} failed: {e}")
            
            db.commit()
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error processing retraining job {job_id}: {e}")
        finally:
            db.close()
    
    async def _execute_training(self, job: RetrainingJob, current_model: Dict[str, Any], run_id: str) -> Dict[str, Any]:
        """Execute model training"""
        
        model_type = current_model['model_type']
        
        if model_type not in self.training_functions:
            raise ValueError(f"No training function registered for model type: {model_type}")
        
        training_func = self.training_functions[model_type]
        
        # Prepare training configuration
        training_config = TrainingConfig(**job.training_config)
        
        # Log training parameters
        self.experiment_tracker.log_parameters(run_id, asdict(training_config))
        
        # Execute training
        logger.info(f"Starting training for job {job.job_id}")
        
        training_result = await training_func(
            model_name=current_model['model_name'],
            config=training_config,
            run_id=run_id,
            experiment_tracker=self.experiment_tracker
        )
        
        logger.info(f"Training completed for job {job.job_id}")
        return training_result
    
    async def _evaluate_model(self, job: RetrainingJob, training_result: Dict[str, Any], run_id: str) -> Dict[str, Any]:
        """Evaluate the newly trained model"""
        
        logger.info(f"Evaluating model for job {job.job_id}")
        
        # Get evaluation metrics from training result
        evaluation_metrics = training_result.get('evaluation_metrics', {})
        
        # Get current model metrics for comparison
        current_model_metrics = self.model_registry.get_model_metrics(job.current_model_registry_id)
        
        # Compare with current model
        comparison_result = self._compare_models(evaluation_metrics, current_model_metrics)
        
        # Log evaluation results
        for metric_name, metric_value in evaluation_metrics.items():
            if isinstance(metric_value, (int, float)):
                self.experiment_tracker.log_metric(run_id, metric_name, metric_value)
        
        # Log comparison results
        for metric_name, comparison in comparison_result.items():
            self.experiment_tracker.log_metric(run_id, f"{metric_name}_improvement", comparison['improvement'])
        
        evaluation_result = {
            'new_model_metrics': evaluation_metrics,
            'current_model_metrics': {m['metric_name']: float(m['metric_value']) for m in current_model_metrics},
            'comparison': comparison_result,
            'overall_improvement': self._calculate_overall_improvement(comparison_result)
        }
        
        logger.info(f"Evaluation completed for job {job.job_id}")
        return evaluation_result
    
    def _compare_models(self, new_metrics: Dict[str, float], current_metrics: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Compare new model metrics with current model"""
        
        comparison = {}
        
        # Convert current metrics to dict
        current_metrics_dict = {m['metric_name']: float(m['metric_value']) for m in current_metrics}
        
        for metric_name, new_value in new_metrics.items():
            if metric_name in current_metrics_dict:
                current_value = current_metrics_dict[metric_name]
                
                # Determine if higher is better (assume for most metrics except loss)
                higher_is_better = not metric_name.lower().endswith('loss')
                
                if higher_is_better:
                    improvement = (new_value - current_value) / current_value if current_value != 0 else 0
                else:
                    improvement = (current_value - new_value) / current_value if current_value != 0 else 0
                
                comparison[metric_name] = {
                    'current_value': current_value,
                    'new_value': new_value,
                    'improvement': improvement,
                    'higher_is_better': higher_is_better
                }
        
        return comparison
    
    def _calculate_overall_improvement(self, comparison: Dict[str, Any]) -> float:
        """Calculate overall improvement score"""
        if not comparison:
            return 0.0
        
        improvements = [comp['improvement'] for comp in comparison.values()]
        return sum(improvements) / len(improvements)
    
    async def _make_deployment_decision(self, job: RetrainingJob, evaluation_result: Dict[str, Any]) -> Dict[str, Any]:
        """Make decision about deploying the new model"""
        
        overall_improvement = evaluation_result['overall_improvement']
        comparison = evaluation_result['comparison']
        
        # Get deployment thresholds from job config
        deployment_thresholds = job.training_config.get('deployment_thresholds', {})
        
        # Check if improvement meets thresholds
        deployment_decision = DeploymentDecision.HOLD.value
        reason = "No significant improvement detected"
        
        # Check overall improvement threshold
        min_improvement = deployment_thresholds.get('min_improvement', 0.05)  # 5% default
        if overall_improvement >= min_improvement:
            deployment_decision = DeploymentDecision.DEPLOY.value
            reason = f"Overall improvement of {overall_improvement:.2%} exceeds threshold of {min_improvement:.2%}"
        
        # Check specific metric thresholds
        for metric_name, threshold in deployment_thresholds.items():
            if metric_name in comparison:
                improvement = comparison[metric_name]['improvement']
                if improvement < threshold:
                    deployment_decision = DeploymentDecision.REJECT.value
                    reason = f"Metric {metric_name} improvement {improvement:.2%} below threshold {threshold:.2%}"
                    break
        
        # Check for performance degradation
        for metric_name, comp in comparison.items():
            if comp['improvement'] < -0.1:  # 10% degradation
                deployment_decision = DeploymentDecision.REJECT.value
                reason = f"Significant degradation in {metric_name}: {comp['improvement']:.2%}"
                break
        
        # Check if human approval is required
        if job.training_config.get('require_human_approval', False):
            deployment_decision = DeploymentDecision.HOLD.value
            reason = "Awaiting human approval"
        
        return {
            'decision': deployment_decision,
            'reason': reason,
            'overall_improvement': overall_improvement,
            'comparison': comparison
        }
    
    async def _deploy_new_model(self, job: RetrainingJob, training_result: Dict[str, Any]):
        """Deploy the new model to production"""
        
        try:
            # Get current model info
            current_model = self.model_registry.get_model(job.current_model_registry_id)
            
            # Register new model in registry
            new_model_version = self._generate_new_version(current_model['model_version'])
            
            model_id = self.model_registry.register_model(
                model_name=current_model['model_name'],
                model_version=new_model_version,
                model_type=current_model['model_type'],
                framework=current_model['framework'],
                model_file_path=training_result['model_path'],
                description=f"Automated retraining - {job.trigger_type}",
                created_by="retraining_pipeline",
                training_metadata={
                    'run_id': str(job.job_id),
                    'trigger_type': job.trigger_type,
                    'training_start_time': job.started_at,
                    'training_end_time': job.completed_at,
                    'hyperparameters': job.training_config.get('hyperparameters', {})
                },
                performance_metrics=training_result.get('evaluation_metrics', {})
            )
            
            # Promote to production
            self.model_registry.promote_model(model_id, 'production', 'retraining_pipeline')
            
            logger.info(f"Successfully deployed new model version {new_model_version}")
            
        except Exception as e:
            logger.error(f"Error deploying new model: {e}")
            raise
    
    def _generate_new_version(self, current_version: str) -> str:
        """Generate new version number"""
        try:
            # Parse semantic version (e.g., "1.2.3")
            parts = current_version.split('.')
            if len(parts) >= 3:
                patch = int(parts[2]) + 1
                return f"{parts[0]}.{parts[1]}.{patch}"
            else:
                # Fallback: append .1
                return f"{current_version}.1"
        except:
            # Fallback: add timestamp
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            return f"{current_version}_{timestamp}"
    
    def get_retraining_history(self, model_registry_id: Optional[int] = None, 
                             limit: int = 50) -> List[Dict[str, Any]]:
        """Get retraining job history"""
        db = self.get_db()
        try:
            query = db.query(RetrainingJob)
            
            if model_registry_id:
                query = query.filter(RetrainingJob.current_model_registry_id == model_registry_id)
            
            jobs = query.order_by(RetrainingJob.started_at.desc()).limit(limit).all()
            
            return [
                {
                    'job_id': str(job.job_id),
                    'trigger_type': job.trigger_type,
                    'trigger_reason': job.trigger_reason,
                    'current_model_registry_id': job.current_model_registry_id,
                    'job_status': job.job_status,
                    'started_at': job.started_at,
                    'completed_at': job.completed_at,
                    'deployment_decision': job.deployment_decision,
                    'deployment_reason': job.deployment_reason,
                    'created_by': job.created_by,
                    'error_message': job.error_message
                }
                for job in jobs
            ]
            
        finally:
            db.close()
    
    def get_retraining_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Get details of a specific retraining job"""
        db = self.get_db()
        try:
            job = db.query(RetrainingJob).filter(
                RetrainingJob.job_id == uuid.UUID(job_id)
            ).first()
            
            if not job:
                return None
            
            return {
                'job_id': str(job.job_id),
                'trigger_type': job.trigger_type,
                'trigger_reason': job.trigger_reason,
                'current_model_registry_id': job.current_model_registry_id,
                'job_status': job.job_status,
                'started_at': job.started_at,
                'completed_at': job.completed_at,
                'training_config': job.training_config,
                'evaluation_results': job.evaluation_results,
                'deployment_decision': job.deployment_decision,
                'deployment_reason': job.deployment_reason,
                'created_by': job.created_by,
                'error_message': job.error_message
            }
            
        finally:
            db.close()
    
    async def cancel_retraining_job(self, job_id: str, cancelled_by: str) -> bool:
        """Cancel a retraining job"""
        db = self.get_db()
        try:
            job = db.query(RetrainingJob).filter(
                RetrainingJob.job_id == uuid.UUID(job_id)
            ).first()
            
            if not job:
                return False
            
            if job.job_status not in [JobStatus.PENDING.value, JobStatus.RUNNING.value]:
                return False  # Cannot cancel completed jobs
            
            job.job_status = JobStatus.CANCELLED.value
            job.completed_at = datetime.now(timezone.utc)
            job.deployment_reason = f"Cancelled by {cancelled_by}"
            
            db.commit()
            
            logger.info(f"Cancelled retraining job {job_id}")
            return True
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error cancelling retraining job: {e}")
            return False
        finally:
            db.close()
    
    def get_retraining_statistics(self, days: int = 30) -> Dict[str, Any]:
        """Get retraining pipeline statistics"""
        db = self.get_db()
        try:
            from datetime import timedelta
            
            start_date = datetime.now(timezone.utc) - timedelta(days=days)
            
            jobs = db.query(RetrainingJob).filter(
                RetrainingJob.started_at >= start_date
            ).all()
            
            total_jobs = len(jobs)
            completed_jobs = len([j for j in jobs if j.job_status == JobStatus.COMPLETED.value])
            failed_jobs = len([j for j in jobs if j.job_status == JobStatus.FAILED.value])
            deployed_jobs = len([j for j in jobs if j.deployment_decision == DeploymentDecision.DEPLOY.value])
            
            # Trigger type distribution
            trigger_distribution = {}
            for job in jobs:
                trigger_type = job.trigger_type
                trigger_distribution[trigger_type] = trigger_distribution.get(trigger_type, 0) + 1
            
            # Average training time
            completed_with_times = [j for j in jobs if j.started_at and j.completed_at]
            avg_training_time = 0
            if completed_with_times:
                total_time = sum([(j.completed_at - j.started_at).total_seconds() for j in completed_with_times])
                avg_training_time = total_time / len(completed_with_times) / 3600  # Convert to hours
            
            return {
                'period_days': days,
                'total_jobs': total_jobs,
                'completed_jobs': completed_jobs,
                'failed_jobs': failed_jobs,
                'deployed_jobs': deployed_jobs,
                'success_rate': completed_jobs / total_jobs if total_jobs > 0 else 0,
                'deployment_rate': deployed_jobs / completed_jobs if completed_jobs > 0 else 0,
                'trigger_distribution': trigger_distribution,
                'average_training_time_hours': avg_training_time
            }
            
        finally:
            db.close()

# Example training function for eye disease detection
async def train_eye_disease_model(
    model_name: str,
    config: TrainingConfig,
    run_id: str,
    experiment_tracker
) -> Dict[str, Any]:
    """Example training function for eye disease detection model"""
    
    # This is a placeholder implementation
    # In practice, this would load data, train the model, and return results
    
    logger.info(f"Training eye disease model {model_name} with config: {config}")
    
    # Simulate training time
    await asyncio.sleep(2)
    
    # Log some mock metrics
    mock_metrics = {
        'accuracy': 0.92,
        'precision': 0.91,
        'recall': 0.90,
        'f1_score': 0.905,
        'loss': 0.23
    }
    
    for metric_name, value in mock_metrics.items():
        experiment_tracker.log_metric(run_id, metric_name, value)
    
    # Create mock model file
    model_path = f"/tmp/mlops/models/{model_name}_{run_id[:8]}.h5"
    os.makedirs(os.path.dirname(model_path), exist_ok=True)
    
    # Save a dummy file (in practice, this would be the actual trained model)
    with open(model_path, 'w') as f:
        f.write("dummy model file")
    
    return {
        'model_path': model_path,
        'evaluation_metrics': mock_metrics,
        'training_time_seconds': 120,
        'epochs_trained': config.epochs
    }
