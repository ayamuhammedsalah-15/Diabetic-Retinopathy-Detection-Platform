"""
Prediction Logging Service
Real-time logging and monitoring of AI model predictions
"""

from datetime import datetime, timezone
from typing import Dict, Any, Optional, List
from sqlalchemy import create_engine, Column, Integer, String, DateTime, Text, Boolean, DECIMAL, BigInteger, JSON, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
import uuid
import json
import asyncio
import logging
from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor
import redis
import time

logger = logging.getLogger(__name__)

Base = declarative_base()

class PredictionLog(Base):
    __tablename__ = 'prediction_logs'
    
    id = Column(BigInteger, primary_key=True)
    prediction_id = Column(UUID(as_uuid=True), default=uuid.uuid4, unique=True)
    model_registry_id = Column(Integer, ForeignKey('model_registry.id'))
    image_id = Column(Integer, ForeignKey('retinal_image.image_id'))
    patient_id = Column(Integer, ForeignKey('patient.patient_id'))
    prediction_timestamp = Column(DateTime(timezone=True), server_default=func.now())
    prediction_label = Column(String(100), nullable=False)
    confidence_score = Column(DECIMAL(5, 4))
    inference_latency_ms = Column(Integer)
    input_features = Column(JSON)
    preprocessing_metadata = Column(JSON)
    model_version = Column(String(50))
    request_source = Column(String(100))
    device_info = Column(JSON)
    batch_prediction_id = Column(UUID(as_uuid=True))
    prediction_status = Column(String(20), default='success')

@dataclass
class PredictionEvent:
    """Data class for prediction events"""
    prediction_id: str
    model_registry_id: int
    image_id: Optional[int]
    patient_id: Optional[int]
    prediction_label: str
    confidence_score: float
    inference_latency_ms: int
    input_features: Optional[Dict[str, Any]]
    preprocessing_metadata: Optional[Dict[str, Any]]
    model_version: str
    request_source: str
    device_info: Optional[Dict[str, Any]]
    batch_prediction_id: Optional[str]
    prediction_status: str = 'success'

