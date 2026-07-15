"""
Experiment Tracking Service
Comprehensive tracking of ML experiments, hyperparameters, and results
"""

from datetime import datetime, timezone
from typing import Dict, Any, Optional, List, Union
from sqlalchemy import create_engine, Column, Integer, String, DateTime, Text, Boolean, JSON, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session, relationship
from sqlalchemy.dialects.postgresql import UUID, ARRAY
from sqlalchemy.sql import func
import uuid
import json
import os
import logging
from dataclasses import dataclass, asdict
from pathlib import Path
import pickle
import yaml

logger = logging.getLogger(__name__)

Base = declarative_base()

class Experiment(Base):
    __tablename__ = 'experiments'
    
    id = Column(Integer, primary_key=True)
    experiment_name = Column(String(255), nullable=False)
    experiment_id = Column(UUID(as_uuid=True), default=uuid.uuid4, unique=True)
    project_name = Column(String(255))
    start_time = Column(DateTime(timezone=True))
    end_time = Column(DateTime(timezone=True))
    status = Column(String(20), default='running')
    created_by = Column(String(255))
    description = Column(Text)
    tags = Column(ARRAY(String))
    parent_experiment_id = Column(UUID(as_uuid=True), ForeignKey('experiments.experiment_id'))
    config = Column(JSON)
    
    # Relationships
    runs = relationship("ExperimentRun", back_populates="experiment", cascade="all, delete-orphan")
    parent_experiment = relationship("Experiment", remote_side=[experiment_id])

class ExperimentRun(Base):
    __tablename__ = 'experiment_runs'
    
    id = Column(Integer, primary_key=True)
    experiment_id = Column(UUID(as_uuid=True), ForeignKey('experiments.experiment_id'))
    run_id = Column(UUID(as_uuid=True), default=uuid.uuid4, unique=True)
    run_name = Column(String(255))
    start_time = Column(DateTime(timezone=True), server_default=func.now())
    end_time = Column(DateTime(timezone=True))
    status = Column(String(20), default='running')
    artifact_uri = Column(String(500))
    parameters = Column(JSON)
    metrics = Column(JSON)
    git_commit_hash = Column(String(40))
    entry_point = Column(String(255))
    source_version = Column(String(50))
    docker_image = Column(String(255))
    
    # Relationships
    experiment = relationship("Experiment", back_populates="runs")

@dataclass
class ExperimentConfig:
    """Configuration for experiment tracking"""
    project_name: str
    experiment_name: str
    description: Optional[str] = None
    tags: Optional[List[str]] = None
    parent_experiment_id: Optional[str] = None
    config: Optional[Dict[str, Any]] = None

@dataclass
class RunConfig:
    """Configuration for individual experiment run"""
    run_name: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None
    entry_point: Optional[str] = None
    git_commit_hash: Optional[str] = None
    source_version: Optional[str] = None
    docker_image: Optional[str] = None