class PredictionLogger:
    """High-performance prediction logging service"""
    
    def __init__(self, database_url: str, redis_url: str = None, batch_size: int = 100):
        self.engine = create_engine(database_url, pool_size=20, max_overflow=30)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        self.batch_size = batch_size
        
        # Redis for caching and real-time metrics
        self.redis_client = None
        if redis_url:
            try:
                self.redis_client = redis.from_url(redis_url)
                self.redis_client.ping()
                logger.info("Connected to Redis for prediction logging")
            except Exception as e:
                logger.warning(f"Could not connect to Redis: {e}")
        
        # In-memory buffer for batch processing
        self.prediction_buffer = []
        self.buffer_lock = asyncio.Lock()
        
        # Thread pool for async processing
        self.executor = ThreadPoolExecutor(max_workers=4)
        
        # Start background task for batch processing
        self._batch_task = None
        
    async def start_background_processing(self):
        """Start background batch processing"""
        self._batch_task = asyncio.create_task(self._batch_processor())
        
    async def stop_background_processing(self):
        """Stop background processing and flush remaining logs"""
        if self._batch_task:
            self._batch_task.cancel()
            try:
                await self._batch_task
            except asyncio.CancelledError:
                pass
        
        # Flush remaining logs
        await self._flush_buffer()
        
    async def log_prediction(self, prediction_event: PredictionEvent) -> bool:
        """Log a single prediction event"""
        try:
            # Add to buffer for batch processing
            async with self.buffer_lock:
                self.prediction_buffer.append(prediction_event)
                
                # Update real-time metrics in Redis
                if self.redis_client:
                    await self._update_real_time_metrics(prediction_event)
                
                # Flush buffer if it's full
                if len(self.prediction_buffer) >= self.batch_size:
                    await self._flush_buffer()
            
            return True
            
        except Exception as e:
            logger.error(f"Error logging prediction: {e}")
            return False
    
    async def log_batch_predictions(self, prediction_events: List[PredictionEvent]) -> bool:
        """Log multiple prediction events efficiently"""
        try:
            async with self.buffer_lock:
                self.prediction_buffer.extend(prediction_events)
                
                # Update real-time metrics for each event
                if self.redis_client:
                    for event in prediction_events:
                        await self._update_real_time_metrics(event)
                
                # Flush if buffer is getting large
                if len(self.prediction_buffer) >= self.batch_size:
                    await self._flush_buffer()
            
            return True
            
        except Exception as e:
            logger.error(f"Error logging batch predictions: {e}")
            return False
    
    async def _flush_buffer(self):
        """Flush prediction buffer to database"""
        if not self.prediction_buffer:
            return
        
        # Copy buffer and clear it
        events_to_flush = self.prediction_buffer.copy()
        self.prediction_buffer.clear()
        
        # Process in background thread
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            self.executor, 
            self._write_predictions_to_db, 
            events_to_flush
        )
    
    def _write_predictions_to_db(self, events: List[PredictionEvent]):
        """Write prediction events to database (runs in thread pool)"""
        db = self.SessionLocal()
        try:
            prediction_logs = []
            for event in events:
                log_entry = PredictionLog(
                    prediction_id=uuid.UUID(event.prediction_id),
                    model_registry_id=event.model_registry_id,
                    image_id=event.image_id,
                    patient_id=event.patient_id,
                    prediction_label=event.prediction_label,
                    confidence_score=event.confidence_score,
                    inference_latency_ms=event.inference_latency_ms,
                    input_features=event.input_features,
                    preprocessing_metadata=event.preprocessing_metadata,
                    model_version=event.model_version,
                    request_source=event.request_source,
                    device_info=event.device_info,
                    batch_prediction_id=uuid.UUID(event.batch_prediction_id) if event.batch_prediction_id else None,
                    prediction_status=event.prediction_status
                )
                prediction_logs.append(log_entry)
            
            db.bulk_insert_mappings(PredictionLog, [
                {
                    'prediction_id': str(log.prediction_id),
                    'model_registry_id': log.model_registry_id,
                    'image_id': log.image_id,
                    'patient_id': log.patient_id,
                    'prediction_label': log.prediction_label,
                    'confidence_score': log.confidence_score,
                    'inference_latency_ms': log.inference_latency_ms,
                    'input_features': log.input_features,
                    'preprocessing_metadata': log.preprocessing_metadata,
                    'model_version': log.model_version,
                    'request_source': log.request_source,
                    'device_info': log.device_info,
                    'batch_prediction_id': log.batch_prediction_id,
                    'prediction_status': log.prediction_status
                }
                for log in prediction_logs
            ])
            
            db.commit()
            logger.info(f"Successfully logged {len(events)} predictions to database")
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error writing predictions to database: {e}")
        finally:
            db.close()
    
    async def _update_real_time_metrics(self, event: PredictionEvent):
        """Update real-time metrics in Redis"""
        if not self.redis_client:
            return
        
        try:
            timestamp = int(time.time())
            
            # Update prediction counts
            self.redis_client.incr(f"predictions:total:{event.model_version}")
            self.redis_client.incr(f"predictions:success:{event.model_version}")
            
            # Update confidence metrics
            self.redis_client.lpush(f"confidence_scores:{event.model_version}", event.confidence_score)
            self.redis_client.ltrim(f"confidence_scores:{event.model_version}", 0, 999)  # Keep last 1000 scores
            
            # Update latency metrics
            self.redis_client.lpush(f"latency_ms:{event.model_version}", event.inference_latency_ms)
            self.redis_client.ltrim(f"latency_ms:{event.model_version}", 0, 999)
            
            # Update prediction distribution
            self.redis_client.incr(f"predictions:label:{event.model_version}:{event.prediction_label}")
            
            # Update time-series data for dashboards
            self.redis_client.zadd(
                f"predictions:timeseries:{event.model_version}",
                {str(uuid.uuid4()): timestamp}
            )
            
            # Keep only recent time-series data (last 24 hours)
            cutoff_time = timestamp - 86400  # 24 hours ago
            self.redis_client.zremrangebyscore(
                f"predictions:timeseries:{event.model_version}",
                0, cutoff_time
            )
            
        except Exception as e:
            logger.error(f"Error updating Redis metrics: {e}")
    
    async def _batch_processor(self):
        """Background task for periodic batch processing"""
        while True:
            try:
                await asyncio.sleep(5)  # Process every 5 seconds
                await self._flush_buffer()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in batch processor: {e}")
    
    async def get_real_time_metrics(self, model_version: str) -> Dict[str, Any]:
        """Get real-time metrics for a model version"""
        if not self.redis_client:
            return {}
        
        try:
            # Get basic counts
            total_predictions = int(self.redis_client.get(f"predictions:total:{model_version}") or 0)
            success_predictions = int(self.redis_client.get(f"predictions:success:{model_version}") or 0)
            
            # Get confidence scores
            confidence_scores = [
                float(score) 
                for score in self.redis_client.lrange(f"confidence_scores:{model_version}", 0, -1)
            ]
            
            # Get latency scores
            latency_scores = [
                int(latency) 
                for latency in self.redis_client.lrange(f"latency_ms:{model_version}", 0, -1)
            ]
            
            # Get prediction distribution
            prediction_distribution = {}
            for key in self.redis_client.scan_iter(f"predictions:label:{model_version}:*"):
                label = key.decode().split(':')[-1]
                count = int(self.redis_client.get(key) or 0)
                prediction_distribution[label] = count
            
            # Calculate aggregates
            avg_confidence = sum(confidence_scores) / len(confidence_scores) if confidence_scores else 0
            avg_latency = sum(latency_scores) / len(latency_scores) if latency_scores else 0
            
            return {
                'model_version': model_version,
                'total_predictions': total_predictions,
                'success_predictions': success_predictions,
                'success_rate': success_predictions / total_predictions if total_predictions > 0 else 0,
                'average_confidence': avg_confidence,
                'average_latency_ms': avg_latency,
                'prediction_distribution': prediction_distribution,
                'recent_predictions': len(confidence_scores)
            }
            
        except Exception as e:
            logger.error(f"Error getting real-time metrics: {e}")
            return {}
    
    async def get_prediction_history(
        self,
        model_version: Optional[str] = None,
        patient_id: Optional[int] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        limit: int = 1000,
        offset: int = 0
    ) -> List[Dict[str, Any]]:
        """Get prediction history with filtering"""
        db = self.SessionLocal()
        try:
            query = db.query(PredictionLog)
            
            if model_version:
                query = query.filter(PredictionLog.model_version == model_version)
            
            if patient_id:
                query = query.filter(PredictionLog.patient_id == patient_id)
            
            if start_time:
                query = query.filter(PredictionLog.prediction_timestamp >= start_time)
            
            if end_time:
                query = query.filter(PredictionLog.prediction_timestamp <= end_time)
            
            predictions = query.order_by(
                PredictionLog.prediction_timestamp.desc()
            ).offset(offset).limit(limit).all()
            
            return [
                {
                    'prediction_id': str(pred.prediction_id),
                    'model_registry_id': pred.model_registry_id,
                    'image_id': pred.image_id,
                    'patient_id': pred.patient_id,
                    'prediction_timestamp': pred.prediction_timestamp,
                    'prediction_label': pred.prediction_label,
                    'confidence_score': float(pred.confidence_score),
                    'inference_latency_ms': pred.inference_latency_ms,
                    'model_version': pred.model_version,
                    'request_source': pred.request_source,
                    'prediction_status': pred.prediction_status
                }
                for pred in predictions
            ]
            
        finally:
            db.close()
    
    async def get_model_performance_summary(
        self,
        model_version: str,
        time_window_hours: int = 24
    ) -> Dict[str, Any]:
        """Get performance summary for a model version"""
        db = self.SessionLocal()
        try:
            from sqlalchemy import func
            from datetime import timedelta
            
            start_time = datetime.now(timezone.utc) - timedelta(hours=time_window_hours)
            
            # Get aggregated metrics
            result = db.query(
                func.count(PredictionLog.id).label('total_predictions'),
                func.count(PredictionLog.id).filter(PredictionLog.prediction_status == 'success').label('successful_predictions'),
                func.avg(PredictionLog.confidence_score).label('avg_confidence'),
                func.avg(PredictionLog.inference_latency_ms).label('avg_latency'),
                func.min(PredictionLog.confidence_score).label('min_confidence'),
                func.max(PredictionLog.confidence_score).label('max_confidence')
            ).filter(
                PredictionLog.model_version == model_version,
                PredictionLog.prediction_timestamp >= start_time
            ).first()
            
            # Get prediction distribution
            distribution = db.query(
                PredictionLog.prediction_label,
                func.count(PredictionLog.id).label('count')
            ).filter(
                PredictionLog.model_version == model_version,
                PredictionLog.prediction_timestamp >= start_time,
                PredictionLog.prediction_status == 'success'
            ).group_by(PredictionLog.prediction_label).all()
            
            return {
                'model_version': model_version,
                'time_window_hours': time_window_hours,
                'total_predictions': result.total_predictions or 0,
                'successful_predictions': result.successful_predictions or 0,
                'success_rate': (result.successful_predictions / result.total_predictions) if result.total_predictions else 0,
                'average_confidence': float(result.avg_confidence) if result.avg_confidence else 0,
                'average_latency_ms': int(result.avg_latency) if result.avg_latency else 0,
                'min_confidence': float(result.min_confidence) if result.min_confidence else 0,
                'max_confidence': float(result.max_confidence) if result.max_confidence else 0,
                'prediction_distribution': {label: count for label, count in distribution}
            }
            
        finally:
            db.close()