class ExperimentTracker:
    """Service for tracking ML experiments and runs"""
    
    def __init__(self, database_url: str, artifact_storage_path: str):
        self.engine = create_engine(database_url)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        self.artifact_storage_path = Path(artifact_storage_path)
        self.artifact_storage_path.mkdir(parents=True, exist_ok=True)
        
        # Active runs tracking
        self.active_runs = {}  # run_id -> RunContext
        
    def get_db(self) -> Session:
        """Get database session"""
        return self.SessionLocal()
    
    def create_experiment(self, config: ExperimentConfig, created_by: str) -> str:
        """Create a new experiment"""
        db = self.get_db()
        try:
            experiment = Experiment(
                experiment_name=config.experiment_name,
                project_name=config.project_name,
                start_time=datetime.now(timezone.utc),
                status='running',
                created_by=created_by,
                description=config.description,
                tags=config.tags or [],
                parent_experiment_id=uuid.UUID(config.parent_experiment_id) if config.parent_experiment_id else None,
                config=config.config or {}
            )
            
            db.add(experiment)
            db.commit()
            db.refresh(experiment)
            
            logger.info(f"Created experiment: {experiment.experiment_name} (ID: {experiment.experiment_id})")
            return str(experiment.experiment_id)
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error creating experiment: {e}")
            raise
        finally:
            db.close()
    
    def start_run(self, experiment_id: str, config: RunConfig) -> str:
        """Start a new experiment run"""
        db = self.get_db()
        try:
            # Verify experiment exists
            experiment = db.query(Experiment).filter(
                Experiment.experiment_id == uuid.UUID(experiment_id)
            ).first()
            
            if not experiment:
                raise ValueError(f"Experiment {experiment_id} not found")
            
            # Create run
            run = ExperimentRun(
                experiment_id=uuid.UUID(experiment_id),
                run_name=config.run_name,
                start_time=datetime.now(timezone.utc),
                status='running',
                parameters=config.parameters or {},
                git_commit_hash=config.git_commit_hash,
                entry_point=config.entry_point,
                source_version=config.source_version,
                docker_image=config.docker_image
            )
            
            db.add(run)
            db.commit()
            db.refresh(run)
            
            # Create artifact directory
            artifact_dir = self.artifact_storage_path / str(run.run_id)
            artifact_dir.mkdir(exist_ok=True)
            run.artifact_uri = str(artifact_dir)
            db.commit()
            
            # Track active run
            self.active_runs[str(run.run_id)] = RunContext(
                run_id=str(run.run_id),
                experiment_id=experiment_id,
                artifact_dir=artifact_dir,
                parameters=config.parameters or {},
                metrics={},
                artifacts={}
            )
            
            logger.info(f"Started run: {run.run_name} (ID: {run.run_id})")
            return str(run.run_id)
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error starting run: {e}")
            raise
        finally:
            db.close()
    
    def log_parameter(self, run_id: str, key: str, value: Union[str, int, float, bool]) -> bool:
        """Log a parameter for a run"""
        if run_id not in self.active_runs:
            logger.warning(f"Run {run_id} not found in active runs")
            return False
        
        self.active_runs[run_id].parameters[key] = value
        return True
    
    def log_parameters(self, run_id: str, parameters: Dict[str, Union[str, int, float, bool]]) -> bool:
        """Log multiple parameters for a run"""
        if run_id not in self.active_runs:
            logger.warning(f"Run {run_id} not found in active runs")
            return False
        
        self.active_runs[run_id].parameters.update(parameters)
        return True
    
    def log_metric(self, run_id: str, key: str, value: float, step: Optional[int] = None) -> bool:
        """Log a metric for a run"""
        if run_id not in self.active_runs:
            logger.warning(f"Run {run_id} not found in active runs")
            return False
        
        if key not in self.active_runs[run_id].metrics:
            self.active_runs[run_id].metrics[key] = []
        
        metric_entry = {'value': value, 'timestamp': datetime.now(timezone.utc)}
        if step is not None:
            metric_entry['step'] = step
        
        self.active_runs[run_id].metrics[key].append(metric_entry)
        return True
    
    def log_metrics(self, run_id: str, metrics: Dict[str, float], step: Optional[int] = None) -> bool:
        """Log multiple metrics for a run"""
        success = True
        for key, value in metrics.items():
            success = success and self.log_metric(run_id, key, value, step)
        return success
    
    def log_artifact(self, run_id: str, artifact_name: str, artifact_path: str, 
                     artifact_type: str = 'file') -> bool:
        """Log an artifact for a run"""
        if run_id not in self.active_runs:
            logger.warning(f"Run {run_id} not found in active runs")
            return False
        
        try:
            # Copy artifact to run directory
            artifact_dir = self.active_runs[run_id].artifact_dir
            dest_path = artifact_dir / artifact_name
            
            if os.path.exists(artifact_path):
                import shutil
                if os.path.isfile(artifact_path):
                    shutil.copy2(artifact_path, dest_path)
                else:
                    shutil.copytree(artifact_path, dest_path)
            else:
                raise FileNotFoundError(f"Artifact not found: {artifact_path}")
            
            # Record artifact metadata
            self.active_runs[run_id].artifacts[artifact_name] = {
                'path': str(dest_path),
                'type': artifact_type,
                'size': os.path.getsize(dest_path) if os.path.isfile(dest_path) else None,
                'logged_at': datetime.now(timezone.utc)
            }
            
            return True
            
        except Exception as e:
            logger.error(f"Error logging artifact {artifact_name}: {e}")
            return False
    
    def log_model(self, run_id: str, model_name: str, model_path: str, 
                  framework: str = 'tensorflow') -> bool:
        """Log a model artifact"""
        return self.log_artifact(run_id, f"model_{model_name}", model_path, 'model')
    
    def log_dataset(self, run_id: str, dataset_name: str, dataset_path: str) -> bool:
        """Log a dataset artifact"""
        return self.log_artifact(run_id, f"dataset_{dataset_name}", dataset_path, 'dataset')
    
    def end_run(self, run_id: str, status: str = 'completed') -> bool:
        """End an experiment run and save all data"""
        if run_id not in self.active_runs:
            logger.warning(f"Run {run_id} not found in active runs")
            return False
        
        db = self.get_db()
        try:
            run_context = self.active_runs[run_id]
            
            # Update run in database
            run = db.query(ExperimentRun).filter(
                ExperimentRun.run_id == uuid.UUID(run_id)
            ).first()
            
            if not run:
                raise ValueError(f"Run {run_id} not found in database")
            
            run.end_time = datetime.now(timezone.utc)
            run.status = status
            run.parameters = run_context.parameters
            run.metrics = run_context.metrics
            
            db.commit()
            
            # Save artifacts metadata
            artifacts_file = run_context.artifact_dir / 'artifacts.json'
            with open(artifacts_file, 'w') as f:
                json.dump(run_context.artifacts, f, indent=2, default=str)
            
            # Remove from active runs
            del self.active_runs[run_id]
            
            logger.info(f"Ended run {run_id} with status: {status}")
            return True
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error ending run: {e}")
            return False
        finally:
            db.close()
    
    def get_experiment(self, experiment_id: str) -> Optional[Dict[str, Any]]:
        """Get experiment details"""
        db = self.get_db()
        try:
            experiment = db.query(Experiment).filter(
                Experiment.experiment_id == uuid.UUID(experiment_id)
            ).first()
            
            if not experiment:
                return None
            
            return {
                'experiment_id': str(experiment.experiment_id),
                'experiment_name': experiment.experiment_name,
                'project_name': experiment.project_name,
                'start_time': experiment.start_time,
                'end_time': experiment.end_time,
                'status': experiment.status,
                'created_by': experiment.created_by,
                'description': experiment.description,
                'tags': experiment.tags,
                'config': experiment.config
            }
            
        finally:
            db.close()
    
    def get_run(self, run_id: str) -> Optional[Dict[str, Any]]:
        """Get run details"""
        db = self.get_db()
        try:
            run = db.query(ExperimentRun).filter(
                ExperimentRun.run_id == uuid.UUID(run_id)
            ).first()
            
            if not run:
                return None
            
            return {
                'run_id': str(run.run_id),
                'experiment_id': str(run.experiment_id),
                'run_name': run.run_name,
                'start_time': run.start_time,
                'end_time': run.end_time,
                'status': run.status,
                'artifact_uri': run.artifact_uri,
                'parameters': run.parameters,
                'metrics': run.metrics,
                'git_commit_hash': run.git_commit_hash,
                'entry_point': run.entry_point,
                'source_version': run.source_version,
                'docker_image': run.docker_image
            }
            
        finally:
            db.close()
    
    def list_experiments(self, project_name: Optional[str] = None, 
                        status: Optional[str] = None) -> List[Dict[str, Any]]:
        """List experiments with optional filtering"""
        db = self.get_db()
        try:
            query = db.query(Experiment)
            
            if project_name:
                query = query.filter(Experiment.project_name == project_name)
            
            if status:
                query = query.filter(Experiment.status == status)
            
            experiments = query.order_by(Experiment.start_time.desc()).all()
            
            return [
                {
                    'experiment_id': str(exp.experiment_id),
                    'experiment_name': exp.experiment_name,
                    'project_name': exp.project_name,
                    'start_time': exp.start_time,
                    'end_time': exp.end_time,
                    'status': exp.status,
                    'created_by': exp.created_by,
                    'tags': exp.tags
                }
                for exp in experiments
            ]
            
        finally:
            db.close()
    
    def list_runs(self, experiment_id: str, status: Optional[str] = None) -> List[Dict[str, Any]]:
        """List runs for an experiment"""
        db = self.get_db()
        try:
            query = db.query(ExperimentRun).filter(
                ExperimentRun.experiment_id == uuid.UUID(experiment_id)
            )
            
            if status:
                query = query.filter(ExperimentRun.status == status)
            
            runs = query.order_by(ExperimentRun.start_time.desc()).all()
            
            return [
                {
                    'run_id': str(run.run_id),
                    'run_name': run.run_name,
                    'start_time': run.start_time,
                    'end_time': run.end_time,
                    'status': run.status,
                    'parameters': run.parameters,
                    'metrics': run.metrics
                }
                for run in runs
            ]
            
        finally:
            db.close()
    
    def compare_runs(self, run_ids: List[str], metrics_to_compare: Optional[List[str]] = None) -> Dict[str, Any]:
        """Compare multiple runs"""
        comparison = {
            'runs': [],
            'metrics_comparison': {}
        }
        
        for run_id in run_ids:
            run_info = self.get_run(run_id)
            if run_info:
                comparison['runs'].append(run_info)
        
        # Compare metrics
        if metrics_to_compare and comparison['runs']:
            for metric in metrics_to_compare:
                comparison['metrics_comparison'][metric] = {}
                
                for run in comparison['runs']:
                    if run['metrics'] and metric in run['metrics']:
                        metric_values = run['metrics'][metric]
                        if isinstance(metric_values, list) and metric_values:
                            # Get the latest value
                            latest_value = metric_values[-1].get('value', 0)
                            comparison['metrics_comparison'][metric][run['run_id']] = latest_value
                        elif isinstance(metric_values, (int, float)):
                            comparison['metrics_comparison'][metric][run['run_id']] = metric_values
        
        return comparison
    
    def get_best_run(self, experiment_id: str, metric: str, direction: str = 'max') -> Optional[Dict[str, Any]]:
        """Get the best run based on a specific metric"""
        runs = self.list_runs(experiment_id, status='completed')
        
        best_run = None
        best_value = None
        
        for run in runs:
            if run['metrics'] and metric in run['metrics']:
                metric_values = run['metrics'][metric]
                if isinstance(metric_values, list) and metric_values:
                    value = metric_values[-1].get('value', 0)
                elif isinstance(metric_values, (int, float)):
                    value = metric_values
                else:
                    continue
                
                if best_value is None:
                    best_value = value
                    best_run = run
                elif direction == 'max' and value > best_value:
                    best_value = value
                    best_run = run
                elif direction == 'min' and value < best_value:
                    best_value = value
                    best_run = run
        
        return best_run
    
    def search_experiments(self, query: str) -> List[Dict[str, Any]]:
        """Search experiments by name, description, or tags"""
        db = self.get_db()
        try:
            experiments = db.query(Experiment).filter(
                (Experiment.experiment_name.ilike(f'%{query}%')) |
                (Experiment.description.ilike(f'%{query}%'))
            ).all()
            
            return [
                {
                    'experiment_id': str(exp.experiment_id),
                    'experiment_name': exp.experiment_name,
                    'project_name': exp.project_name,
                    'status': exp.status,
                    'created_by': exp.created_by,
                    'tags': exp.tags
                }
                for exp in experiments
            ]
            
        finally:
            db.close()

@dataclass
class RunContext:
    """Context for tracking active runs"""
    run_id: str
    experiment_id: str
    artifact_dir: Path
    parameters: Dict[str, Any]
    metrics: Dict[str, List[Dict[str, Any]]]
    artifacts: Dict[str, Dict[str, Any]]

# Experiment tracking decorator
def track_experiment(tracker: ExperimentTracker, experiment_config: ExperimentConfig):
    """Decorator for tracking experiments"""
    def decorator(func):
        def wrapper(*args, **kwargs):
            # Create experiment
            experiment_id = tracker.create_experiment(experiment_config, "system")
            
            try:
                # Start run
                run_config = RunConfig(run_name=func.__name__)
                run_id = tracker.start_run(experiment_id, run_config)
                
                # Execute function
                result = func(*args, **kwargs)
                
                # End run successfully
                tracker.end_run(run_id, 'completed')
                
                return result
                
            except Exception as e:
                # End run with error
                run_id = kwargs.get('run_id')  # Get run_id if available
                if run_id:
                    tracker.end_run(run_id, 'failed')
                raise
            
            finally:
                # End experiment
                # Note: You might want to implement end_experiment method
                pass
        
        return wrapper
    return decorator