# Prediction logging middleware for AI services
class PredictionLoggingMiddleware:
    """Middleware to automatically log predictions from AI services"""
    
    def __init__(self, prediction_logger: PredictionLogger):
        self.logger = prediction_logger
    
    async def log_prediction_request(
        self,
        model_registry_id: int,
        model_version: str,
        request_data: Dict[str, Any],
        response_data: Dict[str, Any],
        inference_start_time: float,
        request_source: str = "api",
        patient_id: Optional[int] = None,
        image_id: Optional[int] = None
    ):
        """Log a prediction request/response pair"""
        
        inference_latency_ms = int((time.time() - inference_start_time) * 1000)
        
        # Extract prediction details
        prediction_label = response_data.get('DR_grade', 'unknown')
        confidence_score = response_data.get('confidence', 0.0)
        
        # Create prediction event
        event = PredictionEvent(
            prediction_id=str(uuid.uuid4()),
            model_registry_id=model_registry_id,
            image_id=image_id,
            patient_id=patient_id,
            prediction_label=prediction_label,
            confidence_score=confidence_score,
            inference_latency_ms=inference_latency_ms,
            input_features=self._extract_input_features(request_data),
            preprocessing_metadata=self._extract_preprocessing_metadata(request_data),
            model_version=model_version,
            request_source=request_source,
            device_info=request_data.get('device_info'),
            batch_prediction_id=None
        )
        
        await self.logger.log_prediction(event)
    
    def _extract_input_features(self, request_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Extract relevant input features from request"""
        features = {}
        
        # Image metadata
        if 'image_metadata' in request_data:
            features['image_size'] = request_data['image_metadata'].get('size')
            features['image_format'] = request_data['image_metadata'].get('format')
            features['image_channels'] = request_data['image_metadata'].get('channels')
        
        # Processing parameters
        if 'processing_params' in request_data:
            features.update(request_data['processing_params'])
        
        return features if features else None
    
    def _extract_preprocessing_metadata(self, request_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Extract preprocessing metadata"""
        return request_data.get('preprocessing_metadata')
